# ElectroMart — TODO & Build Plan
> Version 1.0 | Methodology: Vertical slices (each phase delivers something usable)
> Track progress: update [ ] to [x] as items complete

---

## Phase Overview

```
Phase 0 (Week 1)     Infrastructure & Foundation
Phase 1 (Week 2-3)   Shop + Ordering (core business value)
Phase 2 (Week 4-5)   Admin Portal + Inventory
Phase 3 (Week 6-7)   AI Agents (Q&A + Project Planner)
Phase 4 (Week 8-9)   Code Service (Code Gen + GitHub)
Phase 5 (Week 10)    Reports + Polish + Launch Prep
Phase 6 (Ongoing)    Issue Fixer + KB Growth + Monitoring
```

---

## Phase 0 — Infrastructure & Foundation

### Goal: Everything runs locally. Database is ready. CI pipeline exists.

**Infra**
- [ ] Create Hetzner account + CX32 VPS
- [ ] Run `scripts/server_setup.sh`
- [ ] Configure Cloudflare DNS (A records for electromart.vn, api., admin.)
- [ ] SSL certificates via certbot
- [ ] Configure Nginx (reverse proxy, security headers)
- [ ] MinIO setup + bucket creation (components, manuals, payment-qr, backups)
- [ ] GitHub org: electromart-code + electromart (main repo)

**Project Foundation**
- [ ] Initialize monorepo structure (see `01_SYSTEM_DESIGN.md §4.1`)
- [ ] Python project: `pyproject.toml` + `requirements.txt` with pinned versions
- [ ] Frontend: Next.js 14 workspaces setup (`apps/shop`, `apps/admin`)
- [ ] Shared packages: `packages/ui`, `packages/types`, `packages/api-client`
- [ ] `docker-compose.dev.yml` — full local stack running
- [ ] `docker-compose.prod.yml` — production spec

**Database**
- [ ] Install pgvector extension
- [ ] Write all Alembic migrations (based on `02_DATABASE_DESIGN.md`)
- [ ] Verify migrations up/down work cleanly
- [ ] Seed scripts: `scripts/seed_categories.py`, `scripts/seed_sample_components.py`
- [ ] Load 10 real components as test data (Arduino UNO, ESP32, HC-SR04, L298N, etc.)

**CI/CD**
- [ ] GitHub Actions: test pipeline (pytest + bandit + npm audit)
- [ ] GitHub Actions: build pipeline (Docker image build + push)
- [ ] GitHub Actions: deploy pipeline (SSH + docker compose up)
- [ ] Staging environment configured

**Shared Services**
- [ ] Structured logging setup (structlog) with correlation ID middleware
- [ ] Health check endpoint (`GET /health` → returns all dependencies status)
- [ ] Error handling middleware (catch unhandled exceptions → log + 500 response)
- [ ] `app/config.py` (pydantic-settings, all env vars defined)
- [ ] JWT auth middleware (for admin routes)

**Knowledge Graph**
- [ ] Initialize `KNOWLEDGE_GRAPH.json` with Phase 0 nodes
- [ ] Build `KNOWLEDGE_GRAPH.html` renderer (simple D3.js or vis.js)

---

## Phase 1 — Shop & Ordering

### Goal: Customers can browse, order, get payment QR, and track their order.

**Shop API**
- [ ] `GET /api/v1/shop/components` (list, filter, paginate)
- [ ] `GET /api/v1/shop/components/:sku` (detail with specs)
- [ ] `GET /api/v1/shop/categories` (category tree)
- [ ] `GET /api/v1/shop/search` (full-text, pgvector TBD in Phase 3)
- [ ] Rate limiting middleware on shop routes
- [ ] Unit tests: all shop endpoints

**Order API**
- [ ] `POST /api/v1/orders` (create order, idempotency, 202 pattern)
- [ ] Payment code generation (`generate_payment_code()`)
- [ ] Inventory decrement (atomic, with event logging)
- [ ] `GET /api/v1/orders/:order_id` (tracking, public)
- [ ] `GET /api/v1/orders/:order_id/payment` (bank details + QR)
- [ ] Integration tests: full order flow

