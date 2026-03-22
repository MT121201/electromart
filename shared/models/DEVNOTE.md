# DEVNOTE — shared/models
> Last updated: 2025-03-22 by Claude Code
> Update this file every time you create, modify, or delete a file in this directory.

## File Map

### base.py
**Purpose:** Shared declarative base and common mixins
**Key Functions/Classes:**
| Name | Signature | Does |
|---|---|---|
| `Base` | DeclarativeBase | All SQLAlchemy models inherit from this |
| `TimestampMixin` | mixin | Adds `created_at` + `updated_at` auto-columns |
| `UUIDPrimaryKeyMixin` | mixin | Adds UUID PK with `gen_random_uuid()` server default |
**Used by:** All model files
**Status:** ✅ Active

---

### component.py
**Purpose:** Component domain — catalog, specs, images
**Key Functions/Classes:**
| Name | Signature | Does |
|---|---|---|
| `Category` | ORM model | Hierarchical categories (slug, parent_id self-ref) |
| `Component` | ORM model | Core product — SKU, VND price (integer), stock, FTS index, GIN tags index |
| `ComponentSpec` | ORM model | Flexible KV specs (unique on component_id+spec_key) |
| `ComponentImage` | ORM model | Product images — storage_key → MinIO |
**Used by:** shop service, admin service, agents
**Status:** ✅ Active

---

### knowledge.py
**Purpose:** Knowledge Base domain — manuals, KB chunks, vector embeddings, projects
**Key Functions/Classes:**
| Name | Signature | Does |
|---|---|---|
| `Manual` | ORM model | PDF metadata + ingestion status lifecycle |
| `KBChunk` | ORM model | Typed knowledge chunk (7 chunk types, confidence score) |
| `VectorEmbedding` | ORM model | pgvector 1536-dim embedding with IVFFlat index |
| `Project` | ORM model | Project blueprints with BOM, difficulty, tags |
| `ProjectComponent` | ORM model | BOM join table (project ↔ component + quantity + role) |
**Used by:** ingestion_worker, agents (Q&A, project_planner), shop service
**Depends on:** pgvector extension must be installed
**Status:** ✅ Active

---

### order.py
**Purpose:** Order domain — orders, items, payments, inventory events, code service requests
**Key Functions/Classes:**
| Name | Signature | Does |
|---|---|---|
| `Order` | ORM model | Core order — state machine (6 statuses), PAY-XXXX payment code |
| `OrderItem` | ORM model | Snapshotted line item (price + name frozen at order time) |
| `PaymentRecord` | ORM model | Immutable payment event audit log |
| `InventoryEvent` | ORM model | Immutable stock movement log (delta + before/after) |
| `CodeServiceRequest` | ORM model | Custom firmware request lifecycle + JSONB conversation history |
**Used by:** orders service, admin service, workers
**Status:** ✅ Active

---

### admin.py
**Purpose:** Admin/Operations domain — users, imports, agent logs, reports
**Key Functions/Classes:**
| Name | Signature | Does |
|---|---|---|
| `AdminUser` | ORM model | Staff accounts with bcrypt password + role |
| `RestockImport` | ORM model | Excel import job tracker with row-level error log |
| `AgentLog` | ORM model | Every Claude API call — type, tokens, duration, success |
| `DailyReport` | ORM model | Daily business snapshot with AI narrative |
**Used by:** admin service, report_worker, agent orchestrator
**Status:** ✅ Active

---

### __init__.py
**Purpose:** Re-exports all models for Alembic autogenerate and service imports
**Used by:** `alembic/env.py`, any service that needs to import models
**Status:** ✅ Active
