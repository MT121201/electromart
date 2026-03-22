# ElectroMart — Claude Code Rules
> This file governs how Claude Code builds and maintains this project.
> File: CLAUDE.md (place in repo root — Claude Code reads this automatically)
> NON-NEGOTIABLE: These rules apply to every task in this codebase.

---

## PRIME DIRECTIVE

> **This is a million-dollar production system, not a prototype.**
> Every file, function, and decision should reflect that.
> When in doubt: be explicit, be traceable, be boring (boring code is good code).

---

## RULE 1: README IN EVERY SERVICE

Every directory under `services/`, `workers/`, `frontend/apps/`, and `packages/` MUST contain a `README.md` with TWO sections:

### Section A — Business Stakeholder View
Written for non-engineers: product managers, founders, investors.
- What does this service DO in plain English?
- What business problem does it solve?
- What breaks if this service goes down?
- Who are the users of this service?

### Section B — Engineer View
Written for the next developer.
- How does this service work? (architecture, data flow)
- How to run it locally?
- Key environment variables it needs
- External dependencies (APIs, databases it touches)
- How to run its tests?
- Gotchas, sharp edges, non-obvious decisions

### Template
```markdown
# {Service Name}

## Business Overview
{2-4 sentences for non-engineers}

**If this goes down:** {what breaks for customers/admins}
**Users of this service:** {who calls it / who benefits}

---

## Engineering Guide

### Architecture
{brief description, data flow if complex}

### Local Development
\`\`\`bash
# Commands to run this service
\`\`\`

### Environment Variables
| Variable | Required | Description |
|----------|----------|-------------|
| DATABASE_URL | Yes | PostgreSQL connection string |

### External Dependencies
- PostgreSQL (reads/writes tables: X, Y, Z)
- Redis (pub/sub: X, job queue: Y)
- Claude API (for: agent tasks)

### Running Tests
\`\`\`bash
pytest tests/ -v
\`\`\`

### Known Gotchas
- {Anything that surprised you or will surprise the next engineer}
```

---

## RULE 2: DEVNOTE IN EVERY REPO

Every service/package MUST maintain a `DEVNOTE.md` in its directory root.

### Purpose
DEVNOTE is a living map of the codebase. It prevents:
- Duplicate functions being written
- Engineers spending 30 min finding where something lives
- "Dead code" confusion (is this used or not?)

### Format
```markdown
# DEVNOTE — {Service Name}
> Last updated: {date} by Claude Code
> Update this file every time you create, modify, or delete a file in this directory.

## File Map

### {filename.py}
**Purpose:** {what this file is for}
**Key Functions/Classes:**
| Name | Signature | Does |
|------|-----------|------|
| `create_order` | `async (db, req: OrderRequest) -> Order` | Creates order record, generates payment code |
| `OrderService` | class | Orchestrates order creation and lifecycle |
**Used by:** {api/routes/orders.py, workers/email_worker.py}
**Depends on:** {models/order.py, services/payment/vietqr.py}
**Status:** ✅ Active

---

### {another_file.py}
...
```

### DEVNOTE Update Trigger
**Claude Code MUST update DEVNOTE.md when:**
- Creating a new file → add its entry
- Adding a function to a file → add to that file's function table
- Deleting a file → remove its entry (add a `~~strikethrough~~ Deleted: {date}` line if mid-session)
- Renaming a function → update the signature row
- Changing what a function does → update the "Does" column

---

## RULE 3: CODE QUALITY STANDARDS

### Python (Backend)
```python
# ─── Required on every file ───────────────────────────────────────
"""
Module: {module_name}
Purpose: {one sentence}
Part of: {service name}
"""

# ─── Type annotations: ALWAYS ─────────────────────────────────────
# Bad
async def create_order(db, data):
    pass

# Good
async def create_order(db: AsyncSession, data: OrderCreateRequest) -> Order:
    pass

# ─── Docstrings: ALWAYS on non-trivial functions ──────────────────
async def generate_payment_code(db: AsyncSession) -> str:
    """
    Generate a unique short payment code (e.g. PAY-A3K9).

    Retries up to 10 times on collision (statistically impossible after).
    Raises ValueError if all retries fail (signals code length needs increasing).

    Returns:
        str: Payment code in format 'PAY-{4 chars}'
    """

# ─── No magic numbers ─────────────────────────────────────────────
# Bad
if stock_qty < 5:

# Good
LOW_STOCK_DEFAULT_THRESHOLD = 5
if stock_qty < component.low_stock_threshold:

# ─── Error handling: explicit, never silent ───────────────────────
# Bad
try:
    result = await vietqr.generate_qr(...)
except:
    pass

# Good
try:
    result = await vietqr.generate_qr(...)
except VietQRError as e:
    logger.error("VietQR generation failed", order_id=order.id, error=str(e))
    await mark_qr_pending(db, order.id)
    raise
```

