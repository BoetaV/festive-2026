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
    s = Settings(_env_file=None)
    assert s.report_date_opens == {NEW_YEAR: datetime(2026, 12, 31, 0, 0, tzinfo=SAST)}
    assert s.active_report_dates(datetime(2026, 12, 25, 0, 0, tzinfo=SAST)) == [XMAS]
    assert s.active_report_dates(datetime(2026, 12, 30, 23, 59, tzinfo=SAST)) == [XMAS]
    assert s.active_report_dates(datetime(2026, 12, 31, 0, 0, tzinfo=SAST)) == [XMAS, NEW_YEAR]


def test_closed_day_hidden_and_refused_everywhere(client, new_year_closed):
    make_user("12345678", Role.user, **FACILITY)
    login(client, "12345678")
    assert client.get("/api/meta").json()["report_dates"] == ["2026-12-25"]

    r = client.post("/api/deliveries", json=BIRTH)  # BIRTH is dated 1 January 2027
    assert r.status_code == 422 and "report_date" in r.json()["detail"]["field_errors"]
    assert client.post("/api/deliveries", json={**BIRTH, "report_date": "2026-12-25"}).status_code == 201

    for path in ("/api/dashboard", "/api/dashboard/pdf", "/api/dashboard/reporting",
                 "/api/reports/manual-form", "/api/reports/birth-form"):
        assert client.get(path, params={"report_date": "2027-01-01"}).status_code == 422, path
    assert client.get("/api/dashboard", params={"report_date": "2026-12-25"}).status_code == 200


def test_opens_automatically(client, monkeypatch):
    monkeypatch.setattr(settings, "report_date_opens", {NEW_YEAR: datetime.now(timezone.utc) - timedelta(minutes=1)})
    make_user("12345678", Role.user, **FACILITY)
    login(client, "12345678")
    assert client.get("/api/meta").json()["report_dates"] == ["2026-12-25", "2027-01-01"]
    assert client.post("/api/deliveries", json=BIRTH).status_code == 201
