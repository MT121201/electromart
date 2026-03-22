# API Gateway Service

## Business Overview
This is the brain of ElectroMart — the single FastAPI application that handles all customer and admin requests. It serves the shop catalog, processes orders, routes AI agent conversations, and exposes the admin management portal.

**If this goes down:** Customers cannot browse, order, or chat with the AI. Admins cannot manage orders or inventory. The entire platform is unavailable.
**Users of this service:** Shop customers (via Next.js frontend), Admin staff (via admin portal), Background workers (via internal endpoints).

---

## Engineering Guide

### Architecture
Single FastAPI app with separate routers for each domain (`/shop`, `/orders`, `/agent`, `/admin`, `/code-service`, `/internal`). Middleware stack (outer→inner): ErrorHandler → CorrelationId → CORS. All heavy operations return `202 Accepted` and dispatch to Redis queue.

### Local Development
```bash
# From repo root
uvicorn services.api.app.main:app --reload --port 8000

# Or via Docker
docker compose -f infra/docker-compose.dev.yml up api
```

### Environment Variables
| Variable | Required | Description |
|---|---|---|
| `DATABASE_URL` | Yes | Async PostgreSQL URL (`postgresql+asyncpg://...`) |
| `DATABASE_URL_SYNC` | Yes | Sync URL for Alembic migrations |
| `REDIS_URL` | Yes | Redis connection (`redis://...`) |
| `ANTHROPIC_API_KEY` | Phase 3+ | Claude API key |
| `JWT_PRIVATE_KEY_PATH` | Phase 2+ | RS256 private key for JWT signing |
| `JWT_PUBLIC_KEY_PATH` | Phase 2+ | RS256 public key for JWT verification |

### External Dependencies
- PostgreSQL (all tables — see `shared/models/`)
- Redis (rate limiting, JWT revocation, ARQ job queue)
- Anthropic Claude API (agent service — Phase 3+)
- VietQR API (payment QR generation — Phase 1)
- MinIO (file storage — Phase 1+)

### Running Tests
```bash
# All tests
pytest services/api/tests/ -v --cov=services

# Single test file
pytest services/api/tests/unit/test_health.py -v

# Single test
pytest services/api/tests/unit/test_health.py::test_health_endpoint_returns_200 -v
```

### Known Gotchas
- DB sessions are dependency-injected — never create `AsyncSession` directly inside a function
- The `order_items` table snapshots price/name at order time — do not join back to `components` for historical prices
- Agent streaming uses SSE (`text/event-stream`) — Nginx must have `proxy_buffering off` for this route
- JWT uses RS256 (asymmetric) — public key can be shared; private key is mounted as a Docker secret, never in env vars
