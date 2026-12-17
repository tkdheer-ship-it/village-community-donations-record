# Nanhku Mandal Tola

Nanhku Mandal Tola is a bilingual community medical donation management system. Committee members register patients, record cash and simulated online donations, and track patient-wise distributions. Public visitors can view only active patient records with publication consent and successful donation history.

## Features and technology

- FastAPI REST API with public and authenticated committee routes.
- SQLAlchemy 2.x, PostgreSQL via psycopg, and Alembic schema migrations; SQLite is used for isolated tests.
- Bcrypt password hashes, short-lived JWT bearer tokens, and role-aware server dependencies.
- Patient consent and private committee notes with audit logging.
- Integer-paise donation/distribution accounting, cash confirmation, and an explicitly simulated online-payment flow.
- Responsive HTML/CSS/vanilla JavaScript frontend with English and Hindi JSON translations.
- Testing: pytest, FastAPI TestClient, and isolated in-memory SQLite.

## Project structure

```text
backend/          FastAPI app, database models, authentication, and migrations
backend/routers/  Public and committee API routes
backend/services/ Transactional patient operations and audit logging
backend/tests/    Isolated database, API, financial workflow, and security configuration tests
backend/migrations/ Alembic environment and schema revisions
web/           Responsive English/Hindi vanilla HTML/CSS/JavaScript frontend
alembic.ini    Alembic migration configuration
requirements.txt
.env.example
problem_statement.md
backend_plan.md
```

## Local setup

Requires Python 3.11+ and PostgreSQL 14+.

1. Create and activate a virtual environment:

   ```powershell
   py -3.11 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. Install dependencies and create local settings:

   ```powershell
   python -m pip install -r requirements.txt
   Copy-Item .env.example .env
   ```

3. Set a private `JWT_SECRET_KEY` of at least 32 characters in `.env`. `DATABASE_URL` is the FastAPI application's connection (it may use a transaction pooler); `DIRECT_URL` is reserved for Alembic migrations and must point to the direct database endpoint. Both PostgreSQL URLs use `postgresql+psycopg://`. Do not add `pgbouncer=true`; it is unsupported by psycopg. Create the `village_medical_help` database first. For isolated local development and tests, both values may use `sqlite:///./village_medical_help.db`.

4. Apply database migrations from the repository root:

   ```powershell
   alembic upgrade head
   ```

   Create a new migration after model changes with `alembic revision --autogenerate -m "describe change"`, inspect the generated file, then run `alembic upgrade head`. Roll back one migration with `alembic downgrade -1`. Production schema setup uses Alembic; the application does not call `create_all()`.

5. Provision the initial admin account locally (there is no public registration endpoint):

   ```powershell
   python -m backend.create_committee_user --username village-admin --role admin
   ```

   The command prompts for a password and stores only its bcrypt hash. Provision subsequent committee accounts using the same command with `--role committee`.

6. Start the API from the repository root:

   ```powershell
   uvicorn backend.main:app --reload
   ```

7. In a separate terminal, serve the frontend from the repository root:

   ```powershell
   python -m http.server 5500 --directory web
   ```

   Open `http://127.0.0.1:5500`. The API base URL is set in each page's `api-base-url` meta tag and defaults to `http://127.0.0.1:8000`. Keep the frontend origin in `FRONTEND_ORIGINS` in `.env` (the example already includes port 5500). For another API host, update that page meta tag; do not put secrets in frontend files.

   If a committee link shows `Cannot GET /dashboard.html`, the static server is serving the repository root or a different folder instead of `web/`. Stop that server with `Ctrl+C`, open PowerShell in the repository root, and start it with the `--directory web` option above. The dashboard file is `web/dashboard.html`; its `./js/` and `./css/` paths expect `web/` to be the site root.

The health endpoint is at `http://127.0.0.1:8000/health`; interactive API documentation is at `http://127.0.0.1:8000/docs`. Login is `POST /api/auth/login`; send its bearer token to `GET /api/auth/me`.

Run the isolated SQLite database and authentication tests with:

```powershell
python -m pytest -q
```

## Patient management API

The backend provides separate public and committee routes. Public listing includes only active patients whose display-name publication consent is confirmed; public schemas omit internal notes and committee metadata. Committee routes require an active user's bearer token and can view or update private notes and consent. Deactivation preserves patient and financial history. Registration, updates, consent changes, and actual status changes are audit logged.

| Method | Endpoint | Access |
| --- | --- | --- |
| GET | `/api/public/patients?limit=20&offset=0&search=Meera` | Public |
| GET | `/api/public/patients/{patient_id}` | Public |
| POST | `/api/committee/patients` | Committee |
| GET | `/api/committee/patients?limit=20&offset=0&search=Meera` | Committee |
| GET | `/api/committee/patients/{patient_id}` | Committee |
| PATCH | `/api/committee/patients/{patient_id}` | Committee |
| PATCH | `/api/committee/patients/{patient_id}/status` | Committee |

