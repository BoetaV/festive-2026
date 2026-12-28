# District Sign-off Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Duplicate check, district "Confirm data as complete" with a server-side lock, Province reopen
with a reason, and a district sign-off status / exception report.

**Architecture:** A new `district_confirmations` table (one row per confirmation; active while
`reopened_at` is null). A `signoff` service answers "is this district-day locked?" and builds the
status report; delivery create/update/delete call it. A pure `duplicates` service scores pairs of
records. A new `signoff` router plus `GET /api/deliveries/duplicates`. Frontend adds dialogs on the
Deliveries page and a status card on Reports and the dashboard.

**Tech Stack:** FastAPI, SQLAlchemy 2, Alembic, pytest; Next.js 16 client components, SWR, shadcn UI.

**Spec:** `docs/superpowers/specs/2026-12-28-district-signoff-design.md`

## Global Constraints

- Deadline: 16h00 SAST on the day after each reporting day; `CONFIRMATION_DEADLINES` overrides per day.
- Confirmation form copy, verbatim: "I have checked the data for duplicates." / "I have verified all
  records for completeness." / "I confirm that this is a true reflection of {District}'s data."
- Locked district-day: no create, edit or delete by anyone (superuser included). HTTP 423.
- Reopen: province or superuser; reason required, at least 10 characters; audit-logged.
- Duplicates: same facility + same reporting day, ≥4 of 5 points (name, surname, DOB, babies, time).
- Only open reporting days (`active_report_dates()`); season lock (`DATA_LOCK_AT`) still applies.
- Province districts: `DISTRICTS` (8).

## Review Focus

1. Editing a record to move it *into* a locked district-day (change of date) → refused, not only the old day.
2. Confirming twice without a reopen → 409, not a second active row.
3. District user confirming another district → 403 (district is forced to their own).
4. Records with missing name, DOB, weight or time → those points simply don't match; no crash.
5. Facility user sees the lock state of their own district only; anonymous gets 401.

---

### Task 1: Model, migration, config deadline

**Files:** Modify `backend/app/models.py`, `backend/app/config.py`; Create
`backend/alembic/versions/a7b8c9d0e1f2_district_confirmations.py`; Test `backend/tests/test_signoff.py`

**Produces:**
- `DistrictConfirmation(id, district: str, report_date: date, confirmed_by_id, confirmed_by, confirmed_at,
  births: int, deliveries: int, nil_reports: int, reopened_at, reopened_by_id, reopened_by, reopen_reason)`
- `Settings.confirmation_deadlines: dict[date, datetime]` (bare times = SAST) and
  `Settings.confirmation_deadline(d: date) -> datetime` (default `d + 1 day 16:00 SAST`).

- [ ] Test `test_default_deadline_is_16h00_next_day`: `confirmation_deadline(date(2027,1,1)) == datetime(2027,1,2,16,0,tzinfo=SAST)`.
- [ ] Implement; migration revises `f3a4b5c6d7e8`; run `pytest tests/test_signoff.py -q` → pass.

### Task 2: Sign-off service and router (confirm, reopen, status, lock on writes)

**Files:** Create `backend/app/services/signoff.py`, `backend/app/routers/signoff.py`; Modify
`backend/app/schemas.py`, `backend/app/main.py`, `backend/app/routers/deliveries.py`; Test `backend/tests/test_signoff.py`

**Produces:**
- `active_confirmation(db, district, report_date) -> DistrictConfirmation | None`
- `ensure_unlocked(db, district, report_date) -> None` (raises HTTPException 423)
- `district_counts(db, district, report_date) -> dict[str, int]` (`births`, `deliveries`, `nil_reports`)
- `GET /api/signoff?report_date=` → `{report_date, deadline, deadline_passed, confirmed_count, total,
  districts: [{district, confirmed, confirmed_by, confirmed_at, confirmed_births, current_births,
  changed_since_confirmation, overdue, history: [...]}]}`; province/superuser all 8, others their district.
- `POST /api/signoff/confirm` body `ConfirmIn{report_date, district?, checked_duplicates, verified_complete, true_reflection}`
- `POST /api/signoff/reopen` body `ReopenIn{district, report_date, reason}`

- [ ] Tests: confirm locks create/update/delete (423) incl. moving a record into the locked day; 409 on
  double confirm; 422 unless all three boxes ticked; district forced to own; province can't confirm,
  can reopen with reason (≥10) and then edits work; status counts, overdue after deadline,
  `changed_since_confirmation` when totals differ; facility user sees own district only.
- [ ] Implement; `pytest -q` → all pass. Commit.

### Task 3: Duplicate finder

**Files:** Create `backend/app/services/duplicates.py`; Modify `backend/app/routers/deliveries.py`; Test `backend/tests/test_duplicates.py`

**Produces:** `match_points(a: Delivery, b: Delivery) -> dict[str, bool]` (keys `name, surname, dob, babies, time`),
`find_duplicate_groups(deliveries) -> list[list[Delivery]]`,
`GET /api/deliveries/duplicates?report_date=` → `[{facility, district, report_date, records: [DeliveryOut + differs: list[str]]}]`
(must be declared before `/{delivery_id}`).

- [ ] Tests: the spec example (Thandi/Thandie, 3100/3150 g, 03:15/03:40) flags; different facility doesn't;
  3 of 5 doesn't; swapped day/month DOB counts; NIL ignored; missing fields don't crash; scope respected.
- [ ] Implement (edit distance ≤1 for names up to 4 letters, ≤2 longer; union-find grouping); tests pass. Commit.

### Task 4: Frontend

**Files:** Modify `frontend/src/lib/types.ts`, `frontend/src/app/app/deliveries/page.tsx`,
`frontend/src/app/app/reports/page.tsx`, `frontend/src/components/dashboard/dashboard-view.tsx`; Create
`frontend/src/components/signoff/duplicates-dialog.tsx`, `confirm-dialog.tsx`, `signoff-status.tsx`

- [ ] Deliveries page: "Check duplicates" (all signed-in), "Confirm data as complete" (admin, superuser),
  lock banner for the user's district, edit/delete hidden on rows of locked district-days.
- [ ] `SignoffStatus` card (counts, table, red overdue, "changed" flag, Reopen dialog for province/superuser)
  on a new Reports tab "District sign-off" and on the dashboard for province/superuser.
- [ ] `npx tsc --noEmit` and `npx eslint src` clean. Commit, push, deploy backend + frontend, verify live.
