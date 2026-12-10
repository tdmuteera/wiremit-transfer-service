# Wiremit Transfer Service

First version of Wiremit's USD transfers API: customers send money to saved recipients with a 3% fee (USD 2.00 minimum).

![CI](https://github.com/tdmuteera/wiremit-transfer-service/actions/workflows/ci.yml/badge.svg)

## What it does

Customers send USD to recipients they have already saved. Wiremit charges **3% of the amount**, with a **minimum fee of USD 2.00**. The customer pays amount plus fee. Amounts must be between **USD 10 and USD 1,000** inclusive. Transfers start as `PENDING` and can be cancelled while still pending. The database also enforces ownership, money ranges and allowed statuses.

## Where I focused and why

I focused on **backend** first: a clean layered FastAPI service with strict validation, a consistent error body, race-safe cancel and idempotency, and automated tests with a 90% coverage gate. **Data** came second: a PostgreSQL schema that refuses impossible rows (composite foreign key, CHECKs, `NUMERIC` money) and three analytical queries verified against relative seed data. I kept the surface small so every line stays explainable on a live call.

## Quick start

**Prerequisites:** Docker Desktop with Compose v2. Python 3.12 is only needed if you run tests on the host.

```bash
git clone https://github.com/tdmuteera/wiremit-transfer-service.git
cd wiremit-transfer-service
```

Optional env file (Compose already has local defaults):

```bash
cp .env.example .env          # bash / macOS / Linux
Copy-Item .env.example .env   # PowerShell
```

Start API + database (waits until both are healthy):

```bash
docker compose up -d --build --wait
```

Open interactive docs at [http://localhost:8000/docs](http://localhost:8000/docs) and check health:

```bash
curl http://localhost:8000/health
# {"status":"ok"}
```

PowerShell:

```powershell
Invoke-RestMethod http://localhost:8000/health
```

Reset sample data (init scripts run only on an empty volume):

```bash
docker compose down -v
docker compose up -d --build --wait
```

**Windows note:** some hosts reserve ports in the 8000 range (Hyper-V excluded port ranges). If the API fails to bind on 8000, start with a free port, for example:

```powershell
$env:API_PORT='18080'; docker compose up -d --build --wait
Invoke-RestMethod http://localhost:18080/health
```

Then use that port in the examples below instead of 8000.

## Running the tests

**In Docker** (starts a one-shot test container against the Compose database):

```bash
docker compose --profile test run --rm tests
```

**On the host** (needs a reachable Postgres; defaults match `.env.example`):

```bash
python -m venv .venv
# bash:
source .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest --cov --cov-report=term-missing

# PowerShell:
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest --cov --cov-report=term-missing
```

Lint and types:

```bash
ruff check .
ruff format --check .
mypy
```

**CI** (GitHub Actions on every push/PR) runs three jobs: `quality` (ruff + mypy), `test` (pytest with coverage ≥ 90% against Postgres), and `docker` (build the image, bring the stack up, hit `/health`).

## Command cheat sheet

| Task | make | Plain command (works in PowerShell) |
|---|---|---|
| Start stack | `make up` | `docker compose up -d --build --wait` |
| Stop stack | `make down` | `docker compose down` |
| Reset DB + stack | `make reset` | `docker compose down -v`; then up again |
| API logs | `make logs` | `docker compose logs -f api` |
| Tests in Docker | `make test` | `docker compose --profile test run --rm tests` |
| Tests on host | `make test-local` | `python -m pytest --cov --cov-report=term-missing` |
| Lint | `make lint` | `ruff check .`; `ruff format --check .` |
| Format | `make format` | `ruff format .` |
| Types | `make typecheck` | `mypy` |
| Run SQL queries | `make queries` | `docker compose exec db psql -U wiremit -d wiremit -f /sql/queries.sql` |

## API

| Method | Path | Success | Common errors |
|---|---|---|---|
| `GET` | `/health` | 200 `{"status":"ok"}` | 503 database down |
| `POST` | `/transfers` | 201 transfer | 400 validation / missing customer or recipient |
| `GET` | `/transfers/{id}` | 200 transfer | 404 missing |
| `PATCH` | `/transfers/{id}/cancel` | 200 cancelled | 404 missing; 409 not `PENDING` |
| `GET` | `/customers/{id}/transfers` | 200 `{items,count}` | 404 missing customer; 400 bad `?status=` |

Every error uses one shape:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "amount: Value error, amount must be between 10.00 and 1000.00 USD",
    "details": [{"field": "amount", "issue": "Value error, amount must be between 10.00 and 1000.00 USD"}]
  },
  "requestId": "34e1c3e6b9884fcd8e706086985d0d33"
}
```

Responses also include an `X-Request-ID` header. Money fields are strings with two decimals. Timestamps are UTC with a trailing `Z`.

### Create transfer (201)

bash:

```bash
curl -s -X POST http://localhost:8000/transfers \
  -H 'Content-Type: application/json' \
  -d '{"customerId":1,"recipientId":1,"amount":"100.00"}'
