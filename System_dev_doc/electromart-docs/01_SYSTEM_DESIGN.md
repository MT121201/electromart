# ElectroMart — System Design
> Version 1.0 | Audience: Engineering leads, technical stakeholders
> Status: Specification (pre-build)

---

## 1. Product Vision

ElectroMart is an **AI-native electronics retail platform** for makers, engineers, and hobbyists. It sells physical components (MCU boards, sensors, modules), provides AI-assisted project planning, and delivers custom embedded firmware as a managed service — all without requiring customer accounts.

---

## 2. High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                          CUSTOMER SURFACE                               │
│                                                                         │
│   ┌──────────────┐    ┌──────────────┐    ┌──────────────────────────┐ │
│   │  Shop Page   │    │  AI Chat     │    │  Order Tracker           │ │
│   │  (Next.js)   │    │  Widget      │    │  /track/:order_id        │ │
│   └──────┬───────┘    └──────┬───────┘    └────────────┬─────────────┘ │
└──────────┼────────────────────┼────────────────────────┼───────────────┘
           │                    │                         │
           ▼                    ▼                         ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                         API GATEWAY (FastAPI)                           │
│           Rate limiting · Request logging · Auth middleware             │
│           /api/v1/shop  /api/v1/agent  /api/v1/orders  /api/v1/admin   │
└───────┬──────────────┬──────────────┬──────────────┬────────────────────┘
        │              │              │              │
        ▼              ▼              ▼              ▼
┌──────────────┐ ┌──────────────┐ ┌───────────┐ ┌───────────────────────┐
│ Shop Service │ │ Agent        │ │  Order    │ │  Admin Service        │
│              │ │ Orchestrator │ │  Service  │ │                       │
│ - catalog    │ │              │ │           │ │ - order management    │
│ - search     │ │ - Q&A Agent  │ │ - create  │ │ - inventory mgmt      │
│ - inventory  │ │ - Project    │ │ - track   │ │ - payment confirm     │
│              │ │   Planner    │ │ - email   │ │ - reports             │
│              │ │ - Code Gen   │ │           │ │ - restock (Excel)     │
│              │ │ - Issue Fix  │ │           │ │                       │
│              │ │ - Manual     │ │           │ │                       │
│              │ │   Ingestion  │ │           │ │                       │
│              │ │ - Report Gen │ │           │ │                       │
└──────┬───────┘ └──────┬───────┘ └─────┬─────┘ └──────────┬────────────┘
       │                │               │                   │
       └────────────────┴───────────────┴───────────────────┘
                                 │
                    ┌────────────▼────────────┐
                    │    DATA LAYER           │
                    │                         │
                    │  PostgreSQL + pgvector  │
                    │  Redis (job queue/cache)│
                    │  MinIO (PDF/file store) │
                    │  GitHub API             │
                    │  Wokwi API (simulator)  │
                    │  VietQR API             │
                    │  Claude API             │
                    │  Tavily / Serper (web)  │
                    └─────────────────────────┘
