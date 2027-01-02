"""District sign-off: districts confirm a reporting day's data as complete; Province reopens it."""

from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..locations import DISTRICTS
from ..models import DistrictConfirmation, Role, User
from ..schemas import ConfirmIn, ReopenIn
from ..security import any_user, audit, require_roles
from ..services.reporting import default_report_date
from ..services.signoff import (
    active_confirmation, confirmation_out, district_counts, signoff_status, visible_districts,
)

router = APIRouter(prefix="/api/signoff", tags=["signoff"])
confirmer = require_roles(Role.superuser, Role.admin)
reopener = require_roles(Role.superuser, Role.province)


def _open_day(report_date: date, *, for_capture: bool = False) -> None:
    s = get_settings()
    if report_date not in (s.active_report_dates() if for_capture else s.visible_report_dates()):
        raise HTTPException(422, {"field_errors": {"report_date": "Not an open reporting day."}})


@router.get("")
def status(db: Session = Depends(get_db), user: User = Depends(any_user), report_date: date | None = None):
    """Sign-off status per district. Province and superusers see all 8; others their own district."""
    day = report_date or default_report_date(get_settings().visible_report_dates())
    _open_day(day)
    return signoff_status(db, day, visible_districts(user))


@router.post("/confirm", status_code=201)
def confirm(body: ConfirmIn, request: Request, db: Session = Depends(get_db), user: User = Depends(confirmer)):
    _open_day(body.report_date, for_capture=True)  # a closed (read-only) day can't be confirmed
    if user.role == Role.admin:
        district = user.district  # districts confirm their own data only
    else:
        district = body.district
        if not district:
            raise HTTPException(422, {"field_errors": {"district": "Choose the district you are confirming for."}})
    if district not in DISTRICTS:
        raise HTTPException(422, {"field_errors": {"district": "Unknown district."}})
    if active_confirmation(db, district, body.report_date):
        raise HTTPException(409, f"{district}'s data for this day is already confirmed.")
    counts = district_counts(db, district, body.report_date)
    c = DistrictConfirmation(district=district, report_date=body.report_date, confirmed_by_id=user.id, **counts)
    db.add(c)
    db.flush()
    audit(db, request, "district_confirmed", user=user,
          detail=f"{district} {body.report_date}: {counts['births']} births, {counts['deliveries']} deliveries, "
                 f"{counts['nil_reports']} NIL")
    db.commit()
    db.refresh(c)
    return confirmation_out(c)


@router.post("/reopen")
def reopen(body: ReopenIn, request: Request, db: Session = Depends(get_db), user: User = Depends(reopener)):
    c = active_confirmation(db, body.district, body.report_date)
    if not c:
        raise HTTPException(404, "This district has not confirmed that day, so there is nothing to reopen.")
    c.reopened_at = datetime.now(timezone.utc)
    c.reopened_by_id = user.id
    c.reopen_reason = body.reason
    audit(db, request, "district_reopened", user=user,
          detail=f"{body.district} {body.report_date}: {body.reason}")
    db.commit()
    db.refresh(c)
    return confirmation_out(c)