```

PowerShell:

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8000/transfers `
  -ContentType 'application/json' `
  -Body '{"customerId":1,"recipientId":1,"amount":"100.00"}'
```

Sample response:

```json
{
  "id": 13,
  "customerId": 1,
  "recipientId": 1,
  "amount": "100.00",
  "fee": "3.00",
  "total": "103.00",
  "currency": "USD",
  "status": "PENDING",
  "createdAt": "2026-12-10T06:47:07.438639Z",
  "updatedAt": "2026-12-10T06:47:07.438639Z"
}
```

### Invalid amount (400)

```bash
curl -s -X POST http://localhost:8000/transfers \
  -H 'Content-Type: application/json' \
  -d '{"customerId":1,"recipientId":1,"amount":"5.00"}'
```

```powershell
curl.exe -s -X POST http://localhost:8000/transfers `
  -H "Content-Type: application/json" `
  -d "{\"customerId\":1,\"recipientId\":1,\"amount\":\"5.00\"}"
```

Sample response:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "amount: Value error, amount must be between 10.00 and 1000.00 USD",
    "details": [{"field": "amount", "issue": "Value error, amount must be between 10.00 and 1000.00 USD"}]
  },
  "requestId": "34e1c3e6b9884fcd8e706086985d0d33"
}
```

### Get transfer (200)

```bash
curl -s http://localhost:8000/transfers/14
```

```powershell
Invoke-RestMethod http://localhost:8000/transfers/14
```

```json
{
  "id": 14,
  "customerId": 1,
  "recipientId": 1,
  "amount": "100.00",
  "fee": "3.00",
  "total": "103.00",
  "currency": "USD",
  "status": "PENDING",
  "createdAt": "2026-12-10T06:47:07.849582Z",
  "updatedAt": "2026-12-10T06:47:07.849582Z"
}
```

### Cancel (200) then cancel again (409)

```bash
curl -s -X PATCH http://localhost:8000/transfers/14/cancel
curl -s -X PATCH http://localhost:8000/transfers/14/cancel
```

```powershell
Invoke-RestMethod -Method Patch -Uri http://localhost:8000/transfers/14/cancel
curl.exe -s -X PATCH http://localhost:8000/transfers/14/cancel
```

First response:

```json
{
  "id": 14,
  "customerId": 1,
  "recipientId": 1,
  "amount": "100.00",
  "fee": "3.00",
  "total": "103.00",
  "currency": "USD",
  "status": "CANCELLED",
  "createdAt": "2026-12-10T06:47:07.849582Z",
  "updatedAt": "2026-12-10T06:47:08.442791Z"
}
```

Second response:

```json
{
  "error": {
    "code": "TRANSFER_NOT_CANCELLABLE",
    "message": "transfer 14 cannot be cancelled because it is CANCELLED",
    "details": []
  },
  "requestId": "14513f608fe54100a8645be4594037a1"
}
```

### List with status filter (200)

```bash
curl -s 'http://localhost:8000/customers/1/transfers?status=PENDING'
```

```powershell
Invoke-RestMethod 'http://localhost:8000/customers/1/transfers?status=PENDING'
```

```json
{
  "items": [
    {
      "id": 13,
      "customerId": 1,
      "recipientId": 1,
      "amount": "100.00",
      "fee": "3.00",
      "total": "103.00",
      "currency": "USD",
      "status": "PENDING",
      "createdAt": "2026-12-10T06:47:07.438639Z",
      "updatedAt": "2026-12-10T06:47:07.438639Z"
    }
  ],
  "count": 3
}
```

(`count` includes every matching row; the snippet above shows one item for brevity. Seed data plus demos may return more.)

### Idempotent create

```bash
curl -s -D - -X POST http://localhost:8000/transfers \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: demo-key-readme' \
  -d '{"customerId":1,"recipientId":1,"amount":"50.00"}'
