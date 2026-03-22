# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

---

## Project Overview

**ElectroMart** is an AI-native electronics retail platform for makers, engineers, and hobbyists in Vietnam. It sells physical components (MCU boards, sensors, modules), provides AI-assisted project planning, and delivers custom embedded firmware as a managed service — all without requiring customer accounts. Payment is via Vietnamese bank transfer + VietQR QR codes.

**Stack:** Python 3.12+ (FastAPI backend), TypeScript 5+ (Next.js 14 frontend), PostgreSQL 16 + pgvector, Redis, MinIO. LLM: Anthropic Claude API only.

---

## Development Commands

### Local Stack
```bash
# Start all services locally
docker compose -f docker-compose.dev.yml up

# Run database migrations
alembic upgrade head

# Create a new migration
alembic revision --autogenerate -m "description"

# Rollback one migration
alembic downgrade -1

# Seed the database
python scripts/seed_categories.py
python scripts/seed_sample_components.py
```

### Backend (Python)
```bash
# Install dependencies (pinned)
pip install -r requirements.txt
pip install -r requirements.dev.txt

# Run the API server with hot reload
uvicorn app.main:app --reload --port 8000

# Run all tests
pytest services/ -v --cov=services

# Run a single test file
pytest tests/unit/test_orders.py -v

# Run a single test
pytest tests/unit/test_orders.py::test_payment_code_uniqueness -v

# Run integration tests only
pytest tests/integration/ -v

# Security scan
bandit -r services/ -ll

# Dependency vulnerability check
pip-audit -r requirements.txt
```

### Frontend (TypeScript/Next.js)
```bash
# Install dependencies
npm install

# Run shop frontend (dev)
cd frontend/apps/shop && npm run dev       # http://localhost:3000

# Run admin frontend (dev)
cd frontend/apps/admin && npm run dev      # http://localhost:3001

# Type check
npm run type-check

# Lint
npm run lint

# Security audit
npm audit --audit-level=high

# Build for production
npm run build
```

### Workers
```bash
# Email worker
arq app.workers.email_worker.WorkerSettings

# Agent worker (heavy jobs: PDF ingestion, code gen)
arq app.workers.agent_worker.WorkerSettings

# Daily report cron
python -m app.workers.report_cron
```

### Production Deploy
```bash
# On push to main, GitHub Actions runs:
# 1. pytest + bandit + pip-audit + npm audit
# 2. Docker image build + push to Hetzner registry
# 3. SSH deploy: docker compose pull && up -d && alembic upgrade head
IMAGE_TAG=<sha> docker compose -f docker-compose.prod.yml up -d
```

---

## Architecture

### Modular Monolith
All Python services share one FastAPI app with separate routers. Services have clean internal boundaries — no cross-module imports except via interfaces. Everything is containerised (Docker Compose); the Compose file is the deployment spec.

```
electromart/
├── services/
│   ├── api-gateway/       # FastAPI entry point, routing, middleware
│   ├── shop/              # Catalog, inventory
│   ├── agents/            # All 6 agents + orchestrator
│   ├── orders/            # Order lifecycle
│   └── admin/             # Manager portal backend
├── frontend/
│   ├── apps/shop/         # Next.js public site (SSG/ISR)
│   └── apps/admin/        # Next.js admin portal (SSR, IP-restricted)
├── workers/
│   ├── email_worker/      # Async email via ARQ/Redis queue
│   ├── report_worker/     # Daily cron (00:01 ICT)
│   └── ingestion_worker/  # PDF → KB pipeline
├── shared/
│   ├── models/            # SQLAlchemy models
│   ├── schemas/           # Pydantic schemas
│   └── utils/
├── infra/
│   ├── docker-compose.yml / docker-compose.prod.yml
│   └── nginx/
└── scripts/               # Migrations, seed data
```

### Async Pattern (Critical)
Heavy operations never block HTTP. Order placement returns `202 Accepted` in < 300ms; email, QR generation, and inventory updates happen asynchronously via Redis queue (ARQ).

```
POST /orders → 202 + order_id
                 └→ Redis queue → email_worker, qr_worker, inventory_worker
```

All agent tasks (PDF ingestion, code generation, issue fixing) go through the same queue.

### Data Layer
Single PostgreSQL 16 instance with the pgvector extension. Three logical domains share the same instance:
- **Component DB** — catalog (`components`, `component_specs`, `categories`, `component_images`)
- **Knowledge Base** — manuals, extracted chunks, projects (`manuals`, `kb_chunks`, `projects`, `project_components`)
- **Vector DB** — `vector_embeddings` table with `embedding vector(1536)`, IVFFlat index for ANN search
- **Order domain** — `orders`, `order_items`, `payment_records`, `code_service_requests`
- **Admin/Ops** — `admin_users`, `inventory_events`, `agent_logs`, `daily_reports`

`components.id` links to `kb_chunks.component_id` — a component can have many KB chunks (manual pages, wiring guides, code examples).