### TypeScript (Frontend)
```typescript
// ─── Strict mode always ───────────────────────────────────────────
// tsconfig.json: "strict": true

// ─── Explicit return types on all functions ───────────────────────
// Bad
async function fetchOrder(id: string) { ... }

// Good
async function fetchOrder(id: string): Promise<Order> { ... }

// ─── No `any` ─────────────────────────────────────────────────────
// Use `unknown` + type guards if the type is genuinely unknown

// ─── Component prop types: always explicit ────────────────────────
interface ComponentCardProps {
  sku: string;
  name: string;
  priceVnd: number;
  inStock: boolean;
  onAddToCart: (sku: string) => void;
}
```

---

## RULE 4: COMMIT MESSAGE FORMAT

```
{type}({scope}): {short description}

{optional body — why, not what}

{optional: References #issue}
```

Types: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `security`

Examples:
```
feat(orders): add idempotency key support for order creation

Prevents duplicate orders when customer retries after network timeout.
Uses Redis to track processed idempotency keys with 24h TTL.

fix(agent): handle VietQR timeout gracefully

Was silently failing and leaving orders without QR codes.
Now queues for retry and notifies admin if retry fails.

security(api): add rate limiting to order creation endpoint

5 requests per minute per IP. Prevents inventory drain attacks.
```

---

## RULE 5: TESTING REQUIREMENTS

### Coverage Targets
| Layer | Minimum Coverage | Priority |
|---|---|---|
| API routes | 80% | Must |
| Service layer | 90% | Must |
| Agent tools | 70% | Should |
| Utility functions | 100% | Must |
| Frontend components | 60% | Could |

### Test File Location
```
tests/
├── unit/          ← Pure function tests, no external dependencies
├── integration/   ← Tests with real DB (test DB, not production)
├── e2e/           ← API-level tests (httpx + FastAPI test client)
└── fixtures/      ← Shared fixtures, factory functions
```

### Required Tests (Minimum)
- Every API endpoint has at least one happy-path and one error-path test
- Order creation: test inventory decrement, payment code uniqueness
- Agent: test tool call parsing, not the LLM output itself (mock Claude)
- VietQR: always mocked in tests (no real API calls in test suite)
- GitHub: always mocked in tests

---

## RULE 6: ENVIRONMENT & SECRETS

```python
# ─── NEVER ────────────────────────────────────────────────────────
ANTHROPIC_API_KEY = "sk-ant-..."        # hardcoded in code
os.environ["API_KEY"] = "..."          # set in code
print(f"Using key: {api_key}")         # logged secrets

# ─── ALWAYS ───────────────────────────────────────────────────────
from app.config import settings
client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
logger.info("API client initialized", model=settings.claude_model)  # no key in log
```