Register a patient with an explicit consent decision:

```json
{
  "display_name": "Meera Devi",
  "internal_notes": "Committee-only context",
  "publication_consent": true
}
```

The committee response contains notes and consent metadata. Public responses contain the patient ID, approved display name, registration time, successful donation total, and (on the detail endpoint) successful donation history. They never include notes, consent state, or committee IDs. See [backend_plan.md](C:/Users/ACER/Downloads/medical%20emergency%20help/backend_plan.md) for sample response bodies and endpoint details.

## Donation and payment APIs

All donation writes require a committee bearer token. Cash donations are initially pending; a separate confirmation request records the responsible committee member and timestamp. Online donations use a unique `DEMO-...` reference and a backend-generated success or failure result. The simulation never initiates a real payment, and pending or failed donations do not count toward public totals.

| Method | Endpoint | Access |
| --- | --- | --- |
| GET | `/api/public/donations?limit=20&offset=0` | Public |
| GET | `/api/public/patients/{patient_id}/donations?limit=50&offset=0` | Public |
| POST | `/api/committee/donations` | Committee cash entry |
| POST | `/api/committee/donations/{donation_id}/confirm-cash` | Committee cash confirmation |
| POST | `/api/committee/donations/online-demo` | Committee demo transaction |
| POST | `/api/committee/donations/online-demo/{donation_id}/complete` | Committee demo completion |
| GET | `/api/committee/donations?patient_id=12&payment_status=PENDING` | Committee filtered records |
| GET | `/api/committee/donations/{donation_id}` | Committee record detail |

Cash request bodies contain `patient_id`, `donor_name`, positive integer `amount_paise`, and `payment_method: "CASH"`. The online-demo request contains `patient_id`, `donor_name`, and positive integer `amount_paise`; its outcome is not accepted from the caller. Confirming or completing a donation more than once returns `409 Conflict`. Public donation responses omit transaction references and committee-only confirmation/completion fields.

## Fund distribution API

Available recorded balance is calculated on the backend:

```text
available_balance_paise = confirmed donation paise - recorded distribution paise
```

Only confirmed cash donations and successfully completed simulated online donations count. Pending and failed donations are excluded. A committee distribution is inserted only when the requested positive integer paise amount is within the current available balance. The patient row is locked with PostgreSQL `SELECT FOR UPDATE` while the balance is checked and the distribution plus audit record are committed in one transaction. Distributions cannot be edited or deleted through the API.

| Method | Endpoint | Access |
| --- | --- | --- |
| GET | `/api/public/patients/{patient_id}/fund-summary` | Public, consented active patients only |
| GET | `/api/committee/patients/{patient_id}/fund-summary` | Committee |
| POST | `/api/committee/distributions` | Committee |
| GET | `/api/committee/distributions?patient_id=12&from_date=2026-12-01&to_date=2026-12-31` | Committee, paginated and filterable |
| GET | `/api/committee/distributions/{distribution_id}` | Committee |

Example request:

```json
{
  "patient_id": 12,
  "amount_paise": 500000,
  "recipient": "Meera Devi",
  "note": "Medical assistance"
}
```

Summary responses provide `confirmed_donations_paise`, `recorded_distributions_paise`, and `available_balance_paise`. The response and UI must describe these as recorded community funds; they are not independently verified bank or cash holdings.

SQLite tests cover balance rules and endpoints, but SQLite ignores `SELECT FOR UPDATE`. They do not prove concurrent locking. Use PostgreSQL for production concurrency guarantees; the tests verify that the lock query compiles to PostgreSQL `FOR UPDATE`.

## Implementation roadmap

1. **Setup:** repository structure, settings, FastAPI entry point, PostgreSQL session foundation. (Started.)
2. **Database:** SQLAlchemy models, Alembic migrations, relationships, constraints, and transaction behavior. (Implemented.)
3. **Authentication:** controlled committee accounts, bcrypt password hashing, JWT bearer tokens, authorization. (Implemented.)
4. **Patients:** private committee endpoints and consent-aware public patient records. (Implemented.)
5. **Donations:** cash records, simulated online payment state machine, receipts, UTC timestamps, patient totals. (Implemented.)
6. **Distributions:** balance validation and safe concurrent recording. (Implemented.)
7. **Bilingual frontend:** public and committee pages, English/Hindi translations, responsive layouts. (Implemented.)
8. **Integration and verification:** API/UI integration and responsive review. (See known limits below.)
9. **Deployment preparation:** PostgreSQL and hosted-service configuration, followed by deployment when credentials and targets are available.

## Security and scope notes

