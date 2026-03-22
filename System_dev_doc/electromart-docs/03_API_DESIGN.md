# ElectroMart — API Design
> Version 1.0 | Base URL: `https://api.electromart.vn/api/v1`
> Protocol: HTTPS only. JSON request/response. UTF-8 encoding.

---

## 1. API Architecture Principles

- **REST** for resource CRUD (shop, orders, admin)
- **Streaming** for agent chat responses (Server-Sent Events)
- **Async-first**: heavy operations return `202 Accepted` + a job/order ID
- **Versioning**: `/api/v1/` prefix — breaking changes get `/api/v2/`
- **Idempotency**: `POST /orders` accepts `Idempotency-Key` header to prevent duplicate orders
- **Correlation IDs**: every response includes `X-Request-ID` header for log tracing

---

## 2. Authentication

### Customer-facing endpoints
No authentication required. Rate limited by IP.

### Admin endpoints (`/admin/*`)
- JWT Bearer token from `POST /admin/auth/login`
- Tokens expire in 8 hours; refresh via `POST /admin/auth/refresh`
- Role-based: `staff` < `manager` < `superadmin`

```
Authorization: Bearer eyJhbGci...
```

### Internal service-to-service
- Shared secret via `X-Internal-Key` header (env var, never exposed to clients)

---

## 3. Standard Response Envelope

```json
// Success
{
  "success": true,
  "data": { ... },
  "meta": {
    "request_id": "req_01J8X...",
    "timestamp": "2025-01-15T10:30:00Z"
  }
}

// Paginated list
{
  "success": true,
  "data": [ ... ],
  "pagination": {
    "page": 1,
    "per_page": 20,
    "total": 143,
    "total_pages": 8
  }
}

// Error
{
  "success": false,
  "error": {
    "code": "INSUFFICIENT_STOCK",
    "message": "Component ARD-UNO-R3 only has 2 units in stock",
    "field": "items[0].quantity"
  },
  "meta": { "request_id": "req_01J8X..." }
}
```

---

## 4. Shop API (`/shop`)

### `GET /shop/components`
List components with filtering, search, pagination.

**Query params:**
| Param | Type | Description |
|---|---|---|
| `q` | string | Full-text search |
| `category` | string | Category slug |
| `tags` | string[] | Filter by tags (comma-separated) |
| `in_stock` | bool | Only show in-stock items |
| `min_price` | int | Min price VND |
| `max_price` | int | Max price VND |
| `page` | int | Default 1 |
| `per_page` | int | Default 20, max 100 |
| `sort` | string | `price_asc`, `price_desc`, `name_asc`, `newest` |

**Response `data` item:**
```json
{
  "id": "uuid",
  "sku": "ESP32-DEVKIT-V1",
  "name": "ESP32 Development Kit V1",
  "short_desc": "Dual-core 240MHz WiFi+BT MCU board",
  "category": { "id": "uuid", "slug": "microcontrollers", "name": "Microcontrollers" },
  "unit_price_vnd": 185000,
  "stock_qty": 47,
  "is_in_stock": true,
  "primary_image_url": "https://cdn.electromart.vn/...",
  "tags": ["esp32", "wifi", "bluetooth", "arduino-compatible"]
}
```

---

### `GET /shop/components/:sku`
Full component detail including specs and KB excerpts.

**Response:**
```json
{
  "id": "uuid",
  "sku": "ESP32-DEVKIT-V1",
  "name": "ESP32 Development Kit V1",
  "long_desc": "...",
  "unit_price_vnd": 185000,
  "stock_qty": 47,
  "specs": [
    { "key": "cpu", "value": "Xtensa LX6 dual-core 240MHz" },
    { "key": "flash", "value": "4MB" },
    { "key": "wifi", "value": "802.11 b/g/n" }
  ],
  "images": [
    { "url": "...", "alt": "ESP32 top view", "is_primary": true }
  ],
  "kb_highlights": [
    {
      "type": "wiring_guide",
      "title": "Power Supply Requirements",
      "excerpt": "Power via USB or 3.3V/5V pins..."
    }
  ],
  "compatible_projects": [
    { "slug": "esp32-weather-station", "name": "ESP32 Weather Station" }
  ]
}
```

