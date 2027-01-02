"""Festive Season Management Report: compares the reporting days, works out observations from the data
and quotes those figures in recommendations for real-time facility-level reporting.

Everything is calculated each time the report is generated, so corrections (for example after Province
reopens a district-day) show up straight away."""

from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from statistics import median

from sqlalchemy.orm import Session

from ..config import SAST, get_settings
from ..locations import DISTRICTS, LOCATION_DATA, facilities_in, municipalities_for
from ..models import Delivery, as_utc
from ..schemas import TIME_SLOTS
from .dashboard import AGE_GROUPS, filtered_query
from .duplicates import find_duplicate_groups
from .reporting import _slot_end
from .signoff import signoff_status

MIN_AREA_BIRTHS = 20  # an area needs at least this many births before it is called out as an outlier
OUTLIER_POINTS = 10  # percentage points above/below the overall rate that counts as an outlier
EARLY_TOLERANCE_MIN = 10  # captured this long before the recorded birth time = a time error


def pct(n: int, d: int) -> float | None:
    return round(100 * n / d, 1) if d else None


def day_label(d: date) -> str:
    return f"{d.day} {d:%b %Y}"


def _birth_moment(d: Delivery) -> datetime | None:
    if d.delivery_time:
        return datetime.combine(d.report_date, d.delivery_time, SAST)
    if d.time_slot in TIME_SLOTS:
        return _slot_end(d.report_date, d.time_slot)
    return None


def _is_caesarean(d: Delivery) -> bool:
    return bool(d.birth_mode and d.birth_mode.startswith("Caesarean"))


def _facility_places() -> dict[str, tuple[str, str]]:
    out = {}
    for dist in DISTRICTS:
        for muni in LOCATION_DATA["municipalities"][dist]:
            for fac in LOCATION_DATA["facilities"].get(muni, []):
                out[fac] = (muni, dist)
    return out


def _day_figures(rows: list[Delivery], facilities: list[str]) -> dict:
    births = [d for d in rows if not d.no_births_to_report]
    babies = [b for d in births for b in d.babies]
    weighed = [b.weight for b in babies if b.weight]
    with_mode = [d for d in births if d.birth_mode]
    teen_babies = sum(len(d.babies) for d in births if (a := d.mother_age) is not None and 10 <= a <= 19)
    girls_10_14 = sum(1 for d in births if (a := d.mother_age) is not None and 10 <= a <= 14)
    slots = Counter()
    for d in births:
        if d.time_slot:
            slots[d.time_slot] += len(d.babies)
    hours = Counter(d.delivery_time.hour for d in births if d.delivery_time)

    # Timeliness: time from birth (or the end of its slot) to capture.
    lags = []
    for d in births:
        if (moment := _birth_moment(d)) and d.created_at:
            lags.append((as_utc(d.created_at) - moment).total_seconds() / 3600)
    early = sum(1 for h in lags if h < -EARLY_TOLERANCE_MIN / 60)
    ok = [h for h in lags if h >= -EARLY_TOLERANCE_MIN / 60]

    reported = {d.facility for d in rows if d.facility}
    slot_cover = {(d.facility, d.time_slot) for d in rows if d.facility and d.time_slot}
    in_scope = set(facilities)
    nil_only = {f for f in reported if all(d.no_births_to_report for d in rows if d.facility == f)}

    return {
        "births": len(babies),
        "deliveries": len(births),
        "males": sum(1 for b in babies if b.gender == "Male"),
        "females": sum(1 for b in babies if b.gender == "Female"),
        "caesareans": sum(1 for d in with_mode if _is_caesarean(d)),
        "with_mode": len(with_mode),
        "caesarean_rate": pct(sum(1 for d in with_mode if _is_caesarean(d)), len(with_mode)),
        "bba": sum(1 for d in births if d.born_before_arrival),
        "teen_babies": teen_babies,
        "teen_rate": pct(teen_babies, len(babies)),
        "girls_10_14": girls_10_14,
        "low_bw": sum(1 for w in weighed if w < 2500),
        "weighed": len(weighed),
        "low_bw_rate": pct(sum(1 for w in weighed if w < 2500), len(weighed)),
        "multiple_sets": sum(1 for d in births if len(d.babies) > 1),
        "nil_reports": sum(1 for d in rows if d.no_births_to_report),
        "facilities_reporting": len(reported & in_scope) if in_scope else len(reported),
        "facilities_total": len(in_scope),
        "silent_facilities": sorted(in_scope - reported, key=str.lower),
        "nil_only_facilities": len(nil_only),
        "slots_reported": len({s for s in slot_cover if s[0] in in_scope}),
        "slots_expected": len(in_scope) * len(TIME_SLOTS),
        "slots": {s: slots.get(s, 0) for s in TIME_SLOTS},
        "hours": hours,
        # Data quality
        "timed": len(lags),
        "lag_6h": sum(1 for h in ok if h <= 6),
        "lag_24h": sum(1 for h in ok if 6 < h <= 24),
        "lag_over": sum(1 for h in ok if h > 24),
        "captured_early": early,
        "median_lag_h": round(median(ok), 1) if ok else None,
        "missing_time": sum(1 for d in births if not d.delivery_time),
        "missing_mode": sum(1 for d in births if not d.birth_mode),
        "missing_dob": sum(1 for d in births if not d.mother_dob),
        "missing_weight": sum(1 for b in babies if not b.weight),
        "extreme_weight": sum(1 for w in weighed if w < 1000 or w >= 5000),
        "duplicate_groups": len(find_duplicate_groups(births)),
    }