```

---

## 3. Service Breakdown

### 3.1 Shop Service
**Responsibility:** Product catalog, inventory, search, component detail pages.

| Capability | Implementation |
|---|---|
| Catalog listing | PostgreSQL `components` table with full-text search |
| Inventory tracking | Atomic decrement on order placement, low-stock events |
| Component detail | Rich metadata + related manual excerpts from vector DB |
| Restock import | Excel upload → Agent parses → bulk upsert |

### 3.2 Agent Orchestrator
**Responsibility:** Routes user intent to the correct specialist agent. The only service that calls the Claude API directly.

Six specialist agents (see `05_AGENT_DESIGN.md` for full detail):

| Agent | Trigger | Output |
|---|---|---|
| **Q&A Agent** | "How do I connect this sensor?" | Grounded answer from vector KB + manuals |
| **Project Planner** | "I want to build X" | Multi-turn conversation → component recommendation list |
| **Manual Ingestion Agent** | Admin uploads PDF | Extracted structured data → PostgreSQL + pgvector |
| **Code Generation Agent** | Customer orders code service | Code repo → GitHub, Wokwi simulation |
| **Issue Fixer Agent** | Customer reports deployment error | Diagnose → patch → re-push to GitHub |
| **Report Agent** | Daily cron / admin request | Sales summary, inventory warnings |

### 3.3 Order Service
**Responsibility:** Stateless order placement, payment ID generation, VietQR integration, email dispatch.

Key design: Orders are **eventually consistent**. Customer gets `202 Accepted` + `order_id` immediately. Background worker handles email, QR generation, inventory update.

### 3.4 Admin Service
**Responsibility:** Internal-only endpoints for the manager portal. Protected by API key + optional IP allowlist.

Capabilities: Order pipeline management (New → Preparing → Shipped → Delivered), payment confirmation, inventory dashboard, daily report view, restock Excel processing.

---

## 4. Key Architectural Decisions

### 4.1 Monorepo Structure (Recommended)
```
electromart/
├── services/
│   ├── api-gateway/       # FastAPI entry point, routing, middleware
│   ├── shop/              # Catalog, inventory
│   ├── agents/            # All 6 agents + orchestrator
│   ├── orders/            # Order lifecycle
│   └── admin/             # Manager portal backend
├── frontend/
│   ├── shop/              # Next.js customer-facing site
│   └── admin/             # Next.js admin portal (separate build)
├── workers/
│   ├── email_worker/      # Async email via queue
│   ├── report_worker/     # Daily cron
│   └── ingestion_worker/  # PDF processing pipeline
├── shared/
│   ├── models/            # SQLAlchemy models (shared)
│   ├── schemas/           # Pydantic schemas (shared)
│   └── utils/             # Common utilities
├── infra/
│   ├── docker-compose.yml
│   ├── docker-compose.prod.yml
│   └── nginx/
├── docs/                  # This folder
└── scripts/               # DB migrations, seed data, tooling
```

### 4.2 Why NOT Microservices Yet
At < 500 orders/month, the overhead of inter-service networking, independent deployments, and distributed tracing is pure waste. We use a **modular monolith** pattern:
- All Python services share one FastAPI app with separate routers
- Each module has clean internal boundaries (no cross-module imports except via interfaces)
- Split into true microservices when a specific bottleneck appears (almost always: the agent service under load)
- Docker Compose for dev and production; the Compose file *is* the deployment spec

### 4.3 Async-First for Heavy Operations
```
Customer Request
     │
     ▼
API Gateway ──► Order Service ──► Return 202 + order_id (< 200ms)
                     │
                     ▼
              Redis Queue (ARQ or Celery)
                     │
         ┌───────────┼───────────┐
         ▼           ▼           ▼
    Email Worker  QR Worker  Inventory Worker