**VietQR Integration**
- [ ] VietQR API client (`services/payment/vietqr.py`)
- [ ] QR image storage in MinIO
- [ ] `GET /api/v1/orders/:id/payment/qr` — serve PNG
- [ ] Fallback: retry queue if VietQR API down

**Email Worker**
- [ ] ARQ worker setup (Redis job queue)
- [ ] Payment instructions email template (HTML + text)
- [ ] SMTP integration (SendGrid or Mailgun)
- [ ] Email worker: send on `order.created` event
- [ ] Order status change notifications

**Shop Frontend (Next.js)**
- [ ] Design system setup (Tailwind + shadcn/ui)
- [ ] Navbar + Footer components
- [ ] Homepage (`/`)
- [ ] Shop page (`/shop`) — grid, filters, pagination
- [ ] Component detail page (`/shop/[sku]`) — images, specs, add to cart
- [ ] Cart (Zustand store + localStorage persistence)
- [ ] Checkout flow (3 steps: cart → details → confirmation)
- [ ] VietQR display on order confirmation page
- [ ] Order tracker (`/track/[order_id]`) — status timeline
- [ ] Mobile responsive (all pages)

**READMEs + DEVNOTEs**
- [ ] DEVNOTE.md for services/api
- [ ] DEVNOTE.md for workers/email_worker
- [ ] DEVNOTE.md for frontend/apps/shop
- [ ] README.md for each (biz + engineer sections)
- [ ] KNOWLEDGE_GRAPH.json updated with Phase 1 nodes/edges

---

## Phase 2 — Admin Portal & Inventory

### Goal: Staff can manage orders, confirm payments, and manage stock.

**Admin Auth**
- [ ] `POST /api/v1/admin/auth/login`
- [ ] `POST /api/v1/admin/auth/refresh`
- [ ] `POST /api/v1/admin/auth/logout`
- [ ] JWT token refresh + revocation (Redis JTI store)
- [ ] Role-based access control middleware

**Admin Order API**
- [ ] `GET /admin/orders` (list, filter by status/date/payment_code)
- [ ] `GET /admin/orders/:id` (full detail)
- [ ] `PATCH /admin/orders/:id/status`
- [ ] `PATCH /admin/orders/:id/payment` (confirm payment)
- [ ] `POST /admin/orders/:id/shipping` (add tracking)

**Admin Inventory API**
- [ ] `GET /admin/inventory` (all components + stock levels)
- [ ] `GET /admin/inventory/:sku/history`
- [ ] `POST /admin/inventory/restock` (Excel upload)
- [ ] Excel parsing (openpyxl) + validation
- [ ] Restock import status tracking
- [ ] `PATCH /admin/inventory/:sku/adjust` (manual)

**Admin Catalog API**
- [ ] `POST /admin/components` (create)
- [ ] `PUT /admin/components/:sku` (update)
- [ ] `POST /admin/components/:sku/images` (upload)

**Low Stock Alert Worker**
- [ ] Check thresholds on every inventory change
- [ ] Email alert to admin when threshold crossed
- [ ] Debounce: don't spam (max 1 alert per component per day)

**Admin Frontend (Next.js)**
- [ ] Login page (JWT)
- [ ] Protected route wrapper
- [ ] Dashboard (`/dashboard`) — snapshot metrics + order action queue
- [ ] Order pipeline (`/orders`) — kanban by status
- [ ] Order detail (`/orders/[id]`) — full info + action buttons
- [ ] Inventory dashboard (`/inventory`) — stock table + alerts
- [ ] Excel restock upload + import status
- [ ] Catalog management (`/catalog`)
- [ ] Admin user management (`/settings`) — superadmin only

**READMEs + DEVNOTEs**
- [ ] DEVNOTE.md for services/admin
- [ ] README.md for services/admin
- [ ] DEVNOTE.md for frontend/apps/admin
- [ ] README.md for frontend/apps/admin
- [ ] KNOWLEDGE_GRAPH.json updated

---

