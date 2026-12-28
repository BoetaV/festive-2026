# District sign-off, duplicate check and exception report

## Why

On 26 December 2026 at 12h00 districts declared their 25 December data and the province reported
196 births to Top Management. Afterwards a facility deleted a duplicate record, the total fell to
195, and nobody noticed until 27 December. The number given to Top Management must not change after
a district signs off, unless Province deliberately reopens it, with a name and reason on record.

## Goals

1. **Check duplicates** on the Deliveries page, so people find and delete duplicates before sign-off.
2. **Confirm data as complete**: a district declares a reporting day's data final through a short form.
3. **Lock**: a confirmed district-day can't be changed until Province reopens it with a reason.
4. **Exception report**: Province sees how many of the 8 districts have confirmed, and who is late
   after the deadline.

## Non-goals

- No email or SMS. "Province is informed" means an on-screen report (the app sends no mail today).
- No in-app "request to reopen" workflow. The district asks Province outside the app; Province
  types the district's reason when it reopens.
- No automatic merging or deleting of duplicates. People decide and delete themselves.

## Anti-goals

- A confirmed total changing silently. Any change after confirmation must be visible.

## Approaches considered

- **Per district-day confirmation record plus a server-side lock (chosen).** A `district_confirmations`
  row per district and reporting day; every create, edit and delete checks it on the server. It
  can't be bypassed from the browser and it is auditable.
- Reusing the season-wide `DATA_LOCK_AT` lock: too coarse, because it locks every district at once.
- A frontend-only lock (hide the buttons): rejected, because the API would still accept changes.

## Design (as approved)

### 1. Check duplicates (Deliveries page, all signed-in users)
- A **Check duplicates** button opens a list of groups of potential duplicates within the user's scope
  (facility, district or province) for an open reporting day (default: the current one).
- Two birth records are potential duplicates when they come from the **same facility on the same
  reporting day** and agree on **at least 4 of these 5 points** (case and extra spaces ignored):
  | Point | Counts as the same when |
  |---|---|
  | Mother's name | same or nearly the same (a typo or two, e.g. Thandi / Thandie) |
  | Mother's surname | same or nearly the same (e.g. Mokoena / Mokwena) |
  | Mother's date of birth | same date, or day and month swapped |
  | Babies | same number of babies; each baby's sex matches and weight is within 100 g |
  | Delivery time | within 60 minutes |
  NIL reports are never duplicates. (Agreed with the user on 28 December 2026.)
- Each group shows its records side by side (time slot, delivery time, mother, date of birth, babies,
  captured by, captured at) with the differing points highlighted, and links to open each record,
  where it can be deleted (unless the district-day is locked).

### 2. Confirm data as complete (Deliveries page, district users; superusers on behalf of a district)
- The button opens a form: reporting day, and three tick boxes:
  1. I have checked the data for duplicates.
  2. I have verified all records for completeness.
  3. I confirm that this is a true reflection of {District}'s data.
- Submit is enabled only when all three are ticked. Saving records who confirmed, when, and the
  district's birth, delivery and NIL counts at that moment. It is written to the audit log.

### 3. Lock and reopen
- While a district-day is confirmed, nobody (facility, district or superuser) can create, edit or
  delete records for that district and reporting day. The server refuses with a clear message, and
  the capture and edit screens say the day is confirmed and locked.
- **Reopen** (Province and superuser): pick district and day, type the district's reason (required,
  at least 10 characters). It is recorded on the confirmation and in the audit log. The district must
  then confirm again; earlier confirmations stay as history.

### 4. District sign-off status and exception report (Province and superuser)
- Shown on the Reports page and the signed-in dashboard: all 8 districts for the selected day, each
  Confirmed (by whom, when, total at confirmation) or Not confirmed, and a count such as "5 of 8
  confirmed".
- After the deadline, unconfirmed districts are shown in red as exceptions.
- **Changed since confirmation**: if a district's current birth total differs from the total it
  confirmed, it is flagged. This would have caught 196 becoming 195.
- District users see their own district's status on the Deliveries page.

## Constraints and decisions

- Deadline: **16h00 SAST on the day after each reporting day** (1 January 2027 → 16h00 on
  2 January 2027). Setting `CONFIRMATION_DEADLINES` can override it per day. Confirmation is allowed
  before and after the deadline; the deadline only drives the exception report.
- The season-wide lock of 10 January 2027 still applies on top. Confirming and reopening are refused
  once the season is locked.
- Only open reporting days are offered (25 December is hidden from 31 December).
- Backend: FastAPI + SQLAlchemy + Alembic migration for the new table. Frontend: Next.js pages
  already in the app (Deliveries, Reports, dashboard).

## Left to the builder

- Exact layout of the dialogs and tables, following the existing card and table styles.
- Wording of the lock messages.
