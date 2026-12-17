# Backend Plan – Nanhku Mandal Tola

This document records the implemented backend architecture and the patient-management contract. Database values and status are enforced by the API; the browser is not an authority for access control or public visibility.

## Architecture

- **Routers:** `backend/routers/` handles HTTP input, dependencies, status codes, and response schemas.
- **Services:** `backend/services/` handles patient writes and their audit records in the same database transaction.
- **Models:** `backend/models.py` defines SQLAlchemy 2.x relationships and constraints.
- **Schemas:** `backend/schemas.py` defines separate public and committee response projections and rejects extra request fields.
- **Authorization:** `get_current_user` verifies the bearer JWT and reloads an active committee member. Both `admin` and `committee` accounts may use committee patient routes.

## Phase 4: Patient management

`patients` stores the display name, publication consent, private internal notes, active state, UTC registration and update times, and creator/editor committee IDs. It does not collect donation targets, medical reports, phone numbers, or addresses. Financial records are never deleted when a patient is deactivated.

Registration requires a display name and an explicit boolean `publication_consent`. A name appears publicly only if consent is true and the patient is active. Committee responses include private notes and consent; public response schemas are purpose-built and omit committee IDs, internal notes, consent, and active status.

Important operations produce `audit_logs` rows for registration, updates, consent changes, and actual activation-state changes. Logs contain the actor, operation, patient entity ID, and backend-generated timestamp, but no note or token contents.

### Endpoints

All endpoints are mounted under `/api`.

| Method | Endpoint | Access | Purpose |
| --- | --- | --- | --- |
| GET | `/api/public/patients?limit=20&offset=0&search=` | Public | List active, consented patients and successful donation totals |
| GET | `/api/public/patients/{patient_id}` | Public | Public patient detail and successful donation history |
| POST | `/api/committee/patients` | Committee | Register a patient |
| GET | `/api/committee/patients?limit=20&offset=0&search=` | Committee | Search and paginate all patient records |
| GET | `/api/committee/patients/{patient_id}` | Committee | Read private committee fields |
| PATCH | `/api/committee/patients/{patient_id}` | Committee | Update display name, notes, or consent |
| PATCH | `/api/committee/patients/{patient_id}/status` | Committee | Activate or deactivate without deleting history |

Pagination accepts `limit` from 1 to 100 and a nonnegative `offset`. Search matches display names. Public filters always require both active status and consent. Public donation amounts and history include successful donations only; no donation write endpoints are part of this phase.

### Example registration

Request (include `Authorization: Bearer <access_token>`):

```json
{
  "display_name": "Meera Devi",
  "internal_notes": "Committee-only context",
  "publication_consent": true
}
```

Committee response:

```json
{
  "id": 12,
  "display_name": "Meera Devi",
  "is_active": true,
  "publication_consent": true,
  "internal_notes": "Committee-only context",
  "created_at": "2026-12-17T10:00:00Z",
  "updated_at": "2026-12-17T10:00:00Z",
  "created_by": 1,
  "updated_by": null
}
```

Public list item:

```json
{
  "id": 12,
  "display_name": "Meera Devi",
  "registered_at": "2026-12-17T10:00:00Z",
  "total_donations_paise": 0
}
```

## Migrations and tests

`alembic upgrade head` applies schema changes. Current migrations create the initial schema, committee roles, and patient consent/private-note/update fields. Use `pytest -q` for the isolated SQLite database, authentication, and patient API tests.

## Phase 5: Donations and payment simulation

Donation amounts are strictly validated integer paise, with positive values and a signed 64-bit maximum. Every write is committee-authenticated, patient-linked, timestamped by the backend in UTC, assigned a unique receipt code, and audit logged. Inactive or missing patients cannot receive new donations.

Cash records begin `PENDING`. An authenticated committee member confirms cash through a separate endpoint; the system records `confirmed_by` and `confirmed_at`. Confirmation is single-use. Online demo records begin `PENDING`, receive a unique `DEMO-...` transaction reference, and complete only through a server-generated success/failure simulation. The completion endpoint accepts no client-supplied outcome. Both completion flows lock the donation row on databases that support `SELECT FOR UPDATE`, then update the state and audit record in one transaction. The online flow is a demonstration and does not move real money.

`Donation.counts_toward_total` is the shared rule for public totals and history: status must be successful, cash must have a confirmation timestamp, and online entries must have a completion timestamp. Public schemas omit transaction references and committee confirmation/completion metadata, and records appear only for active patients whose publication consent is true.

### Donation endpoints

