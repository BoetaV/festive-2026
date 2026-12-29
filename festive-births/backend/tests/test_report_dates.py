"""1 January 2027 stays hidden until 00:00 SAST on 31 December 2026, so nobody captures against it by mistake."""

from datetime import date, datetime, timedelta, timezone

import pytest

from app.config import SAST, Settings, get_settings
from app.models import Role

from .conftest import FACILITY, login, make_user
from .test_api import BIRTH

settings = get_settings()
XMAS, NEW_YEAR = date(2026, 12, 25), date(2027, 1, 1)


@pytest.fixture
def new_year_closed(monkeypatch):
    monkeypatch.setattr(settings, "report_date_opens", {NEW_YEAR: datetime.now(timezone.utc) + timedelta(days=1)})


def test_default_opening_is_31_december_sast(monkeypatch):
    monkeypatch.delenv("REPORT_DATE_OPENS")
    monkeypatch.delenv("REPORT_DATE_CLOSES")
    s = Settings(_env_file=None)
    switch = datetime(2026, 12, 31, 0, 0, tzinfo=SAST)
    assert s.report_date_opens == {NEW_YEAR: switch} and s.report_date_closes == {XMAS: switch}
    assert s.active_report_dates(datetime(2026, 12, 25, 0, 0, tzinfo=SAST)) == [XMAS]
    assert s.active_report_dates(datetime(2026, 12, 30, 23, 59, tzinfo=SAST)) == [XMAS]
    # From 00:00 SAST on 31 December only 1 January is open and shown.
    assert s.active_report_dates(switch) == [NEW_YEAR]
    assert s.active_report_dates(datetime(2027, 1, 2, tzinfo=SAST)) == [NEW_YEAR]


def test_closed_day_hidden_and_refused_everywhere(client, new_year_closed):
    make_user("12345678", Role.user, **FACILITY)
    login(client, "12345678")
    assert client.get("/api/meta").json()["report_dates"] == ["2026-12-25"]

    r = client.post("/api/deliveries", json=BIRTH)  # BIRTH is dated 1 January 2027
    assert r.status_code == 422 and "report_date" in r.json()["detail"]["field_errors"]
    assert client.post("/api/deliveries", json={**BIRTH, "report_date": "2026-12-25"}).status_code == 201

    for path in ("/api/dashboard", "/api/dashboard/pdf", "/api/dashboard/reporting"):
        assert client.get(path, params={"report_date": "2027-01-01"}).status_code == 422, path
    assert client.get("/api/dashboard", params={"report_date": "2026-12-25"}).status_code == 200


def test_paper_forms_can_be_printed_before_the_day_opens(client, new_year_closed, monkeypatch):
    make_user("12345678", Role.user, **FACILITY)
    login(client, "12345678")
    meta = client.get("/api/meta").json()
    assert meta["report_dates"] == ["2026-12-25"]  # capture still closed for 1 January
    assert meta["form_report_dates"] == ["2026-12-25", "2027-01-01"]
    for path in ("/api/reports/manual-form", "/api/reports/birth-form"):
        r = client.get(path, params={"report_date": "2027-01-01"})
        assert r.status_code == 200 and r.content.startswith(b"%PDF"), path
    # Once 25 December closes, forms no longer offer it.
    monkeypatch.setattr(settings, "report_date_closes", {XMAS: datetime.now(timezone.utc) - timedelta(minutes=1)})
    assert client.get("/api/meta").json()["form_report_dates"] == ["2027-01-01"]
    assert client.get("/api/reports/birth-form", params={"report_date": "2026-12-25"}).status_code == 422


def test_opens_automatically(client, monkeypatch):
    monkeypatch.setattr(settings, "report_date_opens", {NEW_YEAR: datetime.now(timezone.utc) - timedelta(minutes=1)})
    make_user("12345678", Role.user, **FACILITY)
    login(client, "12345678")
    assert client.get("/api/meta").json()["report_dates"] == ["2026-12-25", "2027-01-01"]
    assert client.post("/api/deliveries", json=BIRTH).status_code == 201


def test_25_december_data_hidden_once_1_january_opens(client, monkeypatch):
    make_user("12345678", Role.user, **FACILITY)
    login(client, "12345678")
    xmas = client.post("/api/deliveries", json={**BIRTH, "report_date": "2026-12-25"}).json()  # twins
    client.post("/api/deliveries", json={**BIRTH, "babies": [{"gender": "Male", "weight": 3000}]})  # 1 January

    assert client.get("/api/dashboard").json()["kpis"]["total_births"] == 3  # both days open (tests)
    monkeypatch.setattr(settings, "report_date_closes", {XMAS: datetime.now(timezone.utc) - timedelta(minutes=1)})

    assert client.get("/api/meta").json()["report_dates"] == ["2027-01-01"]
    assert client.get("/api/dashboard").json()["kpis"]["total_births"] == 1
    assert client.get("/api/dashboard", params={"report_date": "2026-12-25"}).status_code == 422
    listed = client.get("/api/deliveries").json()
    assert listed["total"] == 1 and listed["items"][0]["report_date"] == "2027-01-01"
    assert client.get(f"/api/deliveries/{xmas['id']}").status_code == 404
    assert client.post("/api/deliveries", json={**BIRTH, "report_date": "2026-12-25"}).status_code == 422

    import io
    from openpyxl import load_workbook
    ws = load_workbook(io.BytesIO(client.get("/api/deliveries/export").content)).active
    assert ws.max_row - 1 == 1  # the 1 January baby only

    monkeypatch.setattr(settings, "report_date_closes", {})  # REPORT_DATE_CLOSES='{}' brings it back
    assert client.get("/api/dashboard").json()["kpis"]["total_births"] == 3
