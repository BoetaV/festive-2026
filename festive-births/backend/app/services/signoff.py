"""District sign-off: which district-days are confirmed (and so locked), and the status report."""

from datetime import date, datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import SAST, get_settings
from ..locations import DISTRICTS
from ..models import Baby, Delivery, DistrictConfirmation, Role, User, as_utc


def active_confirmation(db: Session, district: str, report_date: date) -> DistrictConfirmation | None:
    return db.scalar(select(DistrictConfirmation).where(
        DistrictConfirmation.district == district,
        DistrictConfirmation.report_date == report_date,
        DistrictConfirmation.reopened_at.is_(None),
    ))


def ensure_unlocked(db: Session, district: str | None, report_date: date | None) -> None:
    """Refuses (423) any change to a district-day the district has confirmed as complete, and any change
    on a reporting day that is closed for capture (read-only)."""
    if report_date and report_date not in get_settings().active_report_dates():
        raise HTTPException(423, f"{report_date.strftime('%d %B %Y')} is closed for capture. Its data can be "
                                 "viewed and exported but no longer changed.")
    if not district or not report_date:
        return
    c = active_confirmation(db, district, report_date)
    if c:
        who = c.confirmed_by.full_name if c.confirmed_by else "the district"
        when = as_utc(c.confirmed_at).astimezone(SAST).strftime("%d %B %Y %H:%M")
        raise HTTPException(423, f"{district}'s data for {report_date.strftime('%d %B %Y')} was confirmed "
                                 f"as complete by {who} on {when} and is locked. Ask Province to reopen it.")


def district_counts(db: Session, district: str, report_date: date) -> dict[str, int]:
    where = (Delivery.district == district, Delivery.report_date == report_date)
    births = db.scalar(select(func.count(Baby.id)).join(Delivery).where(*where,
                       Delivery.no_births_to_report.is_(False))) or 0
    deliveries = db.scalar(select(func.count(Delivery.id)).where(*where,
                           Delivery.no_births_to_report.is_(False))) or 0
    nil = db.scalar(select(func.count(Delivery.id)).where(*where, Delivery.no_births_to_report.is_(True))) or 0
    return {"births": births, "deliveries": deliveries, "nil_reports": nil}


def _iso(dt: datetime | None) -> str | None:
    return as_utc(dt).isoformat() if dt else None


def confirmation_out(c: DistrictConfirmation) -> dict:
    return {
        "id": c.id, "district": c.district, "report_date": c.report_date.isoformat(),
        "confirmed_by": c.confirmed_by.full_name if c.confirmed_by else None,
        "confirmed_at": _iso(c.confirmed_at),
        "births": c.births, "deliveries": c.deliveries, "nil_reports": c.nil_reports,
        "reopened_by": c.reopened_by.full_name if c.reopened_by else None,
        "reopened_at": _iso(c.reopened_at), "reopen_reason": c.reopen_reason,
    }


def signoff_status(db: Session, report_date: date, districts: list[str], now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    deadline = get_settings().confirmation_deadline(report_date)
    passed = now >= deadline
    rows = db.scalars(select(DistrictConfirmation)
                      .where(DistrictConfirmation.report_date == report_date,
                             DistrictConfirmation.district.in_(districts))
                      .order_by(DistrictConfirmation.confirmed_at.desc())).all()
    out = []
    for name in districts:
        mine = [c for c in rows if c.district == name]
        active = next((c for c in mine if c.reopened_at is None), None)
        current = district_counts(db, name, report_date)
        out.append({
            "district": name,
            "confirmed": active is not None,
            "confirmed_by": active.confirmed_by.full_name if active and active.confirmed_by else None,
            "confirmed_at": _iso(active.confirmed_at) if active else None,
            "confirmed_births": active.births if active else None,
            "current_births": current["births"],
            "current_deliveries": current["deliveries"],
            "current_nil_reports": current["nil_reports"],
            "changed_since_confirmation": bool(active) and (
                (active.births, active.deliveries, active.nil_reports)
                != (current["births"], current["deliveries"], current["nil_reports"])),
            "overdue": passed and active is None,
            "history": [confirmation_out(c) for c in mine if c.reopened_at is not None],
        })
    return {
        "report_date": report_date.isoformat(),
        "deadline": deadline.isoformat(),
        "deadline_passed": passed,
        "confirmed_count": sum(r["confirmed"] for r in out),
        "total": len(out),
        "districts": out,
    }


def visible_districts(user: User) -> list[str]:
    if user.role in (Role.superuser, Role.province):
        return list(DISTRICTS)
    return [user.district] if user.district else []