def _sum_days(days: list[dict]) -> dict:
    """Both days together, for the 'Both days' column and the combined observations."""
    keys = ("births", "deliveries", "males", "females", "caesareans", "with_mode", "bba", "teen_babies",
            "girls_10_14", "low_bw", "weighed", "multiple_sets", "nil_reports", "slots_reported",
            "slots_expected", "timed", "lag_6h", "lag_24h", "lag_over", "captured_early", "missing_time",
            "missing_mode", "missing_dob", "missing_weight", "extreme_weight", "duplicate_groups")
    out = {k: sum(d[k] for d in days) for k in keys}
    out["caesarean_rate"] = pct(out["caesareans"], out["with_mode"])
    out["teen_rate"] = pct(out["teen_babies"], out["births"])
    out["low_bw_rate"] = pct(out["low_bw"], out["weighed"])
    out["slots"] = {s: sum(d["slots"][s] for d in days) for s in TIME_SLOTS}
    out["hours"] = sum((d["hours"] for d in days), Counter())
    silent_sets = [set(d["silent_facilities"]) for d in days]
    out["silent_all_days"] = sorted(set.intersection(*silent_sets) if silent_sets else set(), key=str.lower)
    return out


def _areas(rows: list[Delivery], days: list[date], group_field: str, names: list[str]) -> list[dict]:
    acc: dict[str, dict] = {n: {"name": n, "per_day": dict.fromkeys(days, 0), "births": 0, "deliveries": 0,
                                "cs": 0, "with_mode": 0, "teen": 0, "bba": 0} for n in names}
    for d in rows:
        if d.no_births_to_report:
            continue
        a = acc.setdefault(getattr(d, group_field) or "Unknown",
                           {"name": getattr(d, group_field) or "Unknown", "per_day": dict.fromkeys(days, 0),
                            "births": 0, "deliveries": 0, "cs": 0, "with_mode": 0, "teen": 0, "bba": 0})
        n = len(d.babies)
        a["per_day"][d.report_date] = a["per_day"].get(d.report_date, 0) + n
        a["births"] += n
        a["deliveries"] += 1
        if d.birth_mode:
            a["with_mode"] += 1
            a["cs"] += _is_caesarean(d)
        if (age := d.mother_age) is not None and 10 <= age <= 19:
            a["teen"] += n
        a["bba"] += d.born_before_arrival
    for a in acc.values():
        a["cs_rate"] = pct(a["cs"], a["with_mode"])
        a["teen_rate"] = pct(a["teen"], a["births"])
    return sorted(acc.values(), key=lambda a: a["name"].lower())


