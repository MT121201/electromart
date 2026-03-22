# ElectroMart — Database Design
> Version 1.0 | Engine: PostgreSQL 16 + pgvector extension
> All timestamps in UTC. Application layer converts to ICT (UTC+7) for display.

---

## 1. Schema Overview

```
┌─────────────────────────────────────────────────────────────┐
│  COMPONENT DOMAIN          │  KNOWLEDGE DOMAIN              │
│                            │                                │
│  categories                │  manuals                       │
│  components ──────────────►│  kb_chunks ──► vector_embeddings│
│  component_specs           │  projects                      │
│  component_images          │  project_components            │
│                            │  project_kb_chunks             │
├────────────────────────────┴────────────────────────────────┤
│  ORDER DOMAIN                                               │
│                                                             │
│  orders ──► order_items                                     │
│  payment_records                                            │
│  code_service_requests                                      │
├─────────────────────────────────────────────────────────────┤
│  ADMIN / OPERATIONS DOMAIN                                  │
│                                                             │
│  admin_users                                                │
│  inventory_events                                           │
│  restock_imports                                            │
│  daily_reports                                              │
│  agent_logs                                                 │
└─────────────────────────────────────────────────────────────┘
```

---

## 2. Component Domain

### `categories`
```sql
CREATE TABLE categories (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slug        TEXT NOT NULL UNIQUE,           -- 'microcontrollers', 'sensors'
    name        TEXT NOT NULL,                  -- 'Microcontrollers'
    parent_id   UUID REFERENCES categories(id), -- nullable, for sub-categories
    sort_order  INT NOT NULL DEFAULT 0,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_categories_parent ON categories(parent_id);
```

### `components`
```sql
CREATE TABLE components (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    sku              TEXT NOT NULL UNIQUE,           -- 'ARD-UNO-R3', 'ESP32-DEVKIT-V1'
    name             TEXT NOT NULL,
    short_desc       TEXT,
    long_desc        TEXT,
    category_id      UUID NOT NULL REFERENCES categories(id),
    brand            TEXT,
    unit_price_vnd   BIGINT NOT NULL,                -- stored as integer VND (no decimals)
    stock_qty        INT NOT NULL DEFAULT 0,
    low_stock_threshold INT NOT NULL DEFAULT 5,
    is_active        BOOLEAN NOT NULL DEFAULT TRUE,
    weight_grams     INT,                            -- for shipping calculation
    tags             TEXT[] DEFAULT '{}',            -- searchable tags
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_components_category ON components(category_id);
CREATE INDEX idx_components_sku ON components(sku);
CREATE INDEX idx_components_tags ON components USING GIN(tags);
CREATE INDEX idx_components_active ON components(is_active) WHERE is_active = TRUE;

-- Full-text search index
CREATE INDEX idx_components_fts ON components
    USING GIN(to_tsvector('english', name || ' ' || COALESCE(short_desc,'') || ' ' || COALESCE(brand,'')));
```

### `component_specs`
Key-value specs (voltage, interface, pins, etc.) — flexible, avoids ALTER TABLE for new component types.
```sql
CREATE TABLE component_specs (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    component_id  UUID NOT NULL REFERENCES components(id) ON DELETE CASCADE,
    spec_key      TEXT NOT NULL,    -- 'operating_voltage', 'interface', 'gpio_pins'
    spec_value    TEXT NOT NULL,    -- '3.3V-5V', 'I2C/SPI', '30'
    unit          TEXT,             -- 'V', 'MHz', 'pins' — optional
    sort_order    INT DEFAULT 0
);

CREATE INDEX idx_component_specs_component ON component_specs(component_id);
CREATE UNIQUE INDEX idx_component_specs_key ON component_specs(component_id, spec_key);
```

### `component_images`
```sql
CREATE TABLE component_images (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    component_id  UUID NOT NULL REFERENCES components(id) ON DELETE CASCADE,
    storage_key   TEXT NOT NULL,    -- MinIO object key: 'components/{id}/img-001.webp'
    alt_text      TEXT,
    is_primary    BOOLEAN NOT NULL DEFAULT FALSE,
    sort_order    INT NOT NULL DEFAULT 0
);

CREATE INDEX idx_component_images_component ON component_images(component_id);
```

---

## 3. Knowledge Domain

### `manuals`
Stores metadata about PDF files. The actual file lives in MinIO.
```sql
CREATE TABLE manuals (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    component_id    UUID REFERENCES components(id),  -- nullable: some manuals are generic
    title           TEXT NOT NULL,
    storage_key     TEXT NOT NULL UNIQUE,   -- MinIO key: 'manuals/{id}/filename.pdf'
    file_size_bytes BIGINT,
    page_count      INT,
    ingestion_status TEXT NOT NULL DEFAULT 'pending'
                     CHECK (ingestion_status IN ('pending','processing','done','failed')),
    ingestion_error TEXT,
    ingested_at     TIMESTAMPTZ,
    uploaded_by     UUID REFERENCES admin_users(id),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_manuals_component ON manuals(component_id);
CREATE INDEX idx_manuals_status ON manuals(ingestion_status);
```

