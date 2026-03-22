"""
Module: shared.models.order
Purpose: SQLAlchemy models for the Order domain (orders, items, payments, code service)
Part of: shared
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from shared.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

ORDER_STATUSES = (
    "pending_payment",
    "payment_confirmed",
    "preparing",
    "shipped",
    "delivered",
    "cancelled",
)

PAYMENT_EVENT_TYPES = (
    "qr_generated",
    "payment_received",
    "payment_rejected",
    "refund_initiated",
    "refund_completed",
)

INVENTORY_EVENT_TYPES = (
    "sale",
    "restock",
    "manual_adjust",
    "reservation",
    "reservation_release",
)

CODE_REQUEST_STATUSES = (
    "scoping",
    "simulation",
    "review",
    "coding",
    "testing",
    "delivered",
    "issue_open",
    "issue_fixing",
    "closed",
)


class Order(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Core order entity. No customer account required — order_id is the access token.
    payment_code (PAY-XXXX) is what the customer puts in their bank transfer note.
    Status follows a one-way state machine: pending_payment → ... → delivered/cancelled.
    """
    __tablename__ = "orders"

    # Customer info — no account, just contact details for delivery
    customer_name: Mapped[str] = mapped_column(Text, nullable=False)
    customer_email: Mapped[str] = mapped_column(Text, nullable=False)
    customer_phone: Mapped[str | None] = mapped_column(Text, nullable=True)
    shipping_address: Mapped[dict] = mapped_column(JSONB, nullable=False)

    # State machine
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default="pending_payment", server_default="pending_payment"
    )

    # Payment
    payment_code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    total_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    payment_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    payment_confirmed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("admin_users.id"), nullable=True
    )

    # Shipping
    shipping_provider: Mapped[str | None] = mapped_column(Text, nullable=True)
    tracking_number: Mapped[str | None] = mapped_column(Text, nullable=True)
    shipped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Notes
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    admin_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Relationships
    items: Mapped[list["OrderItem"]] = relationship(
        "OrderItem", back_populates="order", cascade="all, delete-orphan"
    )
    payment_records: Mapped[list["PaymentRecord"]] = relationship(
        "PaymentRecord", back_populates="order"
    )

    __table_args__ = (
        CheckConstraint(f"status IN {ORDER_STATUSES}", name="ck_order_status"),
        Index("idx_orders_email", "customer_email"),
        Index("idx_orders_status", "status"),
        Index("idx_orders_payment_code", "payment_code"),
        Index("idx_orders_created_at", "created_at"),
    )


class OrderItem(Base, UUIDPrimaryKeyMixin):
    """
    Snapshot of what was ordered. Prices and names are snapshotted at order time
    because catalog prices and names can change after the order is placed.
    """
    __tablename__ = "order_items"

    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False
    )
    component_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("components.id"), nullable=False
    )
    # Snapshot at time of order
    sku_snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    name_snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    unit_price_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    subtotal_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    order: Mapped["Order"] = relationship("Order", back_populates="items")
    component: Mapped["Component"] = relationship("Component", back_populates="order_items")

    __table_args__ = (
        Index("idx_order_items_order", "order_id"),
        Index("idx_order_items_component", "component_id"),
    )


class PaymentRecord(Base, UUIDPrimaryKeyMixin):
    """Immutable audit log of every payment event on an order."""
    __tablename__ = "payment_records"

    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("orders.id"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    amount_vnd: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    vietqr_ref: Mapped[str | None] = mapped_column(Text, nullable=True)
    performed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("admin_users.id"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    order: Mapped["Order"] = relationship("Order", back_populates="payment_records")

    __table_args__ = (
        CheckConstraint(f"event_type IN {PAYMENT_EVENT_TYPES}", name="ck_payment_event_type"),
        Index("idx_payment_records_order", "order_id"),
    )


class InventoryEvent(Base, UUIDPrimaryKeyMixin):
    """
    Immutable log of all stock changes — essential for auditing and reconciliation.
    quantity_delta: positive = stock in, negative = stock out.
    """
    __tablename__ = "inventory_events"

    component_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("components.id"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    quantity_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_before: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_after: Mapped[int] = mapped_column(Integer, nullable=False)
    reference_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    performed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("admin_users.id"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    component: Mapped["Component"] = relationship("Component", back_populates="inventory_events")

    __table_args__ = (
        CheckConstraint(f"event_type IN {INVENTORY_EVENT_TYPES}", name="ck_inventory_event_type"),
        Index("idx_inventory_events_component", "component_id"),
        Index("idx_inventory_events_created", "created_at"),
    )


class CodeServiceRequest(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    A customer's request for custom embedded firmware.
    Lifecycle: scoping → simulation → review → coding → testing → delivered.
    Conversation history stored as JSONB (multi-turn agent memory).
    """
    __tablename__ = "code_service_requests"

    order_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("orders.id"), nullable=True
    )
    customer_email: Mapped[str] = mapped_column(Text, nullable=False)
    customer_github: Mapped[str | None] = mapped_column(Text, nullable=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id"), nullable=True
    )
    custom_description: Mapped[str] = mapped_column(Text, nullable=False)
    budget_vnd: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="scoping")

    # GitHub delivery
    github_repo_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    github_repo_name: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Wokwi simulation
    wokwi_project_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    wokwi_sim_result: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # Agent working memory
    conversation_history: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    generated_code_key: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        CheckConstraint(f"status IN {CODE_REQUEST_STATUSES}", name="ck_code_request_status"),
    )


# Avoid circular import
from shared.models.component import Component  # noqa: E402
from shared.models.knowledge import Project  # noqa: E402
