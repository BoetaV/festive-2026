"""Festive Season Management Report: both days compared, observations, data quality, access rules."""

from datetime import datetime, timedelta, timezone

import pytest

from app.config import get_settings
from app.db import SessionLocal
from app.models import Delivery, Role
from app.services.management import compute_management, observations

from .conftest import FACILITY, login, make_user
from .test_api import BIRTH

settings = get_settings()
XMAS = {**BIRTH, "report_date": "2026-12-25"}


@pytest.fixture
def two_days(client):
    """Butterworth Hospital: twins on 25 December, a single caesarean birth and a NIL slot on 1 January."""
    make_user("11111111", Role.user, **FACILITY)
    login(client, "11111111")
    assert client.post("/api/deliveries", json=XMAS).status_code == 201
    single = {**BIRTH, "mother_name": "Ayanda", "mother_surname": "Dlamini", "mother_dob": "1995-03-01",
              "birth_mode": "Caesarean section Emergency", "delivery_time": "14:10",
              "babies": [{"gender": "Male", "weight": 900}]}
    assert client.post("/api/deliveries", json=single).status_code == 201
    nil = {"report_date": "2027-01-01", "no_births_to_report": True, "time_slot": "18:01 - 24:00", "babies": []}
    assert client.post("/api/deliveries", json=nil).status_code == 201
    make_user("22222222", Role.admin, district="Amathole DM")
    make_user("33333333", Role.province)
    make_user("44444444", Role.user, district="Buffalo City MM", local_municipality="Buffalo City SD",
              facility="Frere Hospital")


def test_figures_compare_both_days(two_days):
    with SessionLocal() as db:
        m = compute_management(db)
    xmas, ny = m["days"]
    assert str(xmas["date"]) == "2026-12-25" and str(ny["date"]) == "2027-01-01"
    assert (xmas["births"], ny["births"], m["both"]["births"]) == (2, 1, 3)
    assert ny["caesarean_rate"] == 100.0 and m["both"]["caesarean_rate"] == 50.0
    assert ny["nil_reports"] == 1 and ny["extreme_weight"] == 1
    assert m["both"]["teen_babies"] == 2  # the twins' mother is 16
    amathole = next(a for a in m["areas"] if a["name"] == "Amathole DM")
    assert amathole["births"] == 3 and len(m["areas"]) == 8  # every district listed, zeros included
    assert "Butterworth Hospital" not in m["both"]["silent_all_days"]
    assert "Frere Hospital" in m["both"]["silent_all_days"]
    # Captured just now, long after the births' recorded times -> more than 24 hours.
    assert m["both"]["timed"] == 2 and m["both"]["lag_over"] == 2


def test_observations_describe_the_change(two_days):
    with SessionLocal() as db:
        m = compute_management(db)
    text = " ".join(m["observations"])
    assert "Births fell from 2 on 25 Dec 2026 to 1 on 1 Jan 2027 (-1, -50%)" in text
    assert "biggest drop was in Amathole DM" in text
    assert [h for h, _ in m["recommendations"]] == ["Patient care", "Data flow", "Data management", "Data quality"]
    assert "more than 24 hours later" in " ".join(m["recommendations"][1][1])


def test_no_births_gives_a_single_observation():
    with SessionLocal() as db:
        m = compute_management(db)
    assert observations(m) == ["No births have been recorded for this area on the reporting days."]


def test_report_includes_a_read_only_closed_day(client, two_days, monkeypatch):
    monkeypatch.setattr(settings, "report_date_closes",
                        {datetime(2026, 12, 25).date(): datetime.now(timezone.utc) - timedelta(minutes=1)})
    with SessionLocal() as db:
        m = compute_management(db)
    assert [d["births"] for d in m["days"]] == [2, 1]


def test_pdf_for_province_and_district(client, two_days):
    login(client, "33333333")
    r = client.get("/api/reports/management-pdf")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert "management_report_Eastern-Cape" in r.headers["content-disposition"]
    r = client.get("/api/reports/management-pdf", params={"district": "Amathole DM", "local_municipality": "Mnquma LM"})
    assert r.status_code == 200

    login(client, "22222222")  # a district user always gets their own district
    r = client.get("/api/reports/management-pdf", params={"district": "Buffalo City MM"})
    assert r.status_code == 200 and "Amathole-DM" in r.headers["content-disposition"]


def test_facility_users_cannot_generate_it(client, two_days):
    login(client, "44444444")
    assert client.get("/api/reports/management-pdf").status_code == 403


def test_invalid_area_rejected(client, two_days):
    login(client, "33333333")
    assert client.get("/api/reports/management-pdf", params={"local_municipality": "Mnquma LM"}).status_code == 422
    assert client.get("/api/reports/management-pdf",
                      params={"district": "Amathole DM", "local_municipality": "Buffalo City SD"}).status_code == 422


def test_sub_district_groups_by_facility(two_days):
    with SessionLocal() as db:
        m = compute_management(db, district="Amathole DM", local_municipality="Mnquma LM")
    assert m["scope"]["level"] == "Facility"
    assert any(a["name"] == "Butterworth Hospital" and a["births"] == 3 for a in m["areas"])
    assert all(d["district"] == "Amathole DM" for d in m["signoff"]) and len(m["signoff"]) == 1
    with SessionLocal() as db:
        assert db.query(Delivery).count() == 3
