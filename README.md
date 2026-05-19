# Payment Module — FastAPI + PostgreSQL

A production-quality backend payment module implementing a dummy payment gateway flow, built with **FastAPI** and **PostgreSQL**.

---

## Table of Contents
1. [Architecture Overview](#architecture-overview)
2. [Tech Stack](#tech-stack)
3. [Setup](#setup)
4. [Running the App](#running-the-app)
5. [Running Tests](#running-tests)
6. [API Reference](#api-reference)
7. [Sample cURL Requests](#sample-curl-requests)
8. [Design Decisions & Assumptions](#design-decisions--assumptions)

---

## Architecture Overview

```
payment_module/
├── app/
│   ├── api/v1/endpoints/   # FastAPI route handlers
│   ├── core/               # Config (pydantic-settings)
│   ├── db/                 # Async SQLAlchemy session
│   ├── models/             # SQLAlchemy ORM models
│   ├── schemas/            # Pydantic request/response schemas
│   ├── services/           # Business logic (PaymentService)
│   └── main.py             # App entry point
├── alembic/                # DB migrations
├── tests/                  # Pytest test suite
├── docker-compose.yml
├── Dockerfile
└── requirements.txt
```

---

## Tech Stack

| Layer       | Technology              |
|-------------|-------------------------|
| Language    | Python 3.12             |
| Framework   | FastAPI 0.111           |
| Database    | PostgreSQL 16           |
| ORM         | SQLAlchemy 2.0 (async)  |
| Migrations  | Alembic                 |
| Validation  | Pydantic v2             |
| Testing     | pytest + pytest-asyncio |

---

## Setup

### Prerequisites
- Python 3.12+
- PostgreSQL 16 (or Docker)

### Option A — Docker Compose (recommended)

```bash
git clone <your-repo-url>
cd payment_module
docker compose up --build
```

The API will be available at `http://localhost:8000`.  
Migrations run automatically on container start.

### Option B — Local Setup (Linux / Mac)

```bash
git clone <your-repo-url>
cd payment_module

python -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env            # then edit .env with your DB credentials

psql -U postgres -c "CREATE DATABASE payment_db;"
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### Option C — Local Setup (Windows PowerShell)

```powershell
git clone <your-repo-url>
cd payment_module

# One-time: allow running scripts
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser

python -m venv .venv
.venv\Scripts\Activate.ps1

pip install -r requirements.txt
copy .env.example .env          # then edit .env with your DB credentials

# Create the DB in psql or pgAdmin:  CREATE DATABASE payment_db;
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

---

## Running the App

| URL                        | Description            |
|----------------------------|------------------------|
| `http://localhost:8000`    | Root / health          |
| `http://localhost:8000/docs` | Swagger UI           |
| `http://localhost:8000/redoc` | ReDoc              |
| `http://localhost:8000/health` | Health check      |

---

## Running Tests

Tests use SQLite in-memory (no PostgreSQL required):

```bash
pip install aiosqlite
pytest -v --cov=app
```

---

## API Reference

### Base URL: `/api/v1`

---

### 1. Record a Payment
**`POST /api/v1/payments/`**

Creates a new payment in `PENDING` status.

| Behaviour | Detail |
|-----------|--------|
| **Idempotency** | Re-sending the same `idempotency_key` returns the existing payment (HTTP 200) without creating a duplicate |
| **Duplicate order guard** | Returns HTTP 409 if a `SUCCESS` payment already exists for `order_id` |

**Request body:**
```json
{
  "idempotency_key": "order-123-attempt-1",
  "order_id":        "ORD-2026-001",
  "customer_id":     "CUST-001",
  "amount":          1999.99,
  "currency":        "INR",
  "payment_method":  "UPI"
}
```

**Responses:**

| Status | Meaning |
|--------|---------|
| 201    | Payment created |
| 200    | Duplicate idempotency key – returning existing record |
| 409    | Order already has a successful payment |
| 422    | Validation error |

---

### 2. Update Payment Status
**`PATCH /api/v1/payments/{payment_id}/status`**

Transitions a payment's status. Only valid transitions are allowed:

```
PENDING ──► SUCCESS
PENDING ──► FAILED
SUCCESS ──► REFUNDED
FAILED  ──► (terminal)
REFUNDED──► (terminal)
```

**Request body:**
```json
{
  "status": "SUCCESS",
  "gateway_transaction_id": "GW-TXN-987654"
}
```

For FAILED status, `failure_reason` is **required**.

| Status | Meaning |
|--------|---------|
| 200    | Status updated |
| 404    | Payment not found |
| 409    | Invalid transition |

---

### 3. Fetch Payments for an Order
**`GET /api/v1/payments/order/{order_id}`**

Returns all payments for a given order (paginated).

**Query params:** `page` (default: 1), `page_size` (default: 20, max: 100)

**Response:**
```json
{
  "total": 2,
  "payments": [ ... ]
}
```

---

### 4. Fetch a Single Payment
**`GET /api/v1/payments/{payment_id}`**

---

### 5. (Bonus) Refund a Payment
**`POST /api/v1/payments/{payment_id}/refund`**

Marks a `SUCCESS` payment as `REFUNDED`. Only eligible if current status is `SUCCESS`.

**Request body:**
```json
{
  "refund_reason": "Customer requested cancellation"
}
```

| Status | Meaning |
|--------|---------|
| 200    | Refunded |
| 404    | Payment not found |
| 409    | Payment is not in SUCCESS state |

---

## Sample cURL Requests

### Create a Payment
```bash
curl -X POST http://localhost:8000/api/v1/payments/ \
  -H "Content-Type: application/json" \
  -d '{
    "idempotency_key": "order-ORD-001-attempt-1",
    "order_id": "ORD-001",
    "customer_id": "CUST-001",
    "amount": 1999.99,
    "currency": "INR",
    "payment_method": "UPI"
  }'
```

### Update Status to SUCCESS
```bash
curl -X PATCH http://localhost:8000/api/v1/payments/<payment_id>/status \
  -H "Content-Type: application/json" \
  -d '{
    "status": "SUCCESS",
    "gateway_transaction_id": "GW-TXN-ABC123"
  }'
```

### Update Status to FAILED
```bash
curl -X PATCH http://localhost:8000/api/v1/payments/<payment_id>/status \
  -H "Content-Type: application/json" \
  -d '{
    "status": "FAILED",
    "failure_reason": "Insufficient funds"
  }'
```

### Fetch Payments for an Order
```bash
curl http://localhost:8000/api/v1/payments/order/ORD-001?page=1&page_size=10
```

### Fetch Single Payment
```bash
curl http://localhost:8000/api/v1/payments/<payment_id>
```

### Refund a Payment
```bash
curl -X POST http://localhost:8000/api/v1/payments/<payment_id>/refund \
  -H "Content-Type: application/json" \
  -d '{"refund_reason": "Customer requested cancellation"}'
```

### Test Idempotency (replay same request)
```bash
# Run this twice – second call returns the same payment with HTTP 200
curl -X POST http://localhost:8000/api/v1/payments/ \
  -H "Content-Type: application/json" \
  -d '{
    "idempotency_key": "order-ORD-001-attempt-1",
    "order_id": "ORD-001",
    "customer_id": "CUST-001",
    "amount": 1999.99,
    "currency": "INR",
    "payment_method": "UPI"
  }'
```

---

## Design Decisions & Assumptions

### Idempotency
- The `idempotency_key` field is backed by a **database-level UNIQUE constraint** so duplicate detection is race-condition safe.
- On replay, the API returns HTTP **200** (not 201) with the original record, making it safe for client retries.

### Duplicate Order Guard
- A **partial unique index** (`WHERE status = 'SUCCESS'`) on `(order_id)` enforces at the DB level that only one successful payment can exist per order.
- The same constraint handles concurrent requests trying to mark two payments for the same order as SUCCESS simultaneously.

### Concurrency & Transactions
- All writes use `AsyncSession.flush()` before commit so DB-level violations (IntegrityError) are caught early inside the request, with proper rollback.
- The database partial index provides the final concurrency safety net beyond application-level checks.

### Status Transitions
- A strict allowlist (`VALID_TRANSITIONS`) prevents invalid jumps (e.g., `FAILED → SUCCESS`).
- `failure_reason` is **required** when transitioning to `FAILED`.

### Assumptions
1. No real payment gateway is integrated; `gateway_transaction_id` is set manually via the status update API.
2. Currency is stored as a 3-char ISO code; no FX conversion is performed.
3. Partial refunds are out of scope – a refund covers the full payment amount.
4. Authentication/Authorization middleware is out of scope for this assignment.
5. The `metadata` field accepts a plain string (can be a serialised JSON string) for flexibility.