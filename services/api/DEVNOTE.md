# DEVNOTE — API Gateway Service
> Last updated: 2025-03-22 by Claude Code
> Update this file every time you create, modify, or delete a file in this directory.

## File Map

### app/main.py
**Purpose:** FastAPI application factory — registers all middleware and routers
**Key Functions/Classes:**
| Name | Signature | Does |
|---|---|---|
| `create_app` | `() -> FastAPI` | Creates FastAPI instance, registers middleware (ErrorHandler, CorrelationId, CORS), registers routers, sets up startup/shutdown lifecycle |
| `startup` | `async () -> None` | Initialises Redis pool, logs startup |
| `shutdown` | `async () -> None` | Closes Redis pool and DB engine |
**Used by:** Docker entrypoint (`uvicorn services.api.app.main:app`)
**Depends on:** `app/config.py`, `app/database.py`, `app/dependencies/redis.py`, all routers, all middleware
**Status:** ✅ Active

---

### app/config.py
**Purpose:** All application configuration via pydantic-settings — loads from environment variables
**Key Functions/Classes:**
| Name | Signature | Does |
|---|---|---|
| `Settings` | class (BaseSettings) | Declares all env vars with types and defaults |
| `settings` | module-level singleton | Import this everywhere — never instantiate Settings directly |
| `settings.cors_origins` | `@property -> list[str]` | Returns allowed CORS origins (adds localhost in dev) |
| `settings.admin_allowed_ip_list` | `@property -> list[str]` | Parses comma-separated ADMIN_ALLOWED_IPS |
**Used by:** All modules that need configuration
**Depends on:** `pydantic-settings`
**Status:** ✅ Active

---

### app/database.py
**Purpose:** Async SQLAlchemy engine, session factory, and `get_db` dependency
**Key Functions/Classes:**
| Name | Signature | Does |
|---|---|---|
| `Base` | class | Shared declarative base (imported from shared/models when available) |
| `engine` | module-level | Async SQLAlchemy engine — shared process-wide |
| `AsyncSessionLocal` | module-level | Session factory |
| `get_db` | `async () -> AsyncGenerator[AsyncSession, None]` | FastAPI dependency — provides one session per request, commits or rolls back |
**Used by:** All route handlers via `Depends(get_db)`
**Depends on:** `app/config.py`, `sqlalchemy`
**Status:** ✅ Active

---

### app/logging_config.py
**Purpose:** Configure structlog for structured JSON logging (production) or colored console (development)
**Key Functions/Classes:**
| Name | Signature | Does |
|---|---|---|
| `configure_logging` | `(debug: bool) -> None` | Sets up structlog processors and stdlib logging bridge |
**Used by:** `app/main.py` at startup
**Depends on:** `structlog`
**Status:** ✅ Active

---

### app/middleware/correlation.py
**Purpose:** Inject unique X-Request-ID into every request + bind to structlog context
**Key Functions/Classes:**
| Name | Signature | Does |
|---|---|---|
| `CorrelationIdMiddleware` | class (BaseHTTPMiddleware) | Reads or generates request ID, binds to structlog, adds to response headers |
**Used by:** `app/main.py` (registered as middleware)
**Status:** ✅ Active

---

### app/middleware/error_handler.py
**Purpose:** Catch all unhandled exceptions and return structured JSON (never HTML)
**Key Functions/Classes:**
| Name | Signature | Does |
|---|---|---|
| `ErrorHandlerMiddleware` | class (BaseHTTPMiddleware) | Catches Exception, logs error, returns JSON 500 with request_id |
**Used by:** `app/main.py` (outermost middleware)
**Status:** ✅ Active

---

### app/middleware/rate_limit.py
**Purpose:** Redis-backed per-IP and per-session rate limiting
**Key Functions/Classes:**
| Name | Signature | Does |
|---|---|---|
| `RateLimiter` | class | INCR+EXPIRE Redis pattern — raises HTTP 429 when exceeded |
| `RateLimiter.check` | `async (identifier: str) -> None` | Increments counter, raises if over limit |
| `get_client_ip` | `(request: Request) -> str` | Extracts real IP respecting X-Forwarded-For |
**Used by:** Route handlers that need rate limiting
**Status:** ✅ Active

---

### app/dependencies/auth.py
**Purpose:** JWT authentication and RBAC for admin routes
**Key Functions/Classes:**
| Name | Signature | Does |
|---|---|---|
| `AdminUser` | class | Holds authenticated admin data from JWT payload |
| `AdminUser.has_permission` | `(permission: str) -> bool` | Checks ROLE_PERMISSIONS with wildcard support |
| `get_current_admin` | `async (credentials, redis) -> AdminUser` | Validates JWT, checks JTI revocation in Redis |
| `require_permission` | `(permission: str) -> Callable` | Dependency factory — enforces a specific permission |
**Used by:** All `/admin/*` route handlers
**Depends on:** `app/config.py`, `app/dependencies/redis.py`, `python-jose`
**Status:** ✅ Active

---

### app/dependencies/redis.py
**Purpose:** Redis connection pool and FastAPI dependency
**Key Functions/Classes:**
| Name | Signature | Does |
|---|---|---|
| `init_redis` | `async () -> None` | Creates connection pool, verifies connectivity |
| `close_redis` | `async () -> None` | Closes pool — called at shutdown |
| `get_redis` | `async () -> AsyncGenerator[Redis, None]` | FastAPI dependency — yields the shared pool |
**Used by:** `app/main.py` (lifecycle), all routes needing Redis
**Status:** ✅ Active

---

### app/routers/health.py
**Purpose:** GET /health — liveness probe for Docker, load balancers, uptime monitors
**Key Functions/Classes:**
| Name | Signature | Does |
|---|---|---|
| `health_check` | `async (db, redis) -> dict` | Checks DB (SELECT 1) and Redis (PING), returns status JSON |
**Used by:** Docker healthcheck, UptimeRobot, Nginx upstream check
**Status:** ✅ Active

---

### tests/
**Purpose:** Pytest test suite
**Structure:**
- `unit/` — Pure function tests, no external deps
- `integration/` — Tests with real test DB
- `e2e/` — Full API tests via httpx AsyncClient
- `fixtures/conftest.py` — Shared fixtures: test DB setup, session rollback, async client
**Status:** ✅ Active
