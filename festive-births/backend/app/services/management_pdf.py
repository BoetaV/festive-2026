"""PDF for the Festive Season Management Report, in the same ECDoH styling as the Dashboard PDF."""

import io
from datetime import datetime
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer

from ..config import SAST
from .exports import (
    CONTENT_W, DEEP, FOOTER_BAND, GOLD, GREEN, LOGO, MARGIN, MUTED, PAGE_H, PAGE_W, PALE, RING, WHITE_BAND,
    _clip, _draw_footer, _fmt, _section, _style, _table, _tracked, _tracked_width, FONT,
)
from .management import MIN_AREA_BIRTHS, _change, day_label, pct

HERO_BAND = 50 * mm
BODY = _style("mgmt_body", "regular", 9.5, colors.black, leading=13.5)
BULLET = _style("mgmt_bullet", "regular", 9.5, colors.black, leading=13.5, leftIndent=11, bulletIndent=1,
                spaceAfter=4)
SUB = _style("mgmt_sub", "bold", 10, GREEN, leading=13, spaceBefore=4, spaceAfter=3)
NOTE = _style("mgmt_note", "regular", 7.8, MUTED, leading=10.5)


def _pc(v) -> str:
    return "-" if v is None else f"{v}%"


def _share(n: int, d: int) -> str:
    p = pct(n, d)
    return _fmt(n) if p is None else f"{_fmt(n)} ({p}%)"


