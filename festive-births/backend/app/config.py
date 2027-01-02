from datetime import date, datetime, timedelta, timezone
from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SAST = timezone(timedelta(hours=2))  # South Africa has no daylight saving


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"  # "development" | "production"
    database_url: str = "postgresql+psycopg://festive:festive@localhost:5445/festive"

    # --- Auth / session ---
    secret_key: str = "dev-insecure-change-me-dev-insecure-change-me"
    session_cookie_name: str = "fb_session"
    session_minutes: int = 30  # sliding idle timeout, same as v1
    session_max_hours: int = 12  # absolute cap: sliding renewal cannot keep a session alive forever
    password_min_length: int = 8
    max_failed_logins: int = 5
    lockout_minutes: int = 15
    login_rate_limit_per_minute: int = 10  # per client IP
    # Wrong current passwords allowed per account on change-password within 15 minutes.
    password_change_attempts: int = 5

    # How many proxies append to X-Forwarded-For in front of the API. 1 = only the Next.js
    # proxy (backend on Railway private networking). Use 2 if the frontend reaches the API
    # through a public Railway domain. The client IP is taken this many entries from the right,
    # because entries further left are supplied by the client and can be forged.
    trusted_proxy_hops: int = 1

    # Largest request body the API accepts (bytes). Every legitimate payload is a few KB.
    max_body_bytes: int = 1_000_000

    # --- Bootstrap superuser (created on startup if missing) ---
    superuser_persal: str | None = None
    superuser_password: str | None = None
    superuser_email: str | None = None

    # --- App ---
    cors_origins: list[str] = ["http://localhost:3010"]
    # Festive-season reporting days users may capture against.
    report_dates: list[date] = [date(2026, 12, 25), date(2027, 1, 1)]
    # A reporting day listed here stays hidden (not selectable for capture, lists, reports or the
    # dashboard) until this moment, so nobody captures against the wrong day. Days not listed are
    # always open. Override with REPORT_DATE_OPENS='{"2027-01-01": "2026-12-31T00:00"}' (SAST).
    report_date_opens: dict[date, datetime] = {date(2027, 1, 1): datetime(2026, 12, 31, 0, 0, tzinfo=SAST)}
    # A reporting day listed here is closed for capture from this moment on: it stays visible on the
    # dashboard, PDF, lists, reports and exports, but is read-only (nothing can be captured, edited or
    # deleted on it). 25 December closes when 1 January opens, so nobody captures a New Year birth
    # against Christmas Day. Override with REPORT_DATE_CLOSES='{}' to reopen every day for capture.
    report_date_closes: dict[date, datetime] = {date(2026, 12, 25): datetime(2026, 12, 31, 0, 0, tzinfo=SAST)}

    # Districts confirm each reporting day's data as complete by this moment; after it, districts
    # that have not confirmed show as exceptions on the sign-off report. Default: 16h00 SAST on the
    # day after the reporting day. Override with CONFIRMATION_DEADLINES='{"2027-01-01": "2027-01-02T12:00"}'.
    confirmation_deadlines: dict[date, datetime] = {}

    def confirmation_deadline(self, report_date: date) -> datetime:
        if report_date in self.confirmation_deadlines:
            return self.confirmation_deadlines[report_date]
        return datetime.combine(report_date + timedelta(days=1), datetime.min.time(), SAST).replace(hour=16)

    @field_validator("report_date_opens", "report_date_closes", "confirmation_deadlines")
    @classmethod
    def _opens_tz(cls, v: dict[date, datetime]) -> dict[date, datetime]:
        return {d: (t.replace(tzinfo=SAST) if t.tzinfo is None else t) for d, t in v.items()}

    def visible_report_dates(self, now: datetime | None = None) -> list[date]:
        """Reporting days whose records are shown: every day that has opened, closed or not."""
        now = now or datetime.now(timezone.utc)
        opened = [d for d in self.report_dates if d not in self.report_date_opens or now >= self.report_date_opens[d]]
        return opened or self.report_dates[:1]

    def active_report_dates(self, now: datetime | None = None) -> list[date]:
        """Reporting days open for capture right now. Never empty: falls back to the last day that
        has opened."""
        now = now or datetime.now(timezone.utc)
        opened = [d for d in self.report_dates if d not in self.report_date_opens or now >= self.report_date_opens[d]]
        active = [d for d in opened if d not in self.report_date_closes or now < self.report_date_closes[d]]
        return active or opened[-1:] or self.report_dates[:1]

    def form_report_dates(self, now: datetime | None = None) -> list[date]:
        """Days that printed paper forms may carry: every day that has not closed yet, including days
        that have not opened, so facilities without connectivity can print ahead of the day."""
        now = now or datetime.now(timezone.utc)
        pending = [d for d in self.report_dates if d not in self.report_date_closes or now < self.report_date_closes[d]]
        return pending or self.active_report_dates(now)

    # From this moment the season's data is read-only: nothing can be captured, edited or deleted
    # and user accounts can't be created, edited or deleted. Viewing, reports and exports keep
    # working, as do sign-in, password changes and account security actions (reset password,
    # unlock, sign out sessions). Override with DATA_LOCK_AT (ISO date-time), or set it to "off".
    data_lock_at: datetime | None = datetime(2027, 1, 10, 0, 0, tzinfo=SAST)

    @field_validator("data_lock_at", mode="before")
    @classmethod
    def _lock_off(cls, v):
        if isinstance(v, str) and v.strip().lower() in ("", "off", "none"):
            return None
        return v

    @field_validator("data_lock_at")
    @classmethod
    def _lock_tz(cls, v: datetime | None) -> datetime | None:
        return v.replace(tzinfo=SAST) if v and v.tzinfo is None else v  # bare times mean SAST

    def data_is_locked(self, now: datetime | None = None) -> bool:
        return self.data_lock_at is not None and (now or datetime.now(timezone.utc)) >= self.data_lock_at

    @field_validator("database_url")
    @classmethod
    def _normalise_db_url(cls, v: str) -> str:
        # Railway/Render hand out postgres:// or postgresql:// URLs; SQLAlchemy needs the driver.
        if v.startswith("postgres://"):
            v = "postgresql://" + v[len("postgres://"):]
        if v.startswith("postgresql://"):
            v = "postgresql+psycopg://" + v[len("postgresql://"):]
        return v

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.is_production and (s.secret_key.startswith("dev-") or len(s.secret_key) < 32):
        raise RuntimeError("SECRET_KEY must be set to a random value of 32+ characters in production")
    return s