| Method | Endpoint | Access | Purpose |
| --- | --- | --- | --- |
| GET | `/api/public/donations?limit=20&offset=0` | Public | List confirmed donations for publicly visible patients |
| GET | `/api/public/patients/{patient_id}/donations?limit=50&offset=0` | Public | Patient donation history and full successful total |
| POST | `/api/committee/donations` | Committee | Record cash as pending confirmation |
| POST | `/api/committee/donations/{donation_id}/confirm-cash` | Committee | Confirm received cash once |
| POST | `/api/committee/donations/online-demo` | Committee | Start a pending dummy online payment |
| POST | `/api/committee/donations/online-demo/{donation_id}/complete` | Committee | Generate a server-side simulated outcome once |
| GET | `/api/committee/donations?patient_id=&payment_method=&payment_status=` | Committee | Filter and paginate all payment states |
| GET | `/api/committee/donations/{donation_id}` | Committee | Read one donation including internal transaction fields |

Cash request example:

```json
{
  "patient_id": 12,
  "donor_name": "Amit Kumar",
  "amount_paise": 100000,
  "payment_method": "CASH"
}
```

The cash response starts with `payment_status: "PENDING"`. After confirmation, the committee response includes `confirmed_by`, `confirmed_at`, and `payment_status: "SUCCESS"`. An online demo response includes a `DEMO-...` transaction reference and the notice “Demonstration only. No real money was transferred.”

## Phase 6: Fund distribution management

Distribution amounts are positive integer paise. A committee member can record a distribution for an existing active patient with a recipient and optional note. The API generates the ID and UTC timestamp and stores the recording member. Each distribution and its `distribution.recorded` audit log commit together. No distribution update/delete routes exist, so the financial history remains intact.

The server calculates balances using the shared `Donation.counts_toward_total` rule:

```text
available_balance_paise = sum(confirmed donations) - sum(recorded distributions)
```

That includes cash only after a stored cash confirmation and simulated online donations only after successful completion. Pending and failed payments are excluded. The API calculates the balance itself and rejects an over-distribution with `409 Conflict` and the current recorded balance.

### Distribution endpoints

| Method | Endpoint | Access | Purpose |
| --- | --- | --- | --- |
| GET | `/api/public/patients/{patient_id}/fund-summary` | Public | Summary for active, consented patient |
| GET | `/api/committee/patients/{patient_id}/fund-summary` | Committee | Committee balance summary |
| POST | `/api/committee/distributions` | Committee | Record a distribution |
| GET | `/api/committee/distributions?limit=20&offset=0&patient_id=12&from_date=2026-12-01&to_date=2026-12-31` | Committee | Filter and paginate records |
| GET | `/api/committee/distributions/{distribution_id}` | Committee | Read a distribution |

Example request:

```json
{
  "patient_id": 12,
  "amount_paise": 500000,
  "recipient": "Meera Devi",
  "note": "Medical assistance"
}
```

Example summary response:

```json
{
  "patient_id": 12,
  "patient_display_name": "Meera Devi",
  "confirmed_donations_paise": 750000,
  "recorded_distributions_paise": 500000,
  "available_balance_paise": 250000,
  "balance_notice": "Recorded community donations and distributions only; this is not an independently verified bank or cash balance."
}
```

### Transaction safety and SQLite limits

PostgreSQL distribution recording locks the patient row with `SELECT FOR UPDATE` before calculating and checking the balance. Concurrent distribution requests for one patient therefore serialize around the balance check; the distribution and audit event are committed in the same transaction. SQLite ignores row-level `FOR UPDATE`; isolated SQLite tests cover sequential calculations and verify PostgreSQL lock SQL compilation, but do not claim to prove concurrent exclusion. The application does not expose financial edits or deletes; corrections would need a separately audited adjustment record in a later change.

Public summary routes require both active patient status and publication consent. Both public and committee summary responses clearly identify balances as recorded values, not independently verified bank or cash balances.

Use `pytest -q` to run all prior-phase and Phase 6 tests. Distribution management does not add frontend pages or a real payment integration.

## Phase 7: Bilingual frontend

The `web/` folder contains nine responsive HTML pages built with vanilla JavaScript and CSS. Public pages use only public patient, donation, and fund-summary routes; committee pages validate bearer sessions and use the existing committee APIs. English/Hindi JSON translations are loaded without page reload and the selected language persists in local storage. The access token is held in tab-scoped `sessionStorage`; JavaScript access means XSS can expose it. HttpOnly cookie authentication and server-side token revocation are not provided by the current backend.

Serve the pages with `python -m http.server 5500 --directory web` from the repository root while running `uvicorn backend.main:app --reload`. The frontend's API base defaults to `http://127.0.0.1:8000` through the `api-base-url` meta tag. Add the serving origin to `FRONTEND_ORIGINS` if it differs from the `.env.example` origins.

The backend has no village-wide aggregate endpoint. The UI does not calculate financial totals in JavaScript; it displays backend-calculated balances per patient and record counts. The public home shows a limited set of per-patient balances, and the committee dashboard shows the first six returned patient summaries. A future server-side aggregation API would be needed for global total donation, distribution, and available balance figures.