### `kb_chunks`
Structured knowledge extracted from manuals by the Ingestion Agent.
```sql
CREATE TABLE kb_chunks (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    manual_id       UUID REFERENCES manuals(id) ON DELETE SET NULL,
    component_id    UUID REFERENCES components(id),
    chunk_type      TEXT NOT NULL
                    CHECK (chunk_type IN (
                        'overview',         -- what this component does
                        'wiring_guide',     -- how to connect it
                        'code_example',     -- sample code snippet
                        'config_guide',     -- software/firmware config
                        'troubleshooting',  -- common errors + fixes
                        'spec_table',       -- technical specs
                        'safety_note'       -- warnings
                    )),
    title           TEXT,               -- e.g., "Connecting HC-SR04 to Arduino UNO"
    content         TEXT NOT NULL,      -- extracted text content
    source_page     INT,                -- original PDF page number
    language        TEXT DEFAULT 'en',
    confidence      FLOAT,              -- agent extraction confidence 0-1
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_kb_chunks_component ON kb_chunks(component_id);
CREATE INDEX idx_kb_chunks_type ON kb_chunks(chunk_type);
CREATE INDEX idx_kb_chunks_manual ON kb_chunks(manual_id);
```

### `vector_embeddings`
pgvector table — 1536 dimensions (OpenAI/Claude compatible embeddings).
```sql
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE vector_embeddings (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    -- Source reference (one of these is non-null)
    kb_chunk_id     UUID REFERENCES kb_chunks(id) ON DELETE CASCADE,
    project_id      UUID REFERENCES projects(id) ON DELETE CASCADE,
    -- The embedding
    embedding       vector(1536) NOT NULL,
    -- Denormalized for fast filtering without joins
    component_id    UUID,
    chunk_type      TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- IVFFlat index for approximate nearest neighbor search
-- lists = sqrt(row_count), tune after 10k+ rows
CREATE INDEX idx_vector_embeddings_ivfflat
    ON vector_embeddings
    USING ivfflat (embedding vector_cosine_ops)
    WITH (lists = 100);

CREATE INDEX idx_vector_embeddings_component ON vector_embeddings(component_id);
```

### `projects`
Project blueprints in the KB — either pre-loaded by team or learned from customer interactions.
```sql
CREATE TABLE projects (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slug            TEXT NOT NULL UNIQUE,       -- 'arduino-self-driving-car'
    name            TEXT NOT NULL,              -- 'Arduino Self-Driving Car'
    description     TEXT NOT NULL,
    difficulty      TEXT NOT NULL
                    CHECK (difficulty IN ('beginner','intermediate','advanced','expert')),
    estimated_budget_vnd BIGINT,
    tags            TEXT[] DEFAULT '{}',
    source          TEXT NOT NULL DEFAULT 'internal'
                    CHECK (source IN ('internal','web_discovered','customer_requested')),
    status          TEXT NOT NULL DEFAULT 'draft'
                    CHECK (status IN ('draft','published','archived')),
    raw_web_data    JSONB,       -- cached web search results used to build this project
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_projects_tags ON projects USING GIN(tags);
CREATE INDEX idx_projects_status ON projects(status) WHERE status = 'published';
```

### `project_components`
Which components are needed for a project (bill of materials).
```sql
CREATE TABLE project_components (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    component_id    UUID NOT NULL REFERENCES components(id),
    quantity        INT NOT NULL DEFAULT 1,
    role            TEXT,               -- 'main controller', 'distance sensor', 'motor driver'
    is_required     BOOLEAN NOT NULL DEFAULT TRUE,  -- FALSE = optional upgrade
    notes           TEXT,               -- 'can substitute with ESP32'
    sort_order      INT NOT NULL DEFAULT 0
);

CREATE UNIQUE INDEX idx_project_components_unique ON project_components(project_id, component_id);
```

---

## 4. Order Domain

