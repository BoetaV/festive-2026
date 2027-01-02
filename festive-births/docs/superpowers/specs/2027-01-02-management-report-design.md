# Festive Season Management Report (25 Dec 2026 + 1 Jan 2027) — short design

**Intent.** Collection for both reporting days is over. Management wants one report, separate from the
Dashboard PDF, that compares the two days, says what the data shows, and closes with recommendations on
how real-time facility-level reporting could improve patient care, data flow, data management and data
quality. The recommendations are meant to support the case for using this reporting model beyond the festive season.

**Bringing 25 December back.**
- A "closed" reporting day (`REPORT_DATE_CLOSES`, 25 Dec since 31 Dec 00:00 SAST) is now **visible but
  read-only**. It shows on the dashboard, lists, reports and exports again, but nothing can be captured,
  edited or deleted on it (HTTP 423).
- New `Settings.visible_report_dates()` covers every opened day and drives viewing.
  `active_report_dates()` still means "open for capture".
- `/api/meta.report_dates` is now the visible days, and a new `capture_report_dates` lists the capture days.
  The capture form and the sign-off confirm dialog use `capture_report_dates`.
- 1 January keeps its sign-off lock, with Province reopening for corrections. The season lock on 10 January still applies to both days.

**Report.**
- `GET /api/reports/management-pdf?district=&local_municipality=`, for superuser and province users.
  District users always get their own district.
- The report is audited.
- Sections:
  1. Both days side by side: births, deliveries, males and females, caesarean rate, BBA, teen births, low
     birth weight, multiples, NIL reports, facilities reporting, and the change between the days.
  2. Per-area comparison: district, or sub-district when a district is selected.
  3. Observations: plain-language findings worked out from the data each time the report is generated.
     They cover the change in births, the areas that moved most, the busiest slot and hour, caesarean and
     teen outliers against the overall rate, births to girls aged 10–14, BBA concentration, low birth
     weight and multiples. An area needs at least 20 births before it is called an outlier.
  4. Data quality and timeliness:
     - capture delay from the time of birth (under 6 h, 6–24 h, over 24 h)
     - records captured before the recorded birth time
     - missing fields
     - extreme weights (under 1 000 g, or 5 000 g and over)
     - potential duplicates (the existing 4-of-5 rule)
     - facilities silent on a day or on both days
     - district confirmation on time, late, or not done, and reopens
  5. Recommendations under four headings (patient care, data flow, data management, data quality). The
     text is fixed; each point quotes a figure from sections 1–4.

**Approaches considered.**
- (a) In-app report that works out its findings from the data. **Chosen**: the live database can't be
  reached from here, and the report stays current if Province reopens a day for corrections.
- (b) A one-off document written by hand from the exports. Rejected by the user.

**Left to the builder.** PDF layout reuses the Dashboard PDF styling (ECDoH green and gold, Montserrat).