def _signoff(db: Session, days: list[date], districts: list[str], now: datetime) -> list[dict]:
    per_district: dict[str, dict] = {name: {"district": name, "days": {}, "reopens": 0} for name in districts}
    for day in days:
        status = signoff_status(db, day, districts, now)
        deadline = datetime.fromisoformat(status["deadline"])
        for r in status["districts"]:
            row = per_district[r["district"]]
            row["reopens"] += len(r["history"])
            if r["confirmed"]:
                at = datetime.fromisoformat(r["confirmed_at"])
                row["days"][day] = {"state": "on_time" if at <= deadline else "late", "at": at}
            else:
                row["days"][day] = {"state": "overdue" if status["deadline_passed"] else "pending", "at": None}
    return list(per_district.values())


def compute_management(db: Session, *, district: str | None = None, local_municipality: str | None = None,
                       now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    days = get_settings().visible_report_dates(now)
    facilities = facilities_in(district, local_municipality)
    if local_municipality:
        group_field, level, names = "facility", "Facility", facilities
    elif district:
        group_field, level, names = "local_municipality", "Sub-district", municipalities_for(district)
    else:
        group_field, level, names = "district", "District", list(DISTRICTS)

    all_rows: list[Delivery] = []
    per_day = []
    for day in days:
        rows = list(db.scalars(filtered_query(day, district, local_municipality)))
        all_rows += rows
        per_day.append({"date": day, **_day_figures(rows, facilities)})
    both = _sum_days(per_day)

    places = _facility_places()
    bba_by_facility = Counter(d.facility for d in all_rows if not d.no_births_to_report and d.born_before_arrival)
    m = {
        "scope": {"name": local_municipality or district or "Eastern Cape", "level": level,
                  "district": district, "local_municipality": local_municipality},
        "days": per_day,
        "both": both,
        "areas": _areas(all_rows, days, group_field, names),
        "bba_by_facility": bba_by_facility.most_common(5),
        "silent_all_days": [(f, *places.get(f, ("", ""))) for f in both["silent_all_days"]],
        "signoff": _signoff(db, days, [district] if district else list(DISTRICTS), now),
        "generated_at": now,
    }
    m["observations"] = observations(m)
    m["recommendations"] = recommendations(m)
    return m


# ---------------------------------------------------------------- narrative
def _n(v) -> str:
    return f"{v:,}".replace(",", " ")


def _change(a: int, b: int) -> str:
    diff = b - a
    rel = f", {diff / a * 100:+.0f}%" if a else ""
    return f"{'+' if diff > 0 else ''}{_n(diff)}{rel}"


def _names(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def observations(m: dict) -> list[str]:
    days, both, areas, level = m["days"], m["both"], m["areas"], m["scope"]["level"].lower()
    total = both["births"]
    if not total:
        return ["No births have been recorded for this area on the reporting days."]
    out = []
    labels = [day_label(d["date"]) for d in days]

    if len(days) >= 2:
        a, b = days[0]["births"], days[-1]["births"]
        trend = "rose" if b > a else "fell" if b < a else "stayed level"
        out.append(f"{_n(total)} babies were born to {_n(both['deliveries'])} mothers across the {len(days)} "
                   f"reporting days. Births {trend} from {_n(a)} on {labels[0]} to {_n(b)} on {labels[-1]}"
                   f"{f' ({_change(a, b)})' if a != b else ''}.")
        moved = sorted((x for x in areas if x["per_day"].get(days[-1]["date"], 0) != x["per_day"].get(days[0]["date"], 0)),
                       key=lambda x: x["per_day"].get(days[-1]["date"], 0) - x["per_day"].get(days[0]["date"], 0))
        if moved:
            down, up = moved[0], moved[-1]
            delta = lambda x: x["per_day"].get(days[-1]["date"], 0) - x["per_day"].get(days[0]["date"], 0)  # noqa: E731
            parts = []
            if delta(up) > 0:
                parts.append(f"the biggest increase was in {up['name']} ({_change(up['per_day'][days[0]['date']], up['per_day'][days[-1]['date']])})")
            if delta(down) < 0:
                parts.append(f"the biggest drop was in {down['name']} ({_change(down['per_day'][days[0]['date']], down['per_day'][days[-1]['date']])})")
            if parts:
                out.append(f"By {level}, {' and '.join(parts)}.")
    else:
        out.append(f"{_n(total)} babies were born to {_n(both['deliveries'])} mothers on {labels[0]}.")

    top = max(areas, key=lambda x: x["births"])
    if len(areas) > 1 and top["births"]:
        out.append(f"{top['name']} recorded the most births: {_n(top['births'])}, or {pct(top['births'], total)}% "
                   f"of the total.")

    slot, n_slot = max(both["slots"].items(), key=lambda kv: kv[1])
    if n_slot:
        line = f"The busiest time slot was {slot} with {_n(n_slot)} births ({pct(n_slot, total)}%)"
        if both["hours"]:
            hour, n_hour = both["hours"].most_common(1)[0]
            line += f"; the single busiest hour was {hour:02d}:00 to {hour:02d}:59 ({_n(n_hour)} deliveries)"
        out.append(line + ". Staffing of labour wards and theatre should follow this pattern.")

    if (cs := both["caesarean_rate"]) is not None:
        high = [x for x in areas if x["births"] >= MIN_AREA_BIRTHS and x["cs_rate"] is not None
                and x["cs_rate"] >= cs + OUTLIER_POINTS]
        low = [x for x in areas if x["births"] >= MIN_AREA_BIRTHS and x["cs_rate"] is not None
               and x["cs_rate"] <= cs - OUTLIER_POINTS]
        line = f"The caesarean rate was {cs}% of deliveries"
        if high:
            line += ". Well above that: " + _names([f"{x['name']} ({x['cs_rate']}%)" for x in high[:4]])
        if low:
            line += ". Well below: " + _names([f"{x['name']} ({x['cs_rate']}%)" for x in low[:4]])
        out.append(line + ".")

    if both["teen_babies"]:
        line = f"{_n(both['teen_babies'])} babies ({both['teen_rate']}%) were born to mothers aged 10 to 19"
        ranked = sorted((x for x in areas if x["births"] >= MIN_AREA_BIRTHS and x["teen_rate"] is not None),
                        key=lambda x: -x["teen_rate"])
        if ranked and both["teen_rate"] is not None and ranked[0]["teen_rate"] >= both["teen_rate"] + OUTLIER_POINTS / 2:
            line += f"; the highest share was in {ranked[0]['name']} ({ranked[0]['teen_rate']}%)"
        out.append(line + ".")
    if both["girls_10_14"]:
        out.append(f"{_n(both['girls_10_14'])} of the mothers were girls aged 10 to 14. Every one of these births "
                   f"must be followed up through the mandatory child-protection and sexual-offence reporting "
                   f"procedures.")

    if both["bba"]:
        line = (f"{_n(both['bba'])} babies were born before arrival at a facility "
                f"({pct(both['bba'], both['deliveries'])}% of deliveries)")
        if m["bba_by_facility"] and m["bba_by_facility"][0][1] >= 2:
            fac, n = m["bba_by_facility"][0]
            line += f"; {fac} received the most ({_n(n)})"
        out.append(line + ". These point to transport, access or late-presentation problems worth following up.")

    if both["low_bw_rate"] is not None:
        out.append(f"{_n(both['low_bw'])} babies weighed under 2 500 g ({both['low_bw_rate']}% of babies weighed), "
                   f"and there were {_n(both['multiple_sets'])} sets of multiple births.")
    if both["males"] and both["females"]:
        out.append(f"{_n(both['males'])} boys and {_n(both['females'])} girls were born: "
                   f"{round(100 * both['males'] / both['females'])} boys per 100 girls.")
    if m["silent_all_days"]:
        n = len(m["silent_all_days"])
        out.append(f"{_n(n)} {'facility' if n == 1 else 'facilities'} in this area sent no report at all (neither "
                   f"births nor NIL) on any reporting day. {'It is' if n == 1 else 'They are'} listed under data "
                   f"quality.")
    return out


def recommendations(m: dict) -> list[tuple[str, list[str]]]:
    b = m["both"]
    timed = b["timed"] or 0
    within6 = pct(b["lag_6h"], timed)
    over24 = pct(b["lag_over"], timed)
    coverage = pct(b["slots_reported"], b["slots_expected"])
    rows = m["signoff"]
    cells = [c for r in rows for c in r["days"].values()]
    on_time = sum(c["state"] == "on_time" for c in cells)
    reopens = sum(r["reopens"] for r in rows)
    missing = b["missing_time"] + b["missing_mode"] + b["missing_dob"] + b["missing_weight"]

    def fig(v, unit="%"):
        return "-" if v is None else f"{v}{unit}"

    return [
        ("Patient care", [
            f"Use the live time-slot and hourly picture to staff labour wards, theatres and neonatal care for the "
            f"busy hours. Over these days the busiest slot held {fig(pct(max(b['slots'].values()), b['births']))} "
            f"of births.",
            f"Flag high-risk births as they are captured so that follow-up starts the same day: births to girls aged "
            f"10 to 14 ({_n(b['girls_10_14'])} here) for child protection, low-birth-weight babies "
            f"({_n(b['low_bw'])}) for kangaroo mother care and neonatal follow-up, and births before arrival "
            f"({_n(b['bba'])}) for review of transport and access.",
            f"Review caesarean rates by facility every week, not after the season; the rate here was "
            f"{fig(b['caesarean_rate'])}. Sustained outliers in either direction call for a clinical audit.",
        ]),
        ("Data flow", [
            f"Capture at the facility at the time of birth, not at district level afterwards. In these days "
            f"{fig(within6)} of birth records were captured within 6 hours of the birth and {fig(over24)} "
            f"more than 24 hours later.",
            f"Make every time slot a reporting point, with a NIL report when there were no births. "
            f"{fig(coverage)} of facility time slots had a report here; the gaps make it impossible to tell "
            f"'no births' from 'not reported'.",
            "Give facilities without connectivity a standard offline route (paper form sent by photo, captured by "
            "the district within the same slot) and work towards devices and data bundles for every labour ward.",
        ]),
        ("Data management", [
            f"Keep the district confirmation step and its deadline. {_n(on_time)} of {_n(len(cells))} district-day "
            f"confirmations were made on time; a fixed daily or weekly sign-off gives Province a figure it can "
            f"publish with confidence.",
            f"Keep corrections controlled: locked days are reopened by Province with a recorded reason "
            f"({_n(reopens)} reopen(s) in this period), so every change to confirmed figures is traceable.",
            "Assign a named data capturer and a named verifier at every facility, with access removed when staff "
            "move, and link the facility figures to existing routine systems such as DHIS so the same birth is not "
            "counted twice in different places.",
        ]),
        ("Data quality", [
            f"Build the checks into capture rather than cleaning afterwards. This period had {_n(missing)} missing "
            f"key fields, {_n(b['captured_early'])} record(s) captured before the recorded time of birth and "
            f"{_n(b['extreme_weight'])} extreme birth weight(s) to verify.",
            f"Run the duplicate check daily: it found {_n(b['duplicate_groups'])} group(s) of potential duplicates "
            f"across these days. Catching them the same day, while the register is at hand, is much cheaper than "
            f"an audit later.",
            "Feed the data-quality figures in this report back to each facility monthly, so that the people who "
            "capture the data see how complete and timely their own reporting is.",
        ]),
    ]
