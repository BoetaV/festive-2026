from datetime import date, datetime, time
import re
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, EmailStr, Field, computed_field, field_validator

from .config import get_settings

from .models import Role

TITLES = ["Mr", "Ms", "Mrs", "Miss", "Dr", "Prof"]
TIME_SLOTS = ["00:01 - 06:00", "06:01 - 12:00", "12:01 - 18:00", "18:01 - 24:00"]
BIRTH_MODES = [
    "Normal Vertex",
    "Caesarean section Elective",
    "Caesarean section Emergency",
    "Vacuum",
    "Forceps",
    "Vaginal Breech",
]


# A person's name: starts with a letter (any script), then letters, spaces, apostrophes, hyphens or
# full stops. Rejects markup ("<b>"), spreadsheet formulas ("=HYPERLINK(...)") and control characters,
# because names flow into Excel exports and PDF forms.
_NAME_RE = re.compile(r"^[^\W\d_](?:[^\W\d_]|[ '’.\-])*$")
NAME_ERROR = "Use letters, spaces, apostrophes, hyphens or full stops only, starting with a letter."


def check_name(v: str | None) -> str | None:
    if v is None:
        return v
    v = " ".join(v.split())
    if v and not _NAME_RE.fullmatch(v):
        raise ValueError(NAME_ERROR)
    return v


def check_free_text(v: str | None) -> str | None:
    """Free text (e.g. a job title) may not start like a spreadsheet formula or hold control characters."""
    if v is None:
        return v
    v = " ".join(v.split())
    if v and (v[0] in "=+-@" or any(ord(c) < 32 for c in v)):
        raise ValueError("May not start with = + - or @.")
    return v


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------- auth
class LoginIn(BaseModel):
    persal_number: str = Field(min_length=1, max_length=20)
    password: str = Field(min_length=1, max_length=256)


class ChangePasswordIn(BaseModel):
    # Bounded so a multi-megabyte "password" can't tie up the Argon2 hasher.
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)


class UserOut(ORM):
    id: int
    persal_number: str
    first_name: str
    last_name: str
    email: str | None
    title: str | None
    designation: str | None
    mobile_number: str | None
    role: Role
    district: str | None
    local_municipality: str | None
    facility: str | None
    is_active: bool
    must_change_password: bool
    last_login_at: datetime | None
    locked_until: datetime | None
    failed_login_attempts: int
    created_at: datetime

    @computed_field
    @property
    def data_locked(self) -> bool:
        """True once the season's data is read-only (DATA_LOCK_AT); the UI hides editing controls."""
        return get_settings().data_is_locked()


# ---------------------------------------------------------------- users
class UserIn(BaseModel):
    first_name: str = Field(min_length=2, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    email: EmailStr | None = None
    title: Literal["Mr", "Ms", "Mrs", "Miss", "Dr", "Prof"] | None = None
    designation: str | None = Field(default=None, max_length=100)
    persal_number: str = Field(pattern=r"^\d{8}$", description="8-digit Persal number")
    mobile_number: str | None = Field(default=None, pattern=r"^\d{10}$")
    role: Role
    district: str | None = None
    local_municipality: str | None = None
    facility: str | None = None
    is_active: bool = True

    @field_validator("email", "title", "designation", "mobile_number", "district", "local_municipality", "facility",
                     mode="before")
    @classmethod
    def _blank_to_none(cls, v):
        return v or None

    @field_validator("first_name", "last_name")
    @classmethod
    def _names(cls, v):
        return check_name(v)

    @field_validator("designation")
    @classmethod
    def _designation(cls, v):
        return check_free_text(v)


class UserCreated(BaseModel):
    user: UserOut
    temporary_password: str


class PasswordReset(BaseModel):
    temporary_password: str


T = TypeVar("T")


class Paged(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


# ---------------------------------------------------------------- deliveries
class BabyIn(BaseModel):
    gender: Literal["Male", "Female"]
    weight: int = Field(ge=200, le=7000, description="grams")


class BabyOut(ORM):
    id: int
    gender: str | None
    weight: int | None


class DeliveryIn(BaseModel):
    district: str | None = None
    local_municipality: str | None = None
    facility: str | None = None
    report_date: date
    time_slot: str | None = None  # only supplied for NIL reports
    no_births_to_report: bool = False
    born_before_arrival: bool = False
    delivery_time: time | None = None
    mother_name: str | None = Field(default=None, max_length=100)
    mother_surname: str | None = Field(default=None, max_length=100)
    mother_dob: date | None = None
    birth_mode: str | None = None
    gravidity: int | None = Field(default=None, ge=0, le=30)
    parity: int | None = Field(default=None, ge=0, le=30)
    babies: list[BabyIn] = Field(default_factory=list, max_length=5)

    @field_validator("district", "local_municipality", "facility", "time_slot", "mother_name",
                     "mother_surname", "birth_mode", mode="before")
    @classmethod
    def _blank_to_none(cls, v):
        return v.strip() or None if isinstance(v, str) else v

    @field_validator("mother_name", "mother_surname")
    @classmethod
    def _names(cls, v):
        return check_name(v)


class DeliveryOut(ORM):
    id: int
    district: str
    local_municipality: str | None
    facility: str | None
    facility_type: str | None
    report_date: date
    time_slot: str | None
    no_births_to_report: bool
    born_before_arrival: bool
    delivery_time: time | None
    mother_name: str | None
    mother_surname: str | None
    mother_dob: date | None
    mother_age: int | None
    birth_mode: str | None
    gravidity: int | None
    parity: int | None
    babies: list[BabyOut]
    captured_by_name: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------- reports
class AbnormalWeightRow(BaseModel):
    baby_id: int
    delivery_id: int
    report_date: date
    facility: str | None
    district: str
    mother_name: str
    gender: str | None
    weight: int
    category: str


class NilReportRow(BaseModel):
    id: int
    report_date: date
    time_slot: str | None
    district: str
    local_municipality: str | None
    facility: str | None
    captured_by_name: str | None
    created_at: datetime


class AuditOut(ORM):
    id: int
    created_at: datetime
    user_id: int | None
    persal_number: str | None
    user_name: str | None = None
    action: str
    success: bool
    ip_address: str | None
    user_agent: str | None
    detail: str | None


# ---------------------------------------------------------------- district sign-off
class ConfirmIn(BaseModel):
    """A district declaring a reporting day's data complete. All three declarations must be ticked."""

    report_date: date
    district: str | None = Field(None, max_length=100)  # superusers name the district; others use their own
    checked_duplicates: bool
    verified_complete: bool
    true_reflection: bool

    @field_validator("checked_duplicates", "verified_complete", "true_reflection")
    @classmethod
    def _ticked(cls, v: bool) -> bool:
        if not v:
            raise ValueError("All three declarations must be ticked.")
        return v


class ReopenIn(BaseModel):
    district: str = Field(max_length=100)
    report_date: date
    reason: str = Field(min_length=10, max_length=1000)

    @field_validator("reason")
    @classmethod
    def _reason(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 10:
            raise ValueError("Give the district's reason for reopening (at least 10 characters).")
        return v
