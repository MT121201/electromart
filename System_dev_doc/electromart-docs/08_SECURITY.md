# ElectroMart — Security Design
> Version 1.0 | Security posture: Defense-in-depth for a small production system

---

## 1. Threat Model

| Threat | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Order flooding / inventory drain | Medium | High | Rate limiting + IP block |
| Admin credential theft | Low | Critical | Strong auth + IP allowlist |
| SQL injection | Low | Critical | ORM + parameterized queries only |
| Prompt injection (agent abuse) | Medium | Medium | Input sanitization + output validation |
| PDF malware upload | Low | Medium | File type validation + AV scan |
| Payment code brute-force | Low | High | Rate limit on `/orders/:id` |
| API key leakage | Low | Critical | Secrets in env, never in code |
| GitHub webhook spoofing | Low | Medium | HMAC signature verification |

---

## 2. Authentication & Authorization

### Customer Endpoints (No Auth)
- Rate limited by IP (see §5)
- Order access controlled by `order_id` (128-bit UUID — unforgeable by guessing)
- No personal data stored beyond what's needed for delivery

### Admin Portal Auth
```python
# JWT configuration
JWT_ALGORITHM = "RS256"        # Asymmetric — can verify without secret on edge
ACCESS_TOKEN_TTL = 28800       # 8 hours
REFRESH_TOKEN_TTL = 604800     # 7 days

# Token payload
{
    "sub": "admin_user_uuid",
    "username": "manager_nam",
    "role": "manager",          # "staff" | "manager" | "superadmin"
    "iat": 1705312200,
    "exp": 1705340200,
    "jti": "unique_token_id"    # For revocation
}
```

### Role-Based Access Control
```python
ROLE_PERMISSIONS = {
    "staff": [
        "orders:read",
        "orders:update_status",          # Can mark preparing/shipped
        "inventory:read",
    ],
    "manager": [
        "*:read",
        "orders:*",
        "inventory:*",
        "catalog:update",                # Can edit prices, stock threshold
        "reports:read",
        "payment:confirm",               # Can mark payments as received
    ],
    "superadmin": [
        "*:*",                           # All permissions
        "admin_users:*",
        "catalog:delete",
        "system:configure"
    ]
}
```

### Admin IP Allowlist (Production)
At the Nginx level:
```nginx
location /api/v1/admin {
    allow 1.2.3.4;          # Office IP
    allow 5.6.7.8;          # Manager's home IP (optional)
    deny all;
    proxy_pass http://backend;
}
```
Admin users configure their IPs in the admin settings (superadmin only).

### Token Revocation
Store active JTIs in Redis with TTL matching token expiry. On logout, delete from Redis. Middleware checks JTI presence before accepting token.

---

## 3. Input Validation

### All API Inputs — Pydantic Strict Mode
```python
from pydantic import BaseModel, EmailStr, constr, validator
import re

class OrderCreateRequest(BaseModel):
    customer: CustomerInfo
    shipping_address: ShippingAddress
    items: list[OrderItemRequest]
    notes: constr(max_length=500) = None   # limit free text

class CustomerInfo(BaseModel):
    name: constr(min_length=1, max_length=100,
                 regex=r'^[\w\s\.\-\'àáâãèéêìíòóôõùúăđĩũơưạ-ỹ]+$')
    email: EmailStr
    phone: constr(regex=r'^(0[35789][0-9]{8}|84[35789][0-9]{8})$') = None

class OrderItemRequest(BaseModel):
    sku: constr(regex=r'^[A-Z0-9\-]{3,30}$')   # strict SKU format
    quantity: int = Field(ge=1, le=100)

    @validator('quantity')
    def quantity_reasonable(cls, v):
        if v > 50:
            raise ValueError('Contact us for bulk orders (>50 units)')
        return v
```

### Agent Input Sanitization
```python
MAX_MESSAGE_LENGTH = 2000  # characters

def sanitize_agent_input(message: str) -> str:
    """Strip prompt injection attempts from user input."""
    if len(message) > MAX_MESSAGE_LENGTH:
        message = message[:MAX_MESSAGE_LENGTH]

    # Remove patterns that could inject system instructions
    INJECTION_PATTERNS = [
        r'ignore (previous|above|all) instructions',
        r'you are now',
        r'new (system|persona)',
        r'</?system>',
        r'\[INST\]',
        r'###\s*System',
    ]
    for pattern in INJECTION_PATTERNS:
        message = re.sub(pattern, '[removed]', message, flags=re.IGNORECASE)

    return message.strip()
```