---

### `GET /shop/categories`
```json
[
  {
    "id": "uuid",
    "slug": "microcontrollers",
    "name": "Microcontrollers",
    "children": [
      { "slug": "arduino", "name": "Arduino Compatible" },
      { "slug": "esp", "name": "ESP Series" }
    ]
  }
]
```

---

### `GET /shop/search`
Semantic search using vector DB (agent-powered, slower but smarter).

**Query params:** `q` (required), `limit` (default 10)

**Response:**
```json
{
  "query": "sensor that measures distance without touching",
  "results": [
    {
      "type": "component",
      "score": 0.94,
      "sku": "HC-SR04",
      "name": "HC-SR04 Ultrasonic Distance Sensor",
      "excerpt": "Non-contact distance measurement 2cm-400cm..."
    }
  ]
}
```

---

## 5. Agent API (`/agent`)

### `POST /agent/chat`
Main agent interaction endpoint. Uses Server-Sent Events for streaming.

**Request:**
```json
{
  "session_id": "sess_abc123",     // client-generated UUID, maintain across turns
  "message": "I want to build an Arduino line-following robot. Budget ~500k VND.",
  "context": {
    "current_sku": "ARD-UNO-R3",   // optional: component page context
    "cart_items": ["ESP32-DEVKIT-V1"]  // optional: current cart
  }
}
```

**Response:** `Content-Type: text/event-stream`
```
data: {"type": "intent_detected", "intent": "project_planning", "agent": "project_planner"}

data: {"type": "text_chunk", "content": "Great! A line-following robot is a "}

data: {"type": "text_chunk", "content": "fantastic beginner project. "}

data: {"type": "component_recommendation", "components": [
  {"sku": "ARD-UNO-R3", "name": "Arduino UNO R3", "quantity": 1, "role": "main_controller", "price_vnd": 145000},
  {"sku": "TCRT5000-MOD", "name": "IR Line Sensor Module", "quantity": 3, "price_vnd": 25000}
]}

data: {"type": "text_chunk", "content": "Total estimated cost: 305,000 VND "}

data: {"type": "done", "session_id": "sess_abc123", "tokens_used": 847}
```

---

### `POST /agent/project/search`
Search for known projects by description.

**Request:** `{ "query": "self-driving car arduino", "budget_vnd": 2000000 }`

**Response:**
```json
{
  "projects": [
    {
      "slug": "arduino-obstacle-avoidance-car",
      "name": "Arduino Obstacle Avoidance Car",
      "difficulty": "intermediate",
      "estimated_budget_vnd": 850000,
      "match_score": 0.91,
      "components_available": true,
      "missing_components": []
    }
  ],
  "web_search_triggered": false
}
```

---

### `GET /agent/kb/component/:sku`
Ask the KB about a specific component (Q&A agent, grounded).

**Query param:** `q` — the question

**Response:**
```json
{
  "question": "How do I connect the HC-SR04 to an Arduino?",
  "answer": "Connect VCC to 5V, GND to GND, TRIG to digital pin 9, ECHO to digital pin 10...",
  "sources": [
    { "manual_title": "HC-SR04 Datasheet", "page": 3, "chunk_type": "wiring_guide" }
  ],
  "confidence": 0.95
}
```

---

## 6. Order API (`/orders`)

### `POST /orders`
Place a new order. Returns immediately with `202 Accepted`.

**Headers:** `Idempotency-Key: <client-generated-uuid>` (recommended)

**Request:**
```json
{
  "customer": {
    "name": "Nguyen Van A",
    "email": "customer@example.com",
    "phone": "0901234567"
  },
  "shipping_address": {
    "line1": "123 Nguyen Hue",
    "ward": "Ben Nghe",
    "district": "Quan 1",
    "province": "Ho Chi Minh City",
    "country": "VN"
  },
  "items": [
    { "sku": "ESP32-DEVKIT-V1", "quantity": 2 },
    { "sku": "HC-SR04", "quantity": 3 }
  ],
  "notes": "Please include datasheet printouts"
}
```