```

Heavy operations (PDF ingestion, code generation, simulation) all go through this queue. Never block the HTTP response.

### 4.4 Knowledge Base vs Component Database — Decision

These are **separate concerns, separate tables, but same PostgreSQL instance**:

| DB | Purpose | Key Tables |
|---|---|---|
| **Component DB** | What we sell: SKU, price, stock, specs | `components`, `component_specs`, `categories` |
| **Knowledge Base (KB)** | How to use things: manuals, wiring, config, projects | `manuals`, `kb_chunks`, `projects`, `project_components` |
| **Vector DB** (pgvector) | Semantic search over KB chunks | `vector_embeddings` table with `embedding vector(1536)` |

They are linked: `components.id` ↔ `kb_chunks.component_id`. A component can have many KB chunks (manual pages, wiring guides, FAQ). A project links to many components.

### 4.5 Deployment: Hetzner CX32 + Docker Compose

**Why Hetzner:**
- €15-22/month for 4 vCPU / 8GB RAM — enough for all services + DB + Redis
- EU data centers, GDPR compliant
- Block storage for MinIO (PDF files) at €0.0598/GB
- Snapshot backups built-in

**Scale escape hatch:** Every service is already containerized. When you outgrow one VPS:
1. Move PostgreSQL → managed Neon or Supabase (zero code change, just env var)
2. Move Redis → Upstash (zero code change)
3. Move agent service → separate VPS or Railway (it's already isolated)
4. Front with Cloudflare for CDN + DDoS protection (free tier covers initial traffic)

---

## 5. External Service Dependencies

| Service | Purpose | Fallback |
|---|---|---|
| **Anthropic Claude API** | All agent intelligence | Queue + retry with exponential backoff |
| **VietQR API** | Payment QR generation | Generate static QR template locally |
| **GitHub API** | Code delivery repos | Store code in MinIO, notify admin |
| **Wokwi API** | Arduino simulation | Skip simulation, flag for human review |
| **Tavily API** | Web search for project planner | Serper.dev as backup |
| **SMTP (SendGrid/Mailgun)** | Transactional email | Queue + retry, admin fallback alert |

---

## 6. System Quality Attributes

| Attribute | Target | How |
|---|---|---|
| **Availability** | 99.5% | Docker restart policy, health checks, Hetzner 99.9% SLA |
| **Order Latency** | < 300ms p95 (placement) | Async pattern, Redis queue |
| **Agent Response** | < 8s p90 (Claude API is the bottleneck) | Streaming responses to frontend |
| **Data Safety** | RPO < 1 hour | Daily PostgreSQL dumps to object storage |
| **Extensibility** | Add component in < 5 min | Admin Excel import → agent parses |
| **Observability** | All agent calls logged | Structured JSON logging + correlation IDs |

---

## 7. Knowledge Graph (Runtime — Built During Coding Phase)

During implementation, Claude Code will maintain a live `KNOWLEDGE_GRAPH.json` in the repo root. This is a directed graph of:
- **Nodes:** API endpoints, agent states, DB tables, worker functions, frontend pages
- **Edges:** "calls", "reads", "writes", "triggers", "emits-event"

Example node connections:
```
POST /api/v1/orders
  → calls → order_service.create_order()
  → writes → orders table
  → emits → order.created (Redis queue)
  → triggers → email_worker.send_confirmation()
  → triggers → inventory_worker.decrement_stock()
  → calls → vietqr.generate_qr()
```

This graph is auto-updated by Claude Code's devnote system and visualized as an interactive HTML file (`KNOWLEDGE_GRAPH.html`) for the engineering team.

---

## 8. Data Flow: Complete Order Lifecycle

```
1. Customer browses shop
   └─► GET /api/v1/components  ──► PostgreSQL catalog query

2. Customer asks agent
   └─► POST /api/v1/agent/chat  ──► Orchestrator
       └─► Q&A Agent: vector search pgvector ──► response stream

3. Customer places order
   └─► POST /api/v1/orders  ──► 202 Accepted + {order_id, tracking_id}
       └─► [async] Redis queue
           ├─► Email: "Transfer VND X to MB Bank, note: PAY-XXXXX"
           ├─► VietQR: generate QR PNG → email attachment
           └─► Inventory: decrement component stock

4. Admin confirms payment
   └─► PATCH /api/v1/admin/orders/{id}/payment  ──► mark paid
   └─► Order status: Preparing

5. Admin ships order
   └─► PATCH /api/v1/admin/orders/{id}/status  ──► Shipped
   └─► [async] Email: tracking notification to customer

6. Daily report (00:01 ICT)
   └─► Cron ──► Report Agent ──► summarize sales/stock ──► admin dashboard
       └─► if stock < threshold: alert email to admin
```

---

*Next: [02_DATABASE_DESIGN.md](./02_DATABASE_DESIGN.md)*