### `orders`
```sql
CREATE TABLE orders (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    -- Customer info (no account needed)
    customer_name       TEXT NOT NULL,
    customer_email      TEXT NOT NULL,
    customer_phone      TEXT,
    shipping_address    JSONB NOT NULL,
    -- {line1, line2, ward, district, province, country}

    -- Order state machine
    status              TEXT NOT NULL DEFAULT 'pending_payment'
                        CHECK (status IN (
                            'pending_payment',  -- awaiting bank transfer
                            'payment_confirmed',-- admin marked paid
                            'preparing',        -- picking & packing
                            'shipped',          -- dispatched
                            'delivered',        -- confirmed received
                            'cancelled'         -- cancelled (refund if paid)
                        )),

    -- Payment
    payment_code        TEXT NOT NULL UNIQUE,   -- short human-readable: 'PAY-A3K9'
    total_vnd           BIGINT NOT NULL,
    payment_confirmed_at TIMESTAMPTZ,
    payment_confirmed_by UUID REFERENCES admin_users(id),

    -- Shipping
    shipping_provider   TEXT,
    tracking_number     TEXT,
    shipped_at          TIMESTAMPTZ,
    delivered_at        TIMESTAMPTZ,

    -- Metadata
    notes               TEXT,               -- customer notes
    admin_notes         TEXT,               -- internal notes
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_orders_email ON orders(customer_email);
CREATE INDEX idx_orders_status ON orders(status);
CREATE INDEX idx_orders_payment_code ON orders(payment_code);
CREATE INDEX idx_orders_created_at ON orders(created_at DESC);
```

### `order_items`
```sql
CREATE TABLE order_items (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    order_id        UUID NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    component_id    UUID NOT NULL REFERENCES components(id),
    -- Snapshot at time of order (prices change, stock changes)
    sku_snapshot    TEXT NOT NULL,
    name_snapshot   TEXT NOT NULL,
    unit_price_vnd  BIGINT NOT NULL,
    quantity        INT NOT NULL,
    subtotal_vnd    BIGINT NOT NULL,    -- unit_price * quantity
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_order_items_order ON order_items(order_id);
CREATE INDEX idx_order_items_component ON order_items(component_id);
```

### `payment_records`
Immutable audit log of every payment event.
```sql
CREATE TABLE payment_records (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    order_id        UUID NOT NULL REFERENCES orders(id),
    event_type      TEXT NOT NULL
                    CHECK (event_type IN (
                        'qr_generated',
                        'payment_received',     -- admin manually confirms
                        'payment_rejected',
                        'refund_initiated',
                        'refund_completed'
                    )),
    amount_vnd      BIGINT,
    vietqr_ref      TEXT,       -- VietQR transaction reference if available
    performed_by    UUID REFERENCES admin_users(id),  -- null = system
    notes           TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_payment_records_order ON payment_records(order_id);
```