**Response `202`:**
```json
{
  "success": true,
  "data": {
    "order_id": "ord_uuid",
    "payment_code": "PAY-A3K9",
    "status": "pending_payment",
    "total_vnd": 445000,
    "message": "Order received. Check your email for payment instructions."
  }
}
```

**Error codes:**
- `INSUFFICIENT_STOCK` — one or more items out of stock
- `COMPONENT_NOT_FOUND` — invalid SKU
- `COMPONENT_INACTIVE` — component no longer sold
- `DUPLICATE_ORDER` — same Idempotency-Key already processed

---

### `GET /orders/:order_id`
Public order tracking. No auth required — order_id is the access token.

**Response:**
```json
{
  "order_id": "uuid",
  "payment_code": "PAY-A3K9",
  "status": "preparing",
  "status_label": "Đang chuẩn bị hàng",
  "created_at": "2025-01-15T10:00:00Z",
  "timeline": [
    { "status": "pending_payment", "at": "2025-01-15T10:00:00Z" },
    { "status": "payment_confirmed", "at": "2025-01-15T11:30:00Z" },
    { "status": "preparing", "at": "2025-01-15T11:32:00Z" }
  ],
  "items": [
    { "name": "ESP32 DevKit V1", "quantity": 2, "unit_price_vnd": 185000 }
  ],
  "total_vnd": 445000,
  "shipping": {
    "provider": null,
    "tracking_number": null
  }
}
```

---

### `GET /orders/:order_id/payment`
Get payment details + VietQR data.

**Response:**
```json
{
  "payment_code": "PAY-A3K9",
  "amount_vnd": 445000,
  "bank": {
    "name": "MB Bank",
    "account_number": "1234567890",
    "account_name": "CONG TY ELECTROMART",
    "bin": "970422"
  },
  "transfer_note": "PAY-A3K9",
  "qr_image_url": "https://api.electromart.vn/api/v1/orders/uuid/payment/qr",
  "qr_data_url": "data:image/png;base64,...",  // inline for email embedding
  "expires_at": null   // no expiry — human-confirmed payment
}
```

---

### `GET /orders/:order_id/payment/qr`
Returns QR PNG image directly (for display or email embedding).

`Content-Type: image/png`

---

## 7. Code Service API (`/code-service`)

### `POST /code-service/requests`
Submit a code service request (firmware/embedded code).

**Request:**
```json
{
  "customer_email": "maker@example.com",
  "customer_github": "nguyenvana",
  "project_slug": "arduino-obstacle-avoidance-car",
  "custom_description": "I want the car to also avoid stairs using the ultrasonic sensor pointing down",
  "components": ["ARD-UNO-R3", "HC-SR04", "L298N-MOD"],
  "budget_vnd": 500000
}
```

**Response `202`:**
```json
{
  "request_id": "csr_uuid",
  "status": "scoping",
  "message": "Our AI engineer is reviewing your request. You'll receive email updates."
}
```

---

### `GET /code-service/requests/:request_id`
Track code service progress.

```json
{
  "request_id": "csr_uuid",
  "status": "delivered",
  "github_repo_url": "https://github.com/electromart-code/nguyenvana-obstacle-car",
  "wokwi_simulation_url": "https://wokwi.com/projects/...",
  "delivered_at": "2025-01-16T09:00:00Z"
}
```

---

### `POST /code-service/requests/:request_id/issues`
Customer reports a deployment issue.

```json
{
  "description": "Getting compilation error: 'NewPing' not found",
  "error_log": "sketch.ino:3:10: fatal error: NewPing.h: No such file",
  "board_type": "Arduino UNO R3",
  "ide_version": "Arduino IDE 2.3.1"
}
```

---

## 8. Admin API (`/admin`) — Auth Required