def management_pdf(m: dict, generated_by: str) -> bytes:
    buf = io.BytesIO()
    title = f"{m['scope']['name']} Management Report"
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN,
                            topMargin=18 * mm, bottomMargin=FOOTER_BAND + 8 * mm, title=title,
                            author="Eastern Cape Department of Health")
    days, both = m["days"], m["both"]
    labels = [day_label(d["date"]) for d in days]
    two = len(days) >= 2
    generated = f"Generated {datetime.now(SAST):%d %B %Y %H:%M} by {generated_by}"
    period = " and ".join(f"{d['date'].day} {d['date']:%B %Y}" for d in days)

    def first_page(c, doc_):
        c.saveState()
        top = PAGE_H
        c.drawImage(str(LOGO), MARGIN, top - WHITE_BAND + 4 * mm, width=62 * mm, height=62 * mm * 112 / 378,
                    preserveAspectRatio=True, mask="auto")
        c.setFillColor(DEEP)
        c.setFont(FONT["black"], 13)
        c.drawRightString(PAGE_W - MARGIN, top - 13 * mm, "FESTIVE BIRTHS")
        sw = _tracked_width("SEASON 2026/27", FONT["bold"], 7.5, 1.2)
        _tracked(c, PAGE_W - MARGIN - sw, top - 18.5 * mm, "SEASON 2026/27", FONT["bold"], 7.5, 1.2, GREEN)
        c.setFillColor(GOLD)
        c.rect(0, top - WHITE_BAND - 2.5 * mm, PAGE_W, 2.5 * mm, stroke=0, fill=1)
        y0 = top - WHITE_BAND - 2.5 * mm - HERO_BAND
        band_top = y0 + HERO_BAND
        c.setFillColor(GREEN)
        c.rect(0, y0, PAGE_W, HERO_BAND, stroke=0, fill=1)
        c.saveState()
        path = c.beginPath()
        path.rect(0, y0, PAGE_W, HERO_BAND)
        c.clipPath(path, stroke=0, fill=0)
        c.setStrokeColor(RING)
        c.setLineWidth(9 * mm)
        c.circle(PAGE_W + 2 * mm, band_top + 2 * mm, 38 * mm, stroke=1, fill=0)
        c.restoreState()
        x, w = MARGIN + 2 * mm, CONTENT_W - 30 * mm
        _tracked(c, x, band_top - 12 * mm, "FESTIVE SEASON 2026/27 · MANAGEMENT INSIGHT", FONT["extrabold"], 8,
                 2, GOLD)
        c.setFillColor(colors.white)
        c.setFont(FONT["black"], 22)
        c.drawString(x, band_top - 24 * mm, "Management Report")
        c.setFont(FONT["semibold"], 9.5)
        c.drawString(x, band_top - 32 * mm, _clip(f"{m['scope']['name']} · {period}", FONT["semibold"], 9.5, w))
        c.setFillColor(PALE)
        c.setFont(FONT["regular"], 7.5)
        c.drawString(x, y0 + 6 * mm, _clip(generated, FONT["regular"], 7.5, w))
        _draw_footer(c, doc_.page)
        c.restoreState()

    def later_pages(c, doc_):
        c.saveState()
        c.setFillColor(GOLD)
        c.rect(0, PAGE_H - 2.5 * mm, PAGE_W, 2.5 * mm, stroke=0, fill=1)
        _tracked(c, MARGIN, PAGE_H - 10 * mm, "FESTIVE SEASON MANAGEMENT REPORT", FONT["extrabold"], 8, 1.2, GREEN)
        c.setFillColor(MUTED)
        c.setFont(FONT["regular"], 8)
        c.drawRightString(PAGE_W - MARGIN, PAGE_H - 10 * mm, _clip(m["scope"]["name"], FONT["regular"], 8, 95 * mm))
        _draw_footer(c, doc_.page)
        c.restoreState()

    # Column layout: measure | one column per day | both days (| change when there are two days)
    day_cols = labels + ["Both days"] + (["Change"] if two else [])
    num_w = 25 * mm
    widths = [CONTENT_W - num_w * len(day_cols)] + [num_w] * len(day_cols)

    def row(label, key, fmt=_fmt, change=True):
        vals = [d[key] for d in days]
        out = [label] + [fmt(v) for v in vals] + [fmt(both[key]) if key in both else "-"]
        if two:
            a, b = vals[0], vals[-1]
            if change and isinstance(a, int) and isinstance(b, int):
                out.append(_change(a, b))
            elif change and a is not None and b is not None:
                out.append(f"{b - a:+.1f} pts")
            else:
                out.append("")
        return out

    story = [Spacer(1, WHITE_BAND + 2.5 * mm + HERO_BAND - doc.topMargin + 4 * mm),
             Paragraph(escape(
                 f"This report compares the festive-season reporting days ({period}) for {m['scope']['name']}. "
                 "It sets out the main figures, what they show, how complete and timely the reporting was, and what "
                 "real-time reporting at facility level could achieve if it were used all year."), BODY)]

    story += _section("1. The reporting days at a glance")
    story.append(_table(["Measure"] + day_cols, [
        row("Babies born", "births"),
        row("Mothers delivered", "deliveries"),
        row("Boys", "males"),
        row("Girls", "females"),
        row("Caesarean rate (of deliveries)", "caesarean_rate", _pc),
        row("Born before arrival", "bba"),
        row("Babies of mothers aged 10-19", "teen_babies"),
        row("Mothers aged 10-14", "girls_10_14"),
        row("Low birth weight (under 2 500 g)", "low_bw"),
        row("Multiple-birth sets", "multiple_sets"),
        row("NIL reports", "nil_reports"),
        ["Facilities reporting"] + [f"{_fmt(d['facilities_reporting'])} of {_fmt(d['facilities_total'])}"
                                    for d in days] + ["-"] + ([""] if two else []),
    ], widths=widths))

    level = m["scope"]["level"]
    story += _section(f"2. Births by {level.lower()}")
    area_cols = labels + (["Change"] if two else []) + ["Caesarean", "Teen", "BBA"]
    aw = 21 * mm
    area_rows = []
    for a in m["areas"]:
        per = [a["per_day"].get(d["date"], 0) for d in days]
        if not a["births"] and level == "Facility":
            continue  # silent facilities are listed under data quality
        area_rows.append([a["name"]] + [_fmt(v) for v in per] + ([_change(per[0], per[-1])] if two else [])
                         + [_pc(a["cs_rate"]), _pc(a["teen_rate"]), _fmt(a["bba"])])
    total = (["Total"] + [_fmt(d["births"]) for d in days] + ([_change(days[0]["births"], days[-1]["births"])]
                                                              if two else [])
             + [_pc(both["caesarean_rate"]), _pc(both["teen_rate"]), _fmt(both["bba"])])
    story.append(_table([level] + area_cols, area_rows,
                        widths=[CONTENT_W - aw * len(area_cols)] + [aw] * len(area_cols), total=total))
    story.append(Spacer(1, 2 * mm))
    story.append(Paragraph("Caesarean = share of deliveries by caesarean section; Teen = share of babies born to "
                           "mothers aged 10-19; BBA = babies born before arrival.", NOTE))

    story += _section("Births per time slot")
    slot_rows = [[s] + [_fmt(d["slots"][s]) for d in days] + [_share(both["slots"][s], both["births"])]
                 for s in both["slots"]]
    sw_ = 30 * mm
    story.append(_table(["Time slot"] + labels + ["Both days"], slot_rows,
                        widths=[CONTENT_W - sw_ * (len(labels) + 1)] + [sw_] * (len(labels) + 1)))

    story += _section("3. What the data shows")
    story += [Paragraph(escape(o), BULLET, bulletText="•") for o in m["observations"]]

    story += _section("4. Data quality and timeliness")
    story.append(Paragraph(
        "Time to capture is measured from the recorded time of birth (or the end of its time slot when no time was "
        "recorded) to the moment the record was saved in the system.", NOTE))
    story.append(Spacer(1, 2 * mm))

    def share_row(label, key, denom="timed"):
        return ([label] + [_share(d[key], d[denom]) for d in days] + [_share(both[key], both[denom])]
                + ([""] if two else []))

    q_rows = [
        share_row("Captured within 6 hours of birth", "lag_6h"),
        share_row("Captured 6 to 24 hours after birth", "lag_24h"),
        share_row("Captured more than 24 hours after birth", "lag_over"),
        ["Median time from birth to capture"] + [_fmt(d["median_lag_h"]) + " h" if d["median_lag_h"] is not None
                                                 else "-" for d in days] + ["-"] + ([""] if two else []),
        row("Captured before the recorded birth time", "captured_early", change=False),
        row("Records with no time of birth", "missing_time", change=False),
        row("Records with no mode of delivery", "missing_mode", change=False),
        row("Records with no mother's date of birth", "missing_dob", change=False),
        row("Babies with no birth weight", "missing_weight", change=False),
        row("Weights under 1 000 g or 5 000 g+ (verify)", "extreme_weight", change=False),
        row("Potential duplicate groups", "duplicate_groups", change=False),
        ["Facility time slots reported (births or NIL)"]
        + [_share(d["slots_reported"], d["slots_expected"]) for d in days]
        + [_share(both["slots_reported"], both["slots_expected"])] + ([""] if two else []),
        ["Facilities with no report at all"] + [_fmt(len(d["silent_facilities"])) for d in days]
        + [f"{_fmt(len(both['silent_all_days']))} on every day"] + ([""] if two else []),
    ]
    q_cols = labels + ["Both days"]  # no change column: these are counts to act on, not trends
    q_w = 30 * mm
    story.append(_table(["Measure"] + q_cols, [r[:len(q_cols) + 1] for r in q_rows],
                        widths=[CONTENT_W - q_w * len(q_cols)] + [q_w] * len(q_cols)))

    story += _section("District confirmation of data")
    state = {"on_time": "On time", "late": "Late", "overdue": "Not confirmed", "pending": "Not yet due"}
    so_rows = []
    for r in m["signoff"]:
        cells = []
        for d in days:
            c = r["days"].get(d["date"])
            if not c:
                cells.append("-")
            elif c["at"]:
                cells.append(f"{state[c['state']]} ({c['at'].astimezone(SAST):%d %b %H:%M})")
            else:
                cells.append(state[c["state"]])
        so_rows.append([r["district"]] + cells + [_fmt(r["reopens"])])
    cw = 42 * mm
    story.append(_table(["District"] + labels + ["Reopened"], so_rows,
                        widths=[CONTENT_W - cw * len(labels) - 22 * mm] + [cw] * len(labels) + [22 * mm]))
    story.append(Spacer(1, 2 * mm))
    story.append(Paragraph("Deadline: 16h00 on the day after each reporting day. Times are the latest confirmation.",
                           NOTE))

    if m["silent_all_days"]:
        story += _section(f"Facilities with no report on any day ({_fmt(len(m['silent_all_days']))})")
        story.append(_table(["Facility", "Sub-district", "District"],
                            [[f, muni, dist] for f, muni, dist in m["silent_all_days"]],
                            widths=[CONTENT_W - 100 * mm, 55 * mm, 45 * mm]))

    story += _section("5. Recommendations: real-time reporting at facility level")
    story.append(Paragraph(escape(
        "The festive-season exercise showed that facilities can report births within hours, by time slot, with "
        "district verification and provincial oversight. Used routinely, the same model would help in four areas."),
        BODY))
    for heading, points in m["recommendations"]:
        block = [Paragraph(escape(heading), SUB)] + [Paragraph(escape(p), BULLET, bulletText="•") for p in points]
        story.append(KeepTogether(block))

    story.append(Spacer(1, 5 * mm))
    story.append(Paragraph(escape(
        "How to read this report: all figures are calculated from the data in the system at the time the report "
        "was generated, so corrections made after a day is reopened are included. An area is only named as an "
        f"outlier when it recorded at least {MIN_AREA_BIRTHS} births. This report supports management decisions "
        "and is not a clinical audit."), NOTE))

    doc.build(story, onFirstPage=first_page, onLaterPages=later_pages)
    return buf.getvalue()