- Do not put real secrets in source control. `.env` is ignored by Git.
- Public routes must return purpose-built schemas containing only approved fields.
- Online payment is a demonstration flow; it must never claim to move real money.
- Donation and distribution values will be stored as integer paise, with totals calculated on the backend.
- Login returns a short-lived bearer access token. The frontend stores it in `sessionStorage`, which is scoped to the browser tab and cleared when that session ends. JavaScript can still access it, so this carries XSS risk; use HTTPS in production. HttpOnly cookie authentication and a server-side logout/revocation endpoint are not implemented by the current backend. No public account registration is available.
- `GET /health` checks process responsiveness only; it does not assert database connectivity.

## Verification commands

Run backend and end-to-end financial workflow tests:

```powershell
python -m pytest -q
```

Check Python compilation, frontend module syntax, and migration head:

```powershell
python -m compileall -q backend
Get-ChildItem web\js\*.js | ForEach-Object { Get-Content -Raw $_.FullName | node --check --input-type=module }
alembic heads
```

The JavaScript command uses Node.js 22 or newer. Browser-based visual checks and production PostgreSQL connectivity require a reachable browser/database environment.

## Frontend pages

The `web/` folder contains the English/Hindi public pages (`index.html`, `patients.html`, `patient-details.html`, `donations.html`) and committee pages (`committee-login.html`, `dashboard.html`, `manage-patients.html`, `add-donation.html`, `distributions.html`). The language choice is kept in `localStorage`; it updates the current page without reloading. Committee bearer tokens are kept in `sessionStorage` and validated against `/api/auth/me` when a protected page opens.

Serve it locally with `python -m http.server 5500 --directory web` while the backend runs on port 8000. The interface calls the implemented `/api/public/*`, `/api/committee/*`, and `/api/auth/*` routes. Online payments are visibly labeled simulations.

There is no global financial totals endpoint. The frontend therefore shows backend-computed totals and balances for individual patients and API-provided record counts; it does not add monetary values in JavaScript. The home page cannot display authoritative village-wide donation, distribution, or available-balance totals until a server-side aggregate endpoint is added. The dashboard shows counts and per-patient summaries for the first six patients returned by the current API request.

No `frontend_plan.md` exists in this repository; the available planning document is `backend_plan.md` and has been preserved.

## Deployment preparation

### Render backend

Create a managed PostgreSQL database and a Python web service in Render from the repository root. Set the service build command to `pip install -r requirements.txt`. Set the pre-deploy command to `alembic upgrade head` when that feature is available; otherwise use a single-instance start command that applies migrations before starting the API:

```sh
alembic upgrade head && uvicorn backend.main:app --host 0.0.0.0 --port $PORT
```

Set these Render environment variables in the dashboard, without committing their values:

| Variable | Production value |
| --- | --- |
| `APP_ENV` | `production` |
| `DATABASE_URL` | FastAPI connection URL (`postgresql+psycopg://`); may use the transaction pooler without `pgbouncer=true` |
| `DIRECT_URL` | Direct PostgreSQL connection URL (`postgresql+psycopg://`) for Alembic migrations; do not use the transaction pooler |
| `JWT_SECRET_KEY` | At least 32 random bytes; generate with `python -c "import secrets; print(secrets.token_hex(32))"` |
| `JWT_ALGORITHM` | `HS256` |
| `ACCESS_TOKEN_MINUTES` | `30` or your chosen short lifetime |
| `FRONTEND_ORIGINS` | Exact Vercel origin, for example `https://nanhku-mandal-tola.vercel.app` |

Production startup rejects SQLite, placeholder JWT secrets, wildcard CORS, non-HTTPS frontend origins, and frontend origins containing paths. Configure Render's health check path as `/health`. Provision the first admin from an interactive Render shell after migrations using `python -m backend.create_committee_user --username village-admin --role admin`; the command prompts for the password and writes only its hash. Render supplies HTTPS for its public service; keep the API URL HTTPS.

### Vercel frontend

The root [vercel.json](<C:/Users/ACER/Downloads/medical emergency help/vercel.json>) publishes the static `web/` directory without a frontend build. Import the repository in Vercel, keep the project root at the repository root, and deploy with the Other framework preset. Before deployment, replace `http://127.0.0.1:8000` in the `api-base-url` meta tag on all nine `web/*.html` pages with the Render HTTPS service URL. Add the exact Vercel production origin to Render's `FRONTEND_ORIGINS`; keep preview origins out of production unless explicitly needed. The HTML pages and relative asset links provide direct page paths, so no SPA rewrite is required.

After setting the origin and API URL, verify `/`, `/patients.html`, `/patient-details.html`, `/donations.html`, and `/committee-login.html` load over HTTPS; test login and protected pages against the production API using non-sensitive test records. Deployment has not been run from this workspace.