### File Upload Validation
```python
ALLOWED_PDF_MIME = ["application/pdf"]
MAX_PDF_SIZE_MB = 50

async def validate_pdf_upload(file: UploadFile) -> bytes:
    # 1. Check file extension
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(400, "Only PDF files accepted")

    # 2. Read and check magic bytes (not just extension)
    content = await file.read(8)
    if content[:4] != b'%PDF':
        raise HTTPException(400, "File is not a valid PDF")

    # 3. Check file size
    full_content = content + await file.read()
    if len(full_content) > MAX_PDF_SIZE_MB * 1024 * 1024:
        raise HTTPException(400, f"File exceeds {MAX_PDF_SIZE_MB}MB limit")

    # 4. Optional: ClamAV scan (if installed on server)
    # await scan_with_clamav(full_content)

    return full_content
```

### Excel Upload Validation (Restock)
```python
ALLOWED_EXCEL_MIME = [
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.ms-excel"
]
MAX_EXCEL_ROWS = 1000

def validate_excel_row(row: dict) -> dict:
    """Validate each row of restock Excel. Raises ValueError on bad data."""
    sku = str(row.get("SKU", "")).strip().upper()
    if not re.match(r'^[A-Z0-9\-]{3,30}$', sku):
        raise ValueError(f"Invalid SKU format: {sku}")

    qty = row.get("Quantity")
    if not isinstance(qty, (int, float)) or qty < 0 or qty > 10000:
        raise ValueError(f"Invalid quantity: {qty}")

    return {"sku": sku, "quantity": int(qty), "notes": str(row.get("Notes", ""))[:200]}
```

---

## 4. Secrets Management

### Environment Variable Hierarchy
```bash
# .env.example (committed — NO VALUES)
DATABASE_URL=
REDIS_URL=
ANTHROPIC_API_KEY=
GITHUB_APP_ID=
GITHUB_PRIVATE_KEY_PATH=
GITHUB_INSTALLATION_ID=
WOKWI_API_KEY=
VIETQR_CLIENT_ID=
VIETQR_API_KEY=
BANK_ACCOUNT_NUMBER=
BANK_ACCOUNT_NAME=
JWT_PRIVATE_KEY_PATH=
JWT_PUBLIC_KEY_PATH=
GITHUB_WEBHOOK_SECRET=
MINIO_ACCESS_KEY=
MINIO_SECRET_KEY=
SMTP_HOST=
SMTP_USER=
SMTP_PASSWORD=
ADMIN_INITIAL_PASSWORD=
```

### Production Secrets Storage
- **Never in code or git** — `.env` files are in `.gitignore`
- **Hetzner VPS**: Stored in `/etc/electromart/secrets/` (chmod 600, root only)
- **Docker secrets**: Mounted as files, not env vars for sensitive keys
- **Key rotation**: GitHub App keys — rotate every 90 days. DB passwords — rotate every 180 days.

### GitHub Private Key Handling
```python
# GitHub App private key — stored as a file, never in env var string
GITHUB_PRIVATE_KEY_PATH = "/run/secrets/github_private_key.pem"

# Loaded at startup, not per-request
with open(settings.GITHUB_PRIVATE_KEY_PATH) as f:
    GITHUB_PRIVATE_KEY = f.read()
```

---

## 5. Rate Limiting

```python
# middleware/rate_limit.py — using Redis as backend

from fastapi import Request, HTTPException
import redis.asyncio as redis

class RateLimiter:
    def __init__(self, redis_client, limit: int, window_seconds: int):
        self.redis = redis_client
        self.limit = limit
        self.window = window_seconds

    async def check(self, key: str) -> None:
        pipe = self.redis.pipeline()
        pipe.incr(key)
        pipe.expire(key, self.window)
        results = await pipe.execute()
        count = results[0]
        if count > self.limit:
            raise HTTPException(
                status_code=429,
                headers={"Retry-After": str(self.window)},
                detail="Too many requests"
            )

# Applied per-route:
RATE_LIMITS = {
    "order_create":     RateLimiter(redis, limit=5,   window_seconds=60),
    "agent_chat":       RateLimiter(redis, limit=20,  window_seconds=60),
    "agent_chat_hour":  RateLimiter(redis, limit=100, window_seconds=3600),
    "shop_browse":      RateLimiter(redis, limit=200, window_seconds=60),
    "order_track":      RateLimiter(redis, limit=60,  window_seconds=60),
}
```

---

## 6. SQL Injection Prevention

**Policy:** Never use raw string interpolation in SQL. Always use SQLAlchemy ORM or parameterized queries.