### Agent Orchestrator
The only service that calls the Claude API. Routes user intent to six specialist agents:

| Agent | Model | Trigger |
|---|---|---|
| **Q&A** | Sonnet | "How do I connect this sensor?" |
| **Project Planner** | Sonnet (Opus for complex) | "I want to build X" |
| **Manual Ingestion** | Sonnet | Admin uploads PDF |
| **Code Generation** | Opus | Customer orders code service |
| **Issue Fixer** | Sonnet | Customer reports deployment error |
| **Report** | Haiku | Daily cron / admin request |

Orchestrator uses Haiku for intent classification (cheap, fast). All agent calls are logged to `agent_logs` with token counts.

### Payment Flow
Vietnam bank transfer via VietQR (national QR standard). Payment code format: `PAY-{4 chars}` using unambiguous alphabet `ACDEFGHJKLMNPQRTUVWXY3478`. Admin manually confirms payment in the portal; automated confirmation is planned for v1.5.

### Frontend Rendering Strategy
- `/shop`, `/shop/[sku]`, `/projects` → ISR (revalidate 60–3600s)
- `/track/[id]`, `/order` → CSR (no cache)
- `/admin/*` → SSR + JWT-protected (never cached)
- Admin portal IP-restricted at Nginx level

---

## Mandatory Rules (from `11_CLAUDE_CODE_RULES.md`)

### Files to Maintain
- **`README.md`** in every `services/`, `workers/`, `frontend/apps/`, `packages/` directory — two sections: Business Stakeholder View and Engineer View.
- **`DEVNOTE.md`** in every service/package directory — living map of all files, their purposes, and key functions. Update on every file create/modify/delete.
- **`KNOWLEDGE_GRAPH.json`** in repo root — directed graph of API endpoints, agent states, DB tables, worker functions, and their relationships. Update when adding/removing endpoints, agents, or workers. Also maintain `KNOWLEDGE_GRAPH.html` as a visual rendering.

### Code Standards
- Every Python file starts with a module docstring: `Module:`, `Purpose:`, `Part of:`
- All Python functions have full type annotations and docstrings
- No magic numbers — use named constants
- Errors: always explicit, never silent `except: pass`
- Logging: always structured (`structlog`), never `print()`. Never log secrets or full customer PII (truncate email/phone)
- TypeScript: strict mode, explicit return types, no `any`

### Database
- DB sessions always from dependency injection (`Depends(get_db)`), never instantiated ad-hoc
- Never raw string SQL interpolation — use SQLAlchemy ORM or `text()` with named parameters
- Schema changes only via Alembic migrations; never manual `ALTER TABLE` in production; every migration must have a working `downgrade()`

### Agents
- System prompts are version-controlled and tested with adversarial inputs
- Every agent loop has `max_iterations = 10`
- Every `claude.*` call has explicit `max_tokens`
- Tool results validated before passing to DB or external APIs
- User input sanitized before inclusion in any prompt (`sanitize_agent_input()` in `08_SECURITY.md §3`)

### Commit Format
```
{type}({scope}): {short description}

{why, not what}
```
Types: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `security`

### v1 Scope Guard
Do not implement without explicit instruction: customer accounts/login, online payment gateways (VNPAY/MoMo/Stripe), mobile apps, multi-vendor, real-time bank webhooks, multi-currency, product reviews.

---

## Security Notes
- All secrets via environment variables loaded through `app/config.py` (pydantic-settings). Never hardcoded.
- Admin endpoints IP-restricted at Nginx level (separate from JWT auth)
- JWT uses RS256; JTI stored in Redis for revocation on logout
- Rate limiting via Redis: 5 req/min for order creation, 20 req/min for agent chat per session
- GitHub private key loaded from file at startup, not env var string

---

## Environment Variables
See `.env.example` in repo root for the full list. Key variables:
`DATABASE_URL`, `REDIS_URL`, `ANTHROPIC_API_KEY`, `GITHUB_APP_ID`, `GITHUB_PRIVATE_KEY_PATH`, `GITHUB_INSTALLATION_ID`, `WOKWI_API_KEY`, `VIETQR_CLIENT_ID`, `VIETQR_API_KEY`, `BANK_ACCOUNT_NUMBER`, `BANK_ACCOUNT_NAME`, `JWT_PRIVATE_KEY_PATH`, `JWT_PUBLIC_KEY_PATH`, `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`, `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`

Development: use `.env.local` (never committed). Production: `/etc/electromart/secrets/.env` (chmod 600, root-only).

---

## Testing Requirements
| Layer | Min Coverage |
|---|---|
| Utility functions | 100% |
| Service layer | 90% |
| API routes | 80% |
| Agent tools | 70% |

VietQR and GitHub APIs are always mocked in tests — never call real APIs in the test suite. Claude is mocked for agent tool tests (test the tool call parsing, not LLM output).

Test structure: `tests/unit/`, `tests/integration/` (real test DB), `tests/e2e/` (httpx + FastAPI test client), `tests/fixtures/`.