```

First call: **201**, `Location: /transfers/15`. Replay with the same key and body: **201**, same body, plus header `Idempotent-Replayed: true`.

```json
{
  "id": 15,
  "customerId": 1,
  "recipientId": 1,
  "amount": "50.00",
  "fee": "2.00",
  "total": "52.00",
  "currency": "USD",
  "status": "PENDING",
  "createdAt": "2026-12-10T06:47:08.810916Z",
  "updatedAt": "2026-12-10T06:47:08.810916Z"
}
```

PowerShell tip: for error bodies with status ≥ 400, prefer `curl.exe` or PowerShell 7 `Invoke-RestMethod -SkipHttpErrorCheck`.

## The three queries

```bash
docker compose exec db psql -U wiremit -d wiremit -f /sql/queries.sql
```

**(a) PENDING transfers older than 1 hour**, with customer and recipient names. Sample (ages move with time):

```
 id | customer_name |  recipient_name  | amount | fee  | total
----+---------------+------------------+--------+------+--------
  4 | Tafadzwa Moyo | Chiedza Mpofu    |  50.00 | 2.00 |  52.00
  2 | Tafadzwa Moyo | Blessing Sibanda | 100.00 | 3.00 | 103.00
  9 | Farai Dube    | Tatenda Ndlovu   |  80.00 | 2.40 |  82.40
```

**(b) This month's totals per customer** (Africa/Harare calendar month; only `PENDING` and `PAID`), highest first:

```
 customer_id |  customer_name  | transfer_count | total_amount | total_fees
-------------+-----------------+----------------+--------------+------------
           2 | Rumbidzai Ncube |              3 |      1566.67 |      47.00
           1 | Tafadzwa Moyo   |              5 |       550.00 |      17.50
           3 | Farai Dube      |              2 |       181.50 |       5.45
```

**(c) Customers who have never sent a transfer:**

```
 id |   full_name    |           email
----+----------------+----------------------------
  4 | Nyasha Chikore | nyasha.chikore@example.com
```

## Fee calculation fix

Original (buggy) function from the brief:

```python
def calculate_fee(amount):
    fee = amount * 0.3
    if fee < 2:
        fee == 2
    return round(fee)
```

| Bug | Effect | Fix |
|---|---|---|
| Rate `0.3` | Charges 30% instead of 3% | `Decimal("0.03")` |
| `fee == 2` | Comparison never assigns the minimum | `max(fee, MINIMUM_FEE)` |
| `round(fee)` | Drops cents to whole dollars | Quantise to 2 decimal places |
| Binary `float` | Silent cent errors | `decimal.Decimal` / `NUMERIC(12,2)` |
| Banker's rounding | `101.50` → `3.04` instead of `3.05` | `ROUND_HALF_UP` then minimum |
| No validation | Bad inputs behave unpredictably | Type and finiteness checks |
| No contract | Unclear return type | Typed `Decimal` in / `Decimal` out |

**Rounding policy:** compute 3% with `Decimal`, round half up to cents, then apply the USD 2.00 floor. Brief examples: 10→2.00, 50→2.00, 66.67→2.00, 100→3.00, 1000→30.00.

## Architecture

```mermaid
flowchart LR
  Client --> FastAPI
  subgraph FastAPI
    MW[Middleware: request ID and access log]
    R[Routers]
    S[Services]
    Repo[Repositories]
    MW --> R --> S --> Repo
    Fees[domain/fees.py]
    S --> Fees
  end
  Repo --> PostgreSQL[(PostgreSQL)]
