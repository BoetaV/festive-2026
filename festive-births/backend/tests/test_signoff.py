"""District sign-off: confirm a reporting day as complete, lock it, Province reopens with a reason."""

from datetime import date, datetime, timedelta, timezone

import pytest

from app.config import SAST, Settings, get_settings
from app.locations import DISTRICTS
from app.models import Role

from .conftest import FACILITY, login, make_user
from .test_api import BIRTH

settings = get_settings()
DAY = "2027-01-01"
CHECKS = {"checked_duplicates": True, "verified_complete": True, "true_reflection": True}


def confirm(client, **extra):
    return client.post("/api/signoff/confirm", json={"report_date": DAY, **CHECKS, **extra})


@pytest.fixture
def capture(client):
    """A facility user in Amathole captures one twin birth, then a district user signs in."""
    make_user("11111111", Role.user, **FACILITY)
    login(client, "11111111")
    rec = client.post("/api/deliveries", json=BIRTH)
    assert rec.status_code == 201
    make_user("22222222", Role.admin, district="Amathole DM")
    make_user("33333333", Role.province)
    make_user("44444444", Role.superuser)
    login(client, "22222222")
    return rec.json()


def test_default_deadline_is_16h00_next_day(monkeypatch):
    monkeypatch.delenv("CONFIRMATION_DEADLINES", raising=False)
    s = Settings(_env_file=None)
    assert s.confirmation_deadline(date(2027, 1, 1)) == datetime(2027, 1, 2, 16, 0, tzinfo=SAST)
    assert s.confirmation_deadline(date(2026, 12, 25)) == datetime(2026, 12, 26, 16, 0, tzinfo=SAST)


def test_all_three_boxes_must_be_ticked(client, capture):
    r = client.post("/api/signoff/confirm", json={"report_date": DAY, **CHECKS, "true_reflection": False})
    assert r.status_code == 422
    assert client.get("/api/signoff", params={"report_date": DAY}).json()["confirmed_count"] == 0


def test_confirm_locks_the_district_day_for_everyone(client, capture):
    r = confirm(client)
    assert r.status_code == 201, r.text
    assert r.json()["district"] == "Amathole DM" and r.json()["births"] == 2
    assert confirm(client).status_code == 409  # already confirmed

    for persal in ("11111111", "22222222", "44444444"):
        login(client, persal)
        assert client.post("/api/deliveries", json={**BIRTH, **FACILITY}).status_code == 423, persal
        assert client.put(f"/api/deliveries/{capture['id']}", json={**BIRTH, **FACILITY}).status_code == 423, persal
        assert client.delete(f"/api/deliveries/{capture['id']}").status_code == 423, persal
    # Moving a record into the locked day is refused too.
    login(client, "11111111")
    other = client.post("/api/deliveries", json={**BIRTH, "report_date": "2026-12-25"}).json()
    assert client.put(f"/api/deliveries/{other['id']}", json=BIRTH).status_code == 423
    # Another district is not affected.
    make_user("55555555", Role.user, district="OR Tambo DM", local_municipality="Nyandeni LM",
              facility="Canzibe Hospital")
    login(client, "55555555")
    assert client.post("/api/deliveries", json=BIRTH).status_code == 201


def test_district_user_confirms_own_district_only(client, capture):
    r = confirm(client, district="OR Tambo DM")
    assert r.status_code == 201 and r.json()["district"] == "Amathole DM"


def test_who_may_confirm(client, capture):
    login(client, "33333333")
    assert confirm(client, district="Amathole DM").status_code == 403  # province reopens, not confirms
    login(client, "11111111")
    assert confirm(client).status_code == 403
    login(client, "44444444")
    assert confirm(client).status_code == 422  # superuser must name the district
    assert confirm(client, district="Amathole DM").status_code == 201