All configuration in `app/config.py` using `pydantic-settings`.
All secrets loaded from environment variables only.
Never commit `.env` files (they're in `.gitignore`).

---

## RULE 7: LOGGING STANDARDS

```python
import structlog

logger = structlog.get_logger()

# ─── Structured logging ALWAYS ────────────────────────────────────
# Bad
print(f"Order created: {order_id}")
logger.info(f"Processing order {order_id} for {email}")

# Good
logger.info(
    "order_created",
    order_id=str(order.id),
    payment_code=order.payment_code,
    total_vnd=order.total_vnd,
    item_count=len(items)
)

# ─── Log levels ───────────────────────────────────────────────────
# DEBUG: detailed tracing (disabled in production)
# INFO: normal business events (order placed, agent called, email sent)
# WARNING: handled problems (VietQR retry, low stock alert)
# ERROR: unhandled problems (DB connection lost, API key invalid)
# CRITICAL: system-level failures (startup failed, can't write to DB)

# ─── Never log ────────────────────────────────────────────────────
# - API keys or secrets
# - Full customer email or phone (only first 3 chars + ***)
# - Full credit card or payment details
# - Full conversation transcripts (only summaries in agent_logs)
```

---

## RULE 8: DATABASE ACCESS

```python
# ─── Always use the session from dependency injection ─────────────
# Bad (creates its own session — bypasses transaction management)
async def my_function():
    async with AsyncSession(engine) as db:
        ...

# Good
async def my_route(db: AsyncSession = Depends(get_db)):
    result = await my_service.do_thing(db)

# ─── Never raw string SQL ─────────────────────────────────────────
# Bad
await db.execute(f"SELECT * FROM orders WHERE email = '{email}'")

# Good — ORM
orders = await db.execute(select(Order).where(Order.customer_email == email))

# Good — parameterized raw (when ORM won't work)
await db.execute(text("SELECT * FROM orders WHERE email = :email"), {"email": email})

# ─── Migrations only via Alembic ──────────────────────────────────
# Never ALTER TABLE manually in production. Always create a migration.
# Never edit an existing migration file after it's been run.
```

---

## RULE 9: KNOWLEDGE GRAPH MAINTENANCE

During implementation, Claude Code maintains `KNOWLEDGE_GRAPH.json` in repo root.

### Schema
```json
{
  "nodes": [
    {
      "id": "api.orders.create_order",
      "type": "function",
      "label": "create_order()",
      "file": "services/api/routes/orders.py",
      "description": "POST /orders handler"
    },
    {
      "id": "db.orders",
      "type": "db_table",
      "label": "orders table"
    }
  ],
  "edges": [
    {
      "from": "api.orders.create_order",
      "to": "db.orders",
      "relation": "writes",
      "description": "Creates order record"
    },
    {
      "from": "api.orders.create_order",
      "to": "worker.email",
      "relation": "triggers",
      "description": "Enqueues confirmation email"
    }
  ]
}
```

### Update Trigger
Update `KNOWLEDGE_GRAPH.json` when:
- A new API endpoint is created → add node + edges
- A new agent tool is added → add node + edges to DB/external services
- A worker job is created → add node + trigger edges
- A function is deleted → remove its node (and all edges referencing it)

Also maintain `KNOWLEDGE_GRAPH.html` — a visual rendering of this graph.

---

## RULE 10: PULL REQUEST CHECKLIST

Before marking any PR as ready for review:

```
□ README.md updated if service behavior changed
□ DEVNOTE.md updated for every file touched
□ KNOWLEDGE_GRAPH.json updated for new endpoints/agents/workers
□ All new functions have type annotations and docstrings
□ Tests written for new functionality
□ No secrets hardcoded
□ No print() statements (use logger)
□ No TODO comments (create a GitHub issue instead)
□ Alembic migration created for any schema changes
□ Migration is reversible (has downgrade() implemented)
□ bandit passes (no security warnings)
```

---

## RULE 11: WHAT NOT TO BUILD (v1 SCOPE GUARD)

If a task would require implementing any of the following, STOP and ask:

- Customer login / accounts
- Online payment gateway (VNPAY, MoMo, ZaloPay, Stripe)
- Mobile app (React Native, Flutter)
- Multi-vendor / multi-store
- Real-time inventory webhooks from banks
- Multi-currency support
- Product reviews / ratings

These are explicitly out of scope for v1. See `09_REQUIREMENTS.md §3`.

---

## RULE 12: AI AGENT GUARD RAILS

When writing or modifying agent code:

- **System prompts are code**: version-controlled, reviewed like code, tested with adversarial inputs
- **Tool results must be validated**: never pass raw Claude output directly to DB or external API
- **Max iterations**: every agent loop has `max_iterations = 10` guard to prevent runaway loops
- **Token budgets**: every agent call has explicit `max_tokens` set
- **Sensitive data filtering**: before logging agent I/O, run through PII redactor
- **Injection sanitization**: user input sanitized before inclusion in any prompt (see `08_SECURITY.md §3`)

---

*This file is authoritative. When in doubt, follow this file.*
*Violations should be flagged in code review and fixed before merge.*
