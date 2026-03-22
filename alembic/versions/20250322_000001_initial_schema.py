"""initial schema

Revision ID: 20250322_000001
Revises:
Create Date: 2025-03-22 00:00:01.000000

Creates all tables from 02_DATABASE_DESIGN.md:
- Component domain: categories, components, component_specs, component_images
- Knowledge domain: manuals, kb_chunks, vector_embeddings, projects, project_components
- Order domain: orders, order_items, payment_records, code_service_requests, inventory_events
- Admin/Ops domain: admin_users, restock_imports, agent_logs, daily_reports
- Views: v_current_inventory, v_order_summary
"""

from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op

revision: str = "20250322_000001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── Extensions ────────────────────────────────────────────────────────────
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_stat_statements")

    # ── Admin Users (referenced by other tables) ───────────────────────────────
    op.create_table(
        "admin_users",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("username", sa.Text(), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False, server_default="staff"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("username"),
        sa.UniqueConstraint("email"),
        sa.CheckConstraint("role IN ('superadmin','manager','staff')", name="ck_admin_user_role"),
    )

    # ── Categories ────────────────────────────────────────────────────────────
    op.create_table(
        "categories",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("slug", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("parent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["parent_id"], ["categories.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug"),
    )
    op.create_index("idx_categories_parent", "categories", ["parent_id"])

    # ── Components ────────────────────────────────────────────────────────────
    op.create_table(
        "components",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("sku", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("short_desc", sa.Text(), nullable=True),
        sa.Column("long_desc", sa.Text(), nullable=True),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("brand", sa.Text(), nullable=True),
        sa.Column("unit_price_vnd", sa.BigInteger(), nullable=False),
        sa.Column("stock_qty", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("low_stock_threshold", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("weight_grams", sa.Integer(), nullable=True),
        sa.Column("tags", postgresql.ARRAY(sa.Text()), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["category_id"], ["categories.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sku"),
    )
    op.create_index("idx_components_category", "components", ["category_id"])
    op.create_index("idx_components_sku", "components", ["sku"])
    op.create_index("idx_components_active", "components", ["is_active"],
                    postgresql_where=sa.text("is_active = TRUE"))
    op.execute("""
        CREATE INDEX idx_components_fts ON components
        USING GIN(to_tsvector('english', name || ' ' || COALESCE(short_desc,'') || ' ' || COALESCE(brand,'')))
    """)
    op.execute("""
        CREATE INDEX idx_components_tags ON components USING GIN(tags)
    """)

    # ── Component Specs ────────────────────────────────────────────────────────
    op.create_table(
        "component_specs",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("component_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("spec_key", sa.Text(), nullable=False),
        sa.Column("spec_value", sa.Text(), nullable=False),
        sa.Column("unit", sa.Text(), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(["component_id"], ["components.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_component_specs_component", "component_specs", ["component_id"])
    op.create_index("idx_component_specs_key", "component_specs", ["component_id", "spec_key"], unique=True)

    # ── Component Images ───────────────────────────────────────────────────────
    op.create_table(
        "component_images",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("component_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("storage_key", sa.Text(), nullable=False),
        sa.Column("alt_text", sa.Text(), nullable=True),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(["component_id"], ["components.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_component_images_component", "component_images", ["component_id"])

    # ── Manuals ────────────────────────────────────────────────────────────────
    op.create_table(
        "manuals",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("component_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("storage_key", sa.Text(), nullable=False),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=True),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("ingestion_status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column("ingestion_error", sa.Text(), nullable=True),
        sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("uploaded_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("ingestion_status IN ('pending','processing','done','failed')", name="ck_manual_ingestion_status"),
        sa.ForeignKeyConstraint(["component_id"], ["components.id"]),
        sa.ForeignKeyConstraint(["uploaded_by"], ["admin_users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("storage_key"),
    )
    op.create_index("idx_manuals_component", "manuals", ["component_id"])
    op.create_index("idx_manuals_status", "manuals", ["ingestion_status"])

    # ── KB Chunks ──────────────────────────────────────────────────────────────
    op.create_table(
        "kb_chunks",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("manual_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("component_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("chunk_type", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("source_page", sa.Integer(), nullable=True),
        sa.Column("language", sa.Text(), nullable=False, server_default="en"),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "chunk_type IN ('overview','wiring_guide','code_example','config_guide','troubleshooting','spec_table','safety_note')",
            name="ck_kb_chunk_type"
        ),
        sa.ForeignKeyConstraint(["component_id"], ["components.id"]),
        sa.ForeignKeyConstraint(["manual_id"], ["manuals.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_kb_chunks_component", "kb_chunks", ["component_id"])
    op.create_index("idx_kb_chunks_type", "kb_chunks", ["chunk_type"])
    op.create_index("idx_kb_chunks_manual", "kb_chunks", ["manual_id"])

    # ── Vector Embeddings (pgvector) ───────────────────────────────────────────
    op.create_table(
        "vector_embeddings",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("kb_chunk_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("embedding", sa.Text(), nullable=False),  # replaced by vector(1536) below
        sa.Column("component_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("chunk_type", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    # Replace Text with actual vector type and add IVFFlat index
    op.execute("ALTER TABLE vector_embeddings ALTER COLUMN embedding TYPE vector(1536) USING embedding::vector(1536)")
    op.create_index("idx_vector_embeddings_component", "vector_embeddings", ["component_id"])
    # IVFFlat index (tune lists after 10k rows)
    op.execute("""
        CREATE INDEX idx_vector_embeddings_ivfflat
        ON vector_embeddings
        USING ivfflat (embedding vector_cosine_ops)
        WITH (lists = 100)
    """)

    # ── Projects ───────────────────────────────────────────────────────────────
    op.create_table(
        "projects",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("slug", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("difficulty", sa.Text(), nullable=False),
        sa.Column("estimated_budget_vnd", sa.BigInteger(), nullable=True),
        sa.Column("tags", postgresql.ARRAY(sa.Text()), nullable=False, server_default="{}"),
        sa.Column("source", sa.Text(), nullable=False, server_default="internal"),
        sa.Column("status", sa.Text(), nullable=False, server_default="draft"),
        sa.Column("raw_web_data", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("difficulty IN ('beginner','intermediate','advanced','expert')", name="ck_project_difficulty"),
        sa.CheckConstraint("source IN ('internal','web_discovered','customer_requested')", name="ck_project_source"),
        sa.CheckConstraint("status IN ('draft','published','archived')", name="ck_project_status"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug"),
    )
    op.create_index("idx_projects_status", "projects", ["status"],
                    postgresql_where=sa.text("status = 'published'"))
    op.execute("CREATE INDEX idx_projects_tags ON projects USING GIN(tags)")

    # Add FK now that projects table exists
    op.create_foreign_key(None, "vector_embeddings", "projects", ["project_id"], ["id"], ondelete="CASCADE")
    op.create_foreign_key(None, "vector_embeddings", "kb_chunks", ["kb_chunk_id"], ["id"], ondelete="CASCADE")

    # ── Project Components ─────────────────────────────────────────────────────
    op.create_table(
        "project_components",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("component_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("role", sa.Text(), nullable=True),
        sa.Column("is_required", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(["component_id"], ["components.id"]),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_project_components_unique", "project_components",
                    ["project_id", "component_id"], unique=True)

    # ── Orders ─────────────────────────────────────────────────────────────────
    op.create_table(
        "orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("customer_name", sa.Text(), nullable=False),
        sa.Column("customer_email", sa.Text(), nullable=False),
        sa.Column("customer_phone", sa.Text(), nullable=True),
        sa.Column("shipping_address", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending_payment"),
        sa.Column("payment_code", sa.Text(), nullable=False),
        sa.Column("total_vnd", sa.BigInteger(), nullable=False),
        sa.Column("payment_confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("payment_confirmed_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("shipping_provider", sa.Text(), nullable=True),
        sa.Column("tracking_number", sa.Text(), nullable=True),
        sa.Column("shipped_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("admin_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending_payment','payment_confirmed','preparing','shipped','delivered','cancelled')",
            name="ck_order_status"
        ),
        sa.ForeignKeyConstraint(["payment_confirmed_by"], ["admin_users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("payment_code"),
    )
    op.create_index("idx_orders_email", "orders", ["customer_email"])
    op.create_index("idx_orders_status", "orders", ["status"])
    op.create_index("idx_orders_payment_code", "orders", ["payment_code"])
    op.create_index("idx_orders_created_at", "orders", ["created_at"])

    # ── Order Items ────────────────────────────────────────────────────────────
    op.create_table(
        "order_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("component_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sku_snapshot", sa.Text(), nullable=False),
        sa.Column("name_snapshot", sa.Text(), nullable=False),
        sa.Column("unit_price_vnd", sa.BigInteger(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("subtotal_vnd", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["component_id"], ["components.id"]),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_order_items_order", "order_items", ["order_id"])
    op.create_index("idx_order_items_component", "order_items", ["component_id"])

    # ── Payment Records ────────────────────────────────────────────────────────
    op.create_table(
        "payment_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("amount_vnd", sa.BigInteger(), nullable=True),
        sa.Column("vietqr_ref", sa.Text(), nullable=True),
        sa.Column("performed_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "event_type IN ('qr_generated','payment_received','payment_rejected','refund_initiated','refund_completed')",
            name="ck_payment_event_type"
        ),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"]),
        sa.ForeignKeyConstraint(["performed_by"], ["admin_users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_payment_records_order", "payment_records", ["order_id"])

    # ── Inventory Events ───────────────────────────────────────────────────────
    op.create_table(
        "inventory_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("component_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("quantity_delta", sa.Integer(), nullable=False),
        sa.Column("quantity_before", sa.Integer(), nullable=False),
        sa.Column("quantity_after", sa.Integer(), nullable=False),
        sa.Column("reference_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("performed_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "event_type IN ('sale','restock','manual_adjust','reservation','reservation_release')",
            name="ck_inventory_event_type"
        ),
        sa.ForeignKeyConstraint(["component_id"], ["components.id"]),
        sa.ForeignKeyConstraint(["performed_by"], ["admin_users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_inventory_events_component", "inventory_events", ["component_id"])
    op.create_index("idx_inventory_events_created", "inventory_events", ["created_at"])

    # ── Code Service Requests ──────────────────────────────────────────────────
    op.create_table(
        "code_service_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("customer_email", sa.Text(), nullable=False),
        sa.Column("customer_github", sa.Text(), nullable=True),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("custom_description", sa.Text(), nullable=False),
        sa.Column("budget_vnd", sa.BigInteger(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="scoping"),
        sa.Column("github_repo_url", sa.Text(), nullable=True),
        sa.Column("github_repo_name", sa.Text(), nullable=True),
        sa.Column("wokwi_project_id", sa.Text(), nullable=True),
        sa.Column("wokwi_sim_result", postgresql.JSONB(), nullable=True),
        sa.Column("conversation_history", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("generated_code_key", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('scoping','simulation','review','coding','testing','delivered','issue_open','issue_fixing','closed')",
            name="ck_code_request_status"
        ),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"]),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("id"),
    )

    # ── Restock Imports ────────────────────────────────────────────────────────
    op.create_table(
        "restock_imports",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("storage_key", sa.Text(), nullable=False),
        sa.Column("imported_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="processing"),
        sa.Column("rows_total", sa.Integer(), nullable=True),
        sa.Column("rows_success", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rows_failed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_log", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["imported_by"], ["admin_users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )

    # ── Agent Logs ─────────────────────────────────────────────────────────────
    op.create_table(
        "agent_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("agent_type", sa.Text(), nullable=False),
        sa.Column("session_id", sa.Text(), nullable=True),
        sa.Column("input_summary", sa.Text(), nullable=True),
        sa.Column("output_summary", sa.Text(), nullable=True),
        sa.Column("tools_used", postgresql.ARRAY(sa.Text()), nullable=False, server_default="{}"),
        sa.Column("tokens_in", sa.Integer(), nullable=True),
        sa.Column("tokens_out", sa.Integer(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("reference_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "agent_type IN ('qa','project_planner','manual_ingestion','code_gen','issue_fixer','report')",
            name="ck_agent_log_type"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_agent_logs_type", "agent_logs", ["agent_type"])
    op.create_index("idx_agent_logs_session", "agent_logs", ["session_id"])
    op.create_index("idx_agent_logs_created", "agent_logs", ["created_at"])

    # ── Daily Reports ──────────────────────────────────────────────────────────
    op.create_table(
        "daily_reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("report_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("orders_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("orders_total_vnd", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("new_orders", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("paid_orders", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("shipped_orders", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("code_requests", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("low_stock_items", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("top_components", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("agent_summary", sa.Text(), nullable=True),
        sa.Column("generated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("report_date"),
    )
    op.create_index("idx_daily_reports_date", "daily_reports", ["report_date"])

    # ── Views ──────────────────────────────────────────────────────────────────
    op.execute("""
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
        FROM components c
    """)

    op.execute("""
        CREATE VIEW v_order_summary AS
        SELECT
            o.id,
            o.payment_code,
            o.customer_name,
            o.customer_email,
            o.status,
            o.total_vnd,
            o.created_at,
            COUNT(oi.id) AS item_count,
            SUM(oi.quantity) AS total_units
        FROM orders o
        LEFT JOIN order_items oi ON oi.order_id = o.id
        GROUP BY o.id
    """)


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS v_order_summary")
    op.execute("DROP VIEW IF EXISTS v_current_inventory")
    op.drop_table("daily_reports")
    op.drop_table("agent_logs")
    op.drop_table("restock_imports")
    op.drop_table("code_service_requests")
    op.drop_table("inventory_events")
    op.drop_table("payment_records")
    op.drop_table("order_items")
    op.drop_table("orders")
    op.drop_table("project_components")
    op.drop_table("projects")
    op.drop_table("vector_embeddings")
    op.drop_table("kb_chunks")
    op.drop_table("manuals")
    op.drop_table("component_images")
    op.drop_table("component_specs")
    op.drop_table("components")
    op.drop_table("categories")
    op.drop_table("admin_users")
    op.execute("DROP EXTENSION IF EXISTS vector")