## Phase 3 — AI Agents (Q&A + Project Planner)

### Goal: The chat widget is live. Customers get real answers from the KB.

**Manual Ingestion Agent**
- [ ] PDF upload endpoint (`POST /admin/manuals`)
- [ ] PDF text extraction (pdfplumber)
- [ ] Chunking pipeline (page-based + heading detection)
- [ ] Claude Sonnet extraction prompt (classify, title, clean)
- [ ] `kb_chunks` table population
- [ ] Embedding generation (Claude or OpenAI embeddings API)
- [ ] pgvector index population
- [ ] Ingestion status updates + error handling
- [ ] Ingest 5 real component manuals as initial KB
- [ ] Admin UI: manual upload + status display

**Agent Infrastructure**
- [ ] Anthropic SDK client with retry + backoff
- [ ] Agent base class (logging, token tracking, tool_use loop)
- [ ] Tool registry pattern (tools defined as Python functions with schema)
- [ ] Session management (Redis → per `session_id`)
- [ ] `agent_logs` table population on every call

**Q&A Agent**
- [ ] `vector_search_kb` tool implementation
- [ ] `get_component_specs` tool implementation
- [ ] `check_compatibility` tool implementation
- [ ] System prompt + agent loop
- [ ] Intent detection (Haiku) → routing
- [ ] Unit tests: tool functions (mocked Claude)

**Project Planner Agent**
- [ ] `search_projects_kb` tool implementation
- [ ] `web_search` tool implementation (Tavily API client)
- [ ] `find_components` tool implementation
- [ ] `save_new_project_to_kb` tool implementation
- [ ] Multi-turn conversation state management
- [ ] System prompt + state machine
- [ ] Seed 5 initial projects in KB (Arduino self-driving car, line follower, etc.)

**Agent API**
- [ ] `POST /api/v1/agent/chat` (SSE streaming)
- [ ] `POST /api/v1/agent/project/search`
- [ ] `GET /api/v1/agent/kb/component/:sku`
- [ ] Orchestrator: intent → routing

**Shop Frontend — Chat Widget**
- [ ] Floating chat bubble component
- [ ] Chat panel (messages, typing indicator, SSE stream)
- [ ] Component recommendation cards (with "Add to Cart")
- [ ] Quick-start buttons ("Ask about a component", "Plan a project")
- [ ] Mobile-responsive chat panel

**Semantic Search**
- [ ] `GET /shop/search` — vector search via pgvector
- [ ] Frontend search bar upgrade (real-time suggestions)

**READMEs + DEVNOTEs + Graph**
- [ ] DEVNOTE.md for services/agents
- [ ] README.md for services/agents
- [ ] DEVNOTE.md for workers/ingestion_worker
- [ ] KNOWLEDGE_GRAPH.json updated (agents, tools, vector DB)

---

## Phase 4 — Code Service

### Goal: Full code service pipeline from request to GitHub delivery.

**Wokwi Integration**
- [ ] Wokwi API client (`services/code_service/wokwi.py`)
- [ ] Component → Wokwi part mapping table
- [ ] `diagram.json` generation logic
- [ ] Simulation run + result polling
- [ ] Fallback for unsupported boards

**GitHub Integration**
- [ ] GitHub App setup (org: electromart-code)
- [ ] GitHub API client (`services/code_service/github.py`)
- [ ] `create_repo`, `push_files`, `add_collaborator` functions
- [ ] GitHub webhook receiver + signature verification
- [ ] Webhook → issue event handler

**Code Generation Agent**
- [ ] All tools implemented (Wokwi + GitHub + KB)
- [ ] Scoping phase (multi-turn in chat)
- [ ] Code generation prompt (Claude Opus)
- [ ] Simulation test loop (max 3 retries)
- [ ] Human review queue (flag in admin portal)
- [ ] Delivery pipeline (repo create → push → add collaborator → email)

**Issue Fixer Agent**
- [ ] Issue detection from GitHub webhook
- [ ] Error pattern library
- [ ] Diagnosis + fix generation
- [ ] Fix test in Wokwi (when applicable)
- [ ] Re-push fixed code
- [ ] GitHub issue comment with fix explanation

