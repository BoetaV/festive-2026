"""Potential duplicate birth records.

Two birth records are potential duplicates when they come from the same facility on the same
reporting day and agree on at least 4 of these 5 points (case and extra spaces ignored):

- mother's name: same or nearly the same (a typo or two)
- mother's surname: same or nearly the same
- mother's date of birth: same date, or day and month swapped
- babies: same number; each baby's sex matches and weight is within 100 g
- delivery time: within 60 minutes

NIL reports are never duplicates. Missing details simply don't match.
"""

from collections import defaultdict
from collections.abc import Iterable

from ..models import Delivery

POINTS = ("name", "surname", "dob", "babies", "time")
MIN_POINTS = 4
WEIGHT_TOLERANCE_G = 100
TIME_TOLERANCE_MIN = 60


def _norm(s: str | None) -> str:
    return " ".join((s or "").lower().split())


def _edit_distance(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def similar_name(a: str | None, b: str | None) -> bool:
    """Same, or within one typo for names up to 4 letters and two typos for longer ones."""
    a, b = _norm(a), _norm(b)
    if not a or not b:
        return False
    allowed = 1 if min(len(a), len(b)) <= 4 else 2
    return _edit_distance(a, b) <= allowed


def _dob_match(a: Delivery, b: Delivery) -> bool:
    x, y = a.mother_dob, b.mother_dob
    if not x or not y:
        return False
    return x == y or (x.year == y.year and x.day == y.month and x.month == y.day)


def _baby_key(baby) -> tuple:
    return (baby.gender or "", baby.weight or 0)


def _babies_match(a: Delivery, b: Delivery) -> bool:
    if not a.babies or len(a.babies) != len(b.babies):
        return False
    for x, y in zip(sorted(a.babies, key=_baby_key), sorted(b.babies, key=_baby_key)):
        if not x.gender or x.gender != y.gender or x.weight is None or y.weight is None:
            return False
        if abs(x.weight - y.weight) > WEIGHT_TOLERANCE_G:
            return False
    return True


def _time_match(a: Delivery, b: Delivery) -> bool:
    if not a.delivery_time or not b.delivery_time:
        return False
    minutes = lambda t: t.hour * 60 + t.minute  # noqa: E731
    return abs(minutes(a.delivery_time) - minutes(b.delivery_time)) <= TIME_TOLERANCE_MIN


def match_points(a: Delivery, b: Delivery) -> dict[str, bool]:
    return {
        "name": similar_name(a.mother_name, b.mother_name),
        "surname": similar_name(a.mother_surname, b.mother_surname),
        "dob": _dob_match(a, b),
        "babies": _babies_match(a, b),
        "time": _time_match(a, b),
    }


def differences(a: Delivery, b: Delivery) -> list[str]:
    """The points on which b is not exactly the same as a (to highlight on screen)."""
    same = {
        "name": _norm(a.mother_name) == _norm(b.mother_name),
        "surname": _norm(a.mother_surname) == _norm(b.mother_surname),
        "dob": a.mother_dob == b.mother_dob,
        "babies": sorted(map(_baby_key, a.babies)) == sorted(map(_baby_key, b.babies)),
        "time": a.delivery_time == b.delivery_time,
    }
    return [p for p in POINTS if not same[p]]


def find_duplicate_groups(deliveries: Iterable[Delivery]) -> list[list[Delivery]]:
    """Groups of potential duplicates (each group oldest record first), ordered by facility and day."""
    buckets: dict[tuple, list[Delivery]] = defaultdict(list)
    for d in deliveries:
        if not d.no_births_to_report and d.facility:
            buckets[(d.facility, d.report_date)].append(d)

    groups = []
    for key in sorted(buckets, key=lambda k: (k[0].lower(), k[1])):
        recs = sorted(buckets[key], key=lambda d: d.id)
        parent = list(range(len(recs)))

        def find(i: int) -> int:
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        for i in range(len(recs)):
            for j in range(i + 1, len(recs)):
                if sum(match_points(recs[i], recs[j]).values()) >= MIN_POINTS:
                    parent[find(j)] = find(i)
        members: dict[int, list[Delivery]] = defaultdict(list)
        for i, d in enumerate(recs):
            members[find(i)].append(d)
        groups += [g for g in members.values() if len(g) > 1]
    return groups