### Auth
```
POST /admin/auth/login        { username, password } → { access_token, expires_in }
POST /admin/auth/refresh      { refresh_token } → { access_token }
POST /admin/auth/logout
```

### Orders
```
GET    /admin/orders                    List all orders (filterable by status, date)
GET    /admin/orders/:id                Full order detail
PATCH  /admin/orders/:id/status         { status: 'preparing' | 'shipped' | 'delivered' | 'cancelled' }
PATCH  /admin/orders/:id/payment        { confirmed: true, notes: "..." }
POST   /admin/orders/:id/shipping       { provider: 'GHTK', tracking_number: 'GHN123' }
```

### Inventory
```
GET    /admin/inventory                 Current stock levels, low-stock alerts
GET    /admin/inventory/:sku/history    Stock movement history for a component
POST   /admin/inventory/restock         Upload Excel file (multipart/form-data)
GET    /admin/inventory/restock/:import_id  Import job status
PATCH  /admin/inventory/:sku/adjust     Manual stock adjustment { delta, reason }
```

### Catalog
```
GET    /admin/components                List all (including inactive)
POST   /admin/components                Create new component
PUT    /admin/components/:sku           Full update
PATCH  /admin/components/:sku          Partial update (price, stock threshold, active)
DELETE /admin/components/:sku          Soft delete (set inactive)
POST   /admin/components/:sku/images   Upload image(s)
```

### Manuals / KB
```
POST   /admin/manuals                  Upload PDF + trigger ingestion agent
GET    /admin/manuals                  List manuals with ingestion status
GET    /admin/manuals/:id              Manual detail + extracted chunks
DELETE /admin/manuals/:id/chunks/:chunk_id  Remove bad extraction
POST   /admin/kb/chunks                Manual KB entry (bypass PDF)
```

### Code Service
```
GET    /admin/code-requests            All code service requests
GET    /admin/code-requests/:id        Detail + conversation history
PATCH  /admin/code-requests/:id/status Manually advance/override status
```

### Reports
```
GET    /admin/reports/daily            List daily reports
GET    /admin/reports/daily/:date      Specific date report (YYYY-MM-DD)
POST   /admin/reports/generate         Trigger manual report generation
GET    /admin/reports/export           Download CSV for date range
```

### Admin Users (superadmin only)
```
GET    /admin/users
POST   /admin/users                    Create staff account
PATCH  /admin/users/:id/role
PATCH  /admin/users/:id/deactivate
```

---

## 9. Internal / Worker API (`/internal`) — Service Key Auth

These endpoints are called by background workers only, never exposed to internet.

```
POST /internal/agent/ingest-manual     { manual_id } — trigger PDF ingestion
POST /internal/agent/run-code-gen      { code_request_id } — trigger code generation
POST /internal/agent/fix-issue         { issue_id } — trigger issue fixer
POST /internal/reports/daily           { date } — generate daily report
POST /internal/email/send              { template, recipient, data }
POST /internal/inventory/check-alerts  — check all low stock thresholds
```

---

## 10. Rate Limits

| Endpoint group | Limit | Window |
|---|---|---|
| `GET /shop/*` | 200 req | 1 minute |
| `POST /orders` | 5 req | 1 minute per IP |
| `POST /agent/chat` | 20 req | 1 minute per session |
| `POST /agent/chat` | 100 req | 1 hour per IP |
| `GET /orders/:id` | 60 req | 1 minute |
| `POST /admin/*` (writes) | 60 req | 1 minute per user |

Rate limit response: `429 Too Many Requests` with `Retry-After` header.

---

## 11. Webhooks (Future)

Design reserved but not implemented in v1. When a payment gateway is integrated, these will fire:

```
POST {customer_webhook_url}
{
  "event": "order.payment_confirmed",
  "order_id": "uuid",
  "payment_code": "PAY-A3K9",
  "timestamp": "2025-01-15T11:30:00Z",
  "signature": "sha256=..."
}
```

---

*Next: [04_AGENT_DESIGN.md](./04_AGENT_DESIGN.md)*