**Code Service API**
- [ ] `POST /code-service/requests`
- [ ] `GET /code-service/requests/:id`
- [ ] `POST /code-service/requests/:id/issues`
- [ ] `GET /admin/code-requests` (admin view)

**Code Service Frontend**
- [ ] `/code-service` landing page (explain the service)
- [ ] Request form (email, GitHub, description, budget)
- [ ] `/code-service/track/:id` — status tracker

**READMEs + DEVNOTEs + Graph**
- [ ] DEVNOTE.md for services/code_service
- [ ] README.md for services/code_service
- [ ] KNOWLEDGE_GRAPH.json updated (code pipeline, GitHub, Wokwi)

---

## Phase 5 — Reports, Polish & Launch Prep

**Report System**
- [ ] Report Agent (Haiku) implementation
- [ ] Daily cron job (`workers/report_worker.py`)
- [ ] `daily_reports` table population
- [ ] `GET /admin/reports/daily`
- [ ] `GET /admin/reports/daily/:date`
- [ ] Admin frontend: reports page with metrics + AI summary
- [ ] CSV export

**Cost Controls**
- [ ] Claude token usage dashboard in admin
- [ ] Monthly spend alert (Telegram/email when > $200)

**Launch Checklist**
- [ ] Full penetration test (manual + automated with `bandit`)
- [ ] Load test: simulate 50 concurrent users (locust)
- [ ] All READMEs reviewed by non-engineer (understandable?)
- [ ] All DEVNOTEs accurate and current
- [ ] KNOWLEDGE_GRAPH.html renders correctly
- [ ] Backup tested (restore from backup, verify data integrity)
- [ ] Uptime monitoring configured (UptimeRobot)
- [ ] Error alerting configured (Telegram bot)
- [ ] SSL working and auto-renewing
- [ ] GDPR-basic privacy policy page
- [ ] Terms of service page
- [ ] Seed production DB with real component catalog
- [ ] Upload real component manuals + run ingestion
- [ ] Smoke test: place a real order end-to-end
- [ ] Admin walkthrough: confirm payment, mark shipped, view report

---

## Phase 6 — Ongoing (Post-Launch)

- [ ] Monitor agent response quality weekly (sample review)
- [ ] Add new manuals as new components arrive
- [ ] KB expansion: ingest community content, project wikis
- [ ] Tune pgvector index after 10k+ embeddings
- [ ] Customer feedback loop → improve agent prompts
- [ ] Automated bank confirmation (Phase 1.5, when bank API available)
- [ ] SEO improvements (structured data for product pages)
- [ ] Consider: Customer account system (track multiple orders)
- [ ] Consider: Shipping rate calculator API integration
- [ ] Consider: Payment gateway integration (v2)

---

## Parallel Build Tasks (Can Run Concurrently)

```
Timeline parallel tracks:

Track A (Backend):  Phase 0 → Phase 1 API → Phase 2 API → Phase 3 → Phase 4
Track B (Frontend): Phase 1 UI → Phase 2 UI (admin) → Phase 3 chat widget → Phase 4 pages
Track C (Infra):    Phase 0 server → CI/CD → monitoring → backup verification

Track A and B can be parallel after Phase 0 completes.
Phase 3 agents require Phase 1 + 2 data layer to exist.
Phase 4 code service requires Phase 3 agent infrastructure.
```

---

## Definition of Done (Per Feature)

A feature is DONE when:
1. ✅ Functionality works as specified
2. ✅ Unit tests written and passing
3. ✅ DEVNOTE.md updated
4. ✅ README.md updated (if service changed)
5. ✅ KNOWLEDGE_GRAPH.json updated (if new node/edge)
6. ✅ No `bandit` security warnings
7. ✅ Code reviewed (by human or Claude Code self-review checklist)
8. ✅ Deployed to staging and manually tested

---

*This document is the source of truth for build progress.*
*Update `[ ]` → `[x]` as items are completed. Never delete items — archive them with a date instead.*