### `code_service_requests`
For customers who order custom embedded code.
```sql
CREATE TABLE code_service_requests (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    order_id            UUID REFERENCES orders(id),     -- nullable: can be standalone
    customer_email      TEXT NOT NULL,
    customer_github     TEXT,       -- GitHub username or email for repo access
    project_id          UUID REFERENCES projects(id),
    custom_description  TEXT NOT NULL,      -- what the customer wants
    budget_vnd          BIGINT,

    -- Code service lifecycle
    status              TEXT NOT NULL DEFAULT 'scoping'
                        CHECK (status IN (
                            'scoping',          -- gathering requirements
                            'simulation',       -- running Wokwi sandbox
                            'review',           -- human engineer reviewing
                            'coding',           -- agent writing code
                            'testing',          -- agent testing
                            'delivered',        -- pushed to GitHub
                            'issue_open',       -- customer reported bug
                            'issue_fixing',     -- issue fixer agent working
                            'closed'
                        )),

    -- GitHub delivery
    github_repo_url     TEXT,
    github_repo_name    TEXT,

    -- Wokwi simulation
    wokwi_project_id    TEXT,
    wokwi_sim_result    JSONB,      -- simulation pass/fail, logs

    -- Agent working memory
    conversation_history JSONB DEFAULT '[]',    -- multi-turn agent messages
    generated_code_key  TEXT,   -- MinIO key for code backup

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

---

## 5. Admin / Operations Domain

### `admin_users`
Simple internal auth — no OAuth, no public-facing registration.
```sql
CREATE TABLE admin_users (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username        TEXT NOT NULL UNIQUE,
    email           TEXT NOT NULL UNIQUE,
    password_hash   TEXT NOT NULL,          -- bcrypt
    role            TEXT NOT NULL DEFAULT 'staff'
                    CHECK (role IN ('superadmin','manager','staff')),
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    last_login_at   TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

### `inventory_events`
Immutable log of all stock changes — essential for auditing.
```sql
CREATE TABLE inventory_events (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    component_id    UUID NOT NULL REFERENCES components(id),
    event_type      TEXT NOT NULL
                    CHECK (event_type IN (
                        'sale',             -- order placed
                        'restock',          -- Excel import
                        'manual_adjust',    -- admin correction
                        'reservation',      -- held for pending order
                        'reservation_release' -- order cancelled
                    )),
    quantity_delta  INT NOT NULL,           -- positive = in, negative = out
    quantity_before INT NOT NULL,
    quantity_after  INT NOT NULL,
    reference_id    UUID,                   -- order_id or restock_import_id
    performed_by    UUID REFERENCES admin_users(id),
    notes           TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_inventory_events_component ON inventory_events(component_id);
CREATE INDEX idx_inventory_events_created ON inventory_events(created_at DESC);
```

### `restock_imports`
Tracks each Excel file import.
```sql
CREATE TABLE restock_imports (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    storage_key     TEXT NOT NULL,          -- MinIO key for the Excel file
    imported_by     UUID NOT NULL REFERENCES admin_users(id),
    status          TEXT NOT NULL DEFAULT 'processing'
                    CHECK (status IN ('processing','done','failed','partial')),
    rows_total      INT,
    rows_success    INT DEFAULT 0,
    rows_failed     INT DEFAULT 0,
    error_log       JSONB DEFAULT '[]',     -- [{row: 5, sku: 'X', error: '...'}, ...]
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at    TIMESTAMPTZ
);
```

### `agent_logs`
Every agent invocation is logged for debugging, cost tracking, and audit.
```sql
CREATE TABLE agent_logs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_type      TEXT NOT NULL
                    CHECK (agent_type IN (
                        'qa', 'project_planner', 'manual_ingestion',
                        'code_gen', 'issue_fixer', 'report'
                    )),
    session_id      TEXT,               -- browser session or job ID
    input_summary   TEXT,               -- truncated input (no PII)
    output_summary  TEXT,               -- truncated output
    tools_used      TEXT[] DEFAULT '{}', -- ['vector_search', 'web_search']
    tokens_in       INT,
    tokens_out      INT,
    duration_ms     INT,
    success         BOOLEAN NOT NULL,
    error_message   TEXT,
    reference_id    UUID,               -- order_id, code_request_id, etc.
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_agent_logs_type ON agent_logs(agent_type);
CREATE INDEX idx_agent_logs_session ON agent_logs(session_id);
CREATE INDEX idx_agent_logs_created ON agent_logs(created_at DESC);
```

### `daily_reports`
Cached daily report snapshots generated by the Report Agent.
```sql
CREATE TABLE daily_reports (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    report_date     DATE NOT NULL UNIQUE,
    orders_count    INT NOT NULL DEFAULT 0,
    orders_total_vnd BIGINT NOT NULL DEFAULT 0,
    new_orders      INT NOT NULL DEFAULT 0,
    paid_orders     INT NOT NULL DEFAULT 0,
    shipped_orders  INT NOT NULL DEFAULT 0,
    code_requests   INT NOT NULL DEFAULT 0,
    low_stock_items JSONB DEFAULT '[]',     -- [{sku, name, qty}, ...]
    top_components  JSONB DEFAULT '[]',     -- [{sku, name, units_sold}, ...]
    agent_summary   TEXT,                   -- AI-generated narrative summary
    generated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_daily_reports_date ON daily_reports(report_date DESC);
```

---

## 6. Views & Computed Helpers

```sql
-- Live inventory view (current stock)
CREATE VIEW v_current_inventory AS
SELECT
    c.id,
    c.sku,
    c.name,
    c.stock_qty,
    c.low_stock_threshold,
    c.stock_qty <= c.low_stock_threshold AS is_low_stock,
    c.stock_qty = 0 AS is_out_of_stock,
    c.unit_price_vnd,
    c.is_active
FROM components c;

-- Order summary view
CREATE VIEW v_order_summary AS
SELECT
    o.id,
    o.payment_code,
    o.customer_name,
    o.customer_email,
    o.status,
    o.total_vnd,
    o.created_at,
    COUNT(oi.id) as item_count,
    SUM(oi.quantity) as total_units
FROM orders o
LEFT JOIN order_items oi ON oi.order_id = o.id
GROUP BY o.id;
```

---

## 7. Migration Strategy

1. Use **Alembic** (SQLAlchemy migrations) — version-controlled, reversible
2. Naming convention: `YYYYMMDD_HHMMSS_description.py`
3. Never edit a migration after it's run in any environment
4. Seed scripts separate from migrations (`scripts/seed_categories.py`, `scripts/seed_sample_components.py`)
5. pgvector index rebuilt offline when row count crosses 10k, 100k thresholds

---

## 8. Backup Policy

| What | How | Frequency | Retention |
|---|---|---|---|
| PostgreSQL full dump | `pg_dump` → MinIO | Daily 02:00 ICT | 30 days |
| PostgreSQL WAL | Continuous archiving | Real-time | 7 days |
| MinIO (PDFs, images) | Hetzner snapshot | Weekly | 4 snapshots |
| Redis | AOF persistence | Continuous | Flush on restart |

---

*Next: [03_API_DESIGN.md](./03_API_DESIGN.md)*