def test_province_reopens_with_reason(client, capture):
    assert confirm(client).status_code == 201
    login(client, "22222222")
    body = {"district": "Amathole DM", "report_date": DAY, "reason": "Duplicate record found at Butterworth"}
    assert client.post("/api/signoff/reopen", json=body).status_code == 403  # district can't reopen itself
    login(client, "33333333")
    assert client.post("/api/signoff/reopen", json={**body, "reason": "too short"}).status_code == 422
    assert client.post("/api/signoff/reopen", json={**body, "district": "OR Tambo DM"}).status_code == 404
    r = client.post("/api/signoff/reopen", json=body)
    assert r.status_code == 200 and r.json()["reopen_reason"] == body["reason"]
    assert client.post("/api/signoff/reopen", json=body).status_code == 404  # nothing left to reopen

    login(client, "11111111")
    assert client.delete(f"/api/deliveries/{capture['id']}").status_code == 204
    login(client, "22222222")
    status = client.get("/api/signoff", params={"report_date": DAY}).json()
    row = status["districts"][0]
    assert not row["confirmed"] and row["history"][0]["reopen_reason"] == body["reason"]
    assert confirm(client).status_code == 201  # confirms again after the fix
    assert client.get("/api/signoff", params={"report_date": DAY}).json()["districts"][0]["confirmed_births"] == 0


def test_status_for_province_lists_all_districts(client, capture, monkeypatch):
    assert confirm(client).status_code == 201
    login(client, "33333333")
    s = client.get("/api/signoff", params={"report_date": DAY}).json()
    assert s["total"] == len(DISTRICTS) == 8 and s["confirmed_count"] == 1
    assert [d["district"] for d in s["districts"]] == DISTRICTS
    assert s["deadline"].startswith("2027-01-02T16:00")
    # The real deadline may already be behind us; pin it to the future so the result doesn't depend on today.
    monkeypatch.setattr(settings, "confirmation_deadlines",
                        {date(2027, 1, 1): datetime.now(timezone.utc) + timedelta(days=1)})
    s = client.get("/api/signoff", params={"report_date": DAY}).json()
    assert s["deadline_passed"] is False
    assert not any(d["overdue"] for d in s["districts"])
    amathole = next(d for d in s["districts"] if d["district"] == "Amathole DM")
    assert amathole["confirmed_by"] and amathole["current_births"] == 2 and not amathole["changed_since_confirmation"]

    monkeypatch.setattr(settings, "confirmation_deadlines",
                        {date(2027, 1, 1): datetime.now(timezone.utc) - timedelta(minutes=1)})
    s = client.get("/api/signoff", params={"report_date": DAY}).json()
    assert s["deadline_passed"] is True
    assert sum(d["overdue"] for d in s["districts"]) == 7 and not amathole["overdue"]


def test_changed_since_confirmation_is_flagged(client, capture):
    assert confirm(client).status_code == 201
    from app.db import SessionLocal
    from app.models import Delivery
    with SessionLocal() as db:  # a change that bypassed the lock, e.g. made before this feature
        db.delete(db.get(Delivery, capture["id"]))
        db.commit()
    login(client, "33333333")
    row = next(d for d in client.get("/api/signoff", params={"report_date": DAY}).json()["districts"]
               if d["district"] == "Amathole DM")
    assert row["confirmed_births"] == 2 and row["current_births"] == 0 and row["changed_since_confirmation"]


def test_facility_user_sees_own_district_and_anonymous_none(client, capture):
    login(client, "11111111")
    s = client.get("/api/signoff", params={"report_date": DAY}).json()
    assert [d["district"] for d in s["districts"]] == ["Amathole DM"]
    client.post("/api/auth/logout")
    client.cookies.clear()
    assert client.get("/api/signoff").status_code == 401


def test_closed_day_cannot_be_confirmed(client, capture, monkeypatch):
    monkeypatch.setattr(settings, "report_date_opens", {date(2027, 1, 1): datetime.now(timezone.utc) + timedelta(days=1)})
    assert confirm(client).status_code == 422