```

```mermaid
stateDiagram-v2
  [*] --> PENDING
  PENDING --> PAID: payment processor (not in this API)
  PENDING --> FAILED: payment processor (not in this API)
  PENDING --> CANCELLED: PATCH /transfers/{id}/cancel
```

Only `CANCELLED` is reachable through this service. `PAID` / `FAILED` would come from a future payment flow.

**Layout:**

| Path | Role |
|---|---|
| `app/` | FastAPI app: config, pool, errors, middleware, routers, services, repositories, domain |
| `db/` | `schema.sql`, `seed.sql`, `queries.sql` |
| `tests/` | Unit, API and SQL tests |
| `docs/adr/` | Architecture Decision Records |
| `Dockerfile` / `docker-compose.yml` | Multi-stage image and one-command stack |
| `.github/workflows/ci.yml` | Quality, test and Docker smoke jobs |

## Design decisions

- **Python 3.12 + FastAPI + plain psycopg 3** (no ORM): `schema.sql` stays the source of truth. See [ADR 0001](docs/adr/0001-python-fastapi-and-plain-psycopg.md).
- **Money as `Decimal` / `NUMERIC` with half-up rounding:** avoids float and banker's rounding surprises. See [ADR 0002](docs/adr/0002-money-as-decimal-with-half-up-rounding.md).
- **Invariants in the database:** CHECKs, composite FK and indexes so bad rows cannot land even if the API is wrong. See [ADR 0003](docs/adr/0003-database-enforced-invariants.md).
- **One error body; invalid input is 400** (FastAPI's 422 remapped). See [ADR 0004](docs/adr/0004-error-model-and-400-mapping.md).
- **Optional `Idempotency-Key` on create**, race-safe with `ON CONFLICT`. See [ADR 0005](docs/adr/0005-idempotency-keys-for-create-transfer.md).

## Assumptions

- Money in JSON responses is a string with exactly two decimals; requests accept a number or a numeric string.
- Fees use `ROUND_HALF_UP` to cents, then the USD 2.00 minimum.
- Amount edges 10.00 and 1000.00 are inclusive; at most two decimal places.
- Missing customer on **create** is **400** (invalid input); missing customer on **list** is **404** (path resource).
- Missing and foreign recipients both return **400** `RECIPIENT_NOT_FOUND` with the same message (no recipient probing).
- "This month" means the current calendar month in **Africa/Harare**.
- Monthly totals count **PENDING + PAID** only (`FAILED` / `CANCELLED` excluded).
- Currency is fixed to **USD**.
- Cancel is allowed only from **PENDING**.
- Idempotency keys are scoped per customer and do not expire in this practical.
- Timestamps are stored and returned in UTC; primary keys are integers.

## Trade-offs

- No ORM: explicit SQL and manual row mapping, easier to explain against `schema.sql`.
- Sync FastAPI endpoints plus a connection pool: simple enough for this scale.
- Fee rule is duplicated in seed SQL for sample rows only; a test checks it matches `calculate_fee`.
- No authentication: the brief does not require it for this first version.

## What I didn't finish / what I would do next

- Authentication and per-customer authorisation
- Pagination on the customer transfer list
- Schema migrations (Alembic or dbmate) instead of Compose init scripts
- Idempotency key expiry / cleanup
- Payment-provider status transitions (webhooks + outbox) for `PAID` / `FAILED`
- Rate limiting, metrics and tracing (OpenTelemetry)
- Case-insensitive email uniqueness
- Multi-currency and exchange rates
- Optional small web UI at `/ui` to create and list transfers

## How this was built

Built in phases with an AI coding assistant (allowed by the brief). Every application line is commented in plain English and was reviewed so I can explain it on the presentation call. The git history shows the order of work from schema through fees, API, tests, Docker and docs.
