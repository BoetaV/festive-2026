"""Potential duplicates: same facility and day, at least 4 of 5 points nearly the same."""

from datetime import date, time

from app.models import Baby, Delivery, Role
from app.services.duplicates import find_duplicate_groups, match_points

from .conftest import FACILITY, login, make_user
from .test_api import BIRTH


def rec(id_, *, name="Thandi", surname="Mokoena", dob=date(2010, 6, 1), babies=(("Female", 3100),),
        at=time(3, 15), facility="Butterworth Hospital", day=date(2027, 1, 1), nil=False) -> Delivery:
    d = Delivery(id=id_, district="Amathole DM", local_municipality="Mnquma LM", facility=facility,
                 report_date=day, no_births_to_report=nil, mother_name=name, mother_surname=surname,
                 mother_dob=dob, delivery_time=at)
    d.babies = [Baby(gender=g, weight=w) for g, w in babies]
    return d


def test_spec_example_matches_on_all_five_points():
    a = rec(1)
    b = rec(2, name="Thandie ", babies=(("Female", 3150),), at=time(3, 40))
    assert match_points(a, b) == {"name": True, "surname": True, "dob": True, "babies": True, "time": True}
    assert [[d.id for d in g] for g in find_duplicate_groups([a, b])] == [[1, 2]]


def test_four_of_five_is_enough_three_is_not():
    a = rec(1)
    assert find_duplicate_groups([a, rec(2, at=time(9, 0))])  # time differs
    assert not find_duplicate_groups([a, rec(3, at=time(9, 0), babies=(("Male", 3100),))])


def test_near_names_and_swapped_dob():
    assert match_points(rec(1), rec(2, surname="Mokwena"))["surname"]
    assert not match_points(rec(1), rec(2, surname="Ndlovu"))["surname"]
    assert not match_points(rec(1, name="Ann"), rec(2, name="Amy"))["name"]  # short names: one letter only
    assert match_points(rec(1, dob=date(2010, 3, 6)), rec(2, dob=date(2010, 6, 3)))["dob"]
    assert not match_points(rec(1, dob=date(2010, 3, 6)), rec(2, dob=date(2011, 6, 3)))["dob"]


def test_babies_need_same_count_sex_and_weight_within_100g():
    twins = (("Female", 2300), ("Male", 2600))
    assert match_points(rec(1, babies=twins), rec(2, babies=(("Male", 2650), ("Female", 2250))))["babies"]
    assert not match_points(rec(1, babies=twins), rec(2, babies=(("Female", 2300),)))["babies"]
    assert not match_points(rec(1), rec(2, babies=(("Female", 3201),)))["babies"]


def test_other_facility_other_day_and_nil_are_never_duplicates():
    a = rec(1)
    assert not find_duplicate_groups([a, rec(2, facility="Nqamakwe CHC")])
    assert not find_duplicate_groups([a, rec(3, day=date(2026, 12, 25))])
    assert not find_duplicate_groups([a, rec(4, nil=True)])


def test_missing_details_do_not_match_or_crash():
    blank = rec(2, name=None, surname=None, dob=None, babies=(("Female", None),), at=None)
    assert match_points(rec(1), blank) == {"name": False, "surname": False, "dob": False,
                                           "babies": False, "time": False}
    assert not find_duplicate_groups([rec(1), blank])


def test_three_copies_form_one_group():
    groups = find_duplicate_groups([rec(1), rec(2, at=time(3, 30)), rec(3, name="Thandiwe", at=time(3, 50)),
                                    rec(4, name="Zanele", surname="Dube", dob=date(1990, 1, 1))])
    assert [[d.id for d in g] for g in groups] == [[1, 2, 3]]


def test_duplicates_endpoint_is_scoped_and_shows_differences(client):
    make_user("11111111", Role.user, **FACILITY)
    login(client, "11111111")
    first = client.post("/api/deliveries", json=BIRTH).json()
    client.post("/api/deliveries", json={**BIRTH, "mother_name": "Thandie", "delivery_time": "03:40"})
    client.post("/api/deliveries", json={**BIRTH, "mother_name": "Zanele", "mother_surname": "Dube",
                                         "mother_dob": "1990-01-01"})
    r = client.get("/api/deliveries/duplicates", params={"report_date": "2027-01-01"})
    assert r.status_code == 200, r.text
    groups = r.json()
    assert len(groups) == 1 and groups[0]["facility"] == "Butterworth Hospital"
    recs = groups[0]["records"]
    assert [x["id"] for x in recs][0] == first["id"] and len(recs) == 2
    assert recs[0]["differs"] == [] and recs[1]["differs"] == ["name", "time"]

    make_user("55555555", Role.user, district="OR Tambo DM", local_municipality="Nyandeni LM",
              facility="Canzibe Hospital")
    login(client, "55555555")
    assert client.get("/api/deliveries/duplicates").json() == []  # other facility's records are out of scope