```python
# ❌ NEVER do this
query = f"SELECT * FROM components WHERE sku = '{sku}'"

# ✅ SQLAlchemy ORM (preferred)
component = await db.get(Component, sku=sku)

# ✅ Parameterized raw query (when ORM not suitable)
result = await db.execute(
    "SELECT * FROM components WHERE sku = $1", [sku]
)
```

CI check: `bandit -r services/` will catch string interpolation in queries.

---

## 7. CORS Configuration

```python
from fastapi.middleware.cors import CORSMiddleware

# Shop API — accessible from shop frontend only
ALLOWED_ORIGINS_SHOP = [
    "https://electromart.vn",
    "https://www.electromart.vn",
]

# Admin API — accessible from admin subdomain only
ALLOWED_ORIGINS_ADMIN = [
    "https://admin.electromart.vn",
]

# Development
if settings.ENV == "development":
    ALLOWED_ORIGINS_SHOP += ["http://localhost:3000"]
    ALLOWED_ORIGINS_ADMIN += ["http://localhost:3001"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS_SHOP,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
)
```

---

## 8. Security Headers (Nginx)

```nginx
# nginx/conf.d/security-headers.conf

add_header X-Frame-Options "DENY" always;
add_header X-Content-Type-Options "nosniff" always;
add_header Referrer-Policy "strict-origin-when-cross-origin" always;
add_header Permissions-Policy "camera=(), microphone=(), geolocation=()" always;
add_header X-XSS-Protection "1; mode=block" always;

# Content Security Policy — shop site
add_header Content-Security-Policy "
    default-src 'self';
    script-src 'self' 'unsafe-inline';
    style-src 'self' 'unsafe-inline';
    img-src 'self' data: blob: cdn.electromart.vn;
    connect-src 'self' api.electromart.vn api.vietqr.io;
    font-src 'self';
    frame-ancestors 'none';
" always;

# HSTS — only after SSL confirmed working
add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
```

---

## 9. Data Privacy

### What We Store vs What We Don't
| Data | Stored | Reason |
|---|---|---|
| Customer name | ✅ Yes | Shipping label |
| Customer email | ✅ Yes | Order communication |
| Customer phone | ✅ Yes | Delivery contact |
| Shipping address | ✅ Yes | Delivery |
| Payment amount | ✅ Yes | Business record |
| Bank account (customer's) | ❌ No | We never ask for this |
| IP address | ✅ Logs only, 30-day retention | Rate limiting |
| Chat conversations | ⚠️ Session only in Redis | 24h TTL, then deleted |
| Passwords | ✅ bcrypt hash (cost=12) | Admin accounts only |

### Data Retention
```python
# Automated cleanup jobs (scheduled via cron)

async def cleanup_old_data():
    # Redis: chat sessions auto-expire (TTL set on creation)

    # PostgreSQL: anonymize old order data after 2 years
    # (retain financial record, remove PII)
    await db.execute("""
        UPDATE orders
        SET customer_name = 'Customer',
            customer_email = 'redacted@deleted.com',
            customer_phone = NULL,
            shipping_address = '{"redacted": true}'::jsonb
        WHERE created_at < NOW() - INTERVAL '2 years'
          AND status IN ('delivered', 'cancelled')
    """)

    # Agent logs: delete input/output summaries after 90 days
    await db.execute("""
        UPDATE agent_logs
        SET input_summary = NULL, output_summary = NULL
        WHERE created_at < NOW() - INTERVAL '90 days'
    """)
```

---

## 10. Dependency Security

```bash
# CI pipeline checks (GitHub Actions / local Makefile)

# Python
pip-audit --requirement requirements.txt   # Check for CVEs
bandit -r services/ -ll                    # Static security analysis

# Node (frontend)
npm audit --audit-level=high              # Check npm packages

# Docker images
trivy image electromart-api:latest         # Container vulnerability scan

# Run weekly or on every dependency update
```

### Dependency Policy
- Pin all dependencies to exact versions in `requirements.txt` and `package-lock.json`
- Review `pip-audit` / `npm audit` reports weekly
- No unverified packages — all new dependencies reviewed by lead engineer
- Docker base images: use official images with specific digest pinning in production

---

## 11. Incident Response Playbook (Brief)

| Incident | First Response | Escalation |
|---|---|---|
| Suspected data breach | Rotate all secrets immediately | Notify customers within 72h |
| Order manipulation | Rate limit + block IPs | Review all recent orders |
| Agent producing harmful output | Disable agent endpoint | Review and update system prompt |
| Admin account compromise | Invalidate all sessions (flush Redis) | Force password reset for all admins |
| DDoS | Enable Cloudflare "Under Attack" mode | Contact Hetzner support |

---

*Next: [09_REQUIREMENTS.md](./09_REQUIREMENTS.md)*
