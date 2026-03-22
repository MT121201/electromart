"""
Module: shared.models.component
Purpose: SQLAlchemy models for the Component domain (catalog, specs, images)
Part of: shared
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    ARRAY,
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from shared.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Category(Base, UUIDPrimaryKeyMixin):
    """
    Product categories with optional parent for hierarchical structure.
    e.g. Microcontrollers > Arduino Compatible
    """
    __tablename__ = "categories"

    slug: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("categories.id"), nullable=True
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    parent: Mapped["Category | None"] = relationship("Category", remote_side="Category.id", back_populates="children")
    children: Mapped[list["Category"]] = relationship("Category", back_populates="parent")
    components: Mapped[list["Component"]] = relationship("Component", back_populates="category")

    __table_args__ = (
        Index("idx_categories_parent", "parent_id"),
    )


class Component(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Core product entity. Every sellable item is a Component.
    Price stored as integer VND (no decimals — Vietnamese Dong has no subdivisions).
    """
    __tablename__ = "components"

    sku: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    short_desc: Mapped[str | None] = mapped_column(Text, nullable=True)
    long_desc: Mapped[str | None] = mapped_column(Text, nullable=True)
    category_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("categories.id"), nullable=False
    )
    brand: Mapped[str | None] = mapped_column(Text, nullable=True)
    unit_price_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    stock_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    low_stock_threshold: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    weight_grams: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tags: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list)

    # Relationships
    category: Mapped["Category"] = relationship("Category", back_populates="components")
    specs: Mapped[list["ComponentSpec"]] = relationship(
        "ComponentSpec", back_populates="component", cascade="all, delete-orphan"
    )
    images: Mapped[list["ComponentImage"]] = relationship(
        "ComponentImage", back_populates="component", cascade="all, delete-orphan"
    )
    kb_chunks: Mapped[list["KBChunk"]] = relationship("KBChunk", back_populates="component")
    order_items: Mapped[list["OrderItem"]] = relationship("OrderItem", back_populates="component")
    inventory_events: Mapped[list["InventoryEvent"]] = relationship(
        "InventoryEvent", back_populates="component"
    )

    __table_args__ = (
        Index("idx_components_category", "category_id"),
        Index("idx_components_sku", "sku"),
        Index("idx_components_active", "is_active", postgresql_where="is_active = TRUE"),
    )


class ComponentSpec(Base, UUIDPrimaryKeyMixin):
    """
    Flexible key-value spec table — avoids ALTER TABLE for new component types.
    e.g. operating_voltage=3.3V-5V, interface=I2C/SPI
    """
    __tablename__ = "component_specs"

    component_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("components.id", ondelete="CASCADE"), nullable=False
    )
    spec_key: Mapped[str] = mapped_column(Text, nullable=False)
    spec_value: Mapped[str] = mapped_column(Text, nullable=False)
    unit: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    component: Mapped["Component"] = relationship("Component", back_populates="specs")

    __table_args__ = (
        Index("idx_component_specs_component", "component_id"),
        Index("idx_component_specs_key", "component_id", "spec_key", unique=True),
    )


class ComponentImage(Base, UUIDPrimaryKeyMixin):
    """
    Component product images. Actual files stored in MinIO.
    storage_key format: 'components/{component_id}/img-001.webp'
    """
    __tablename__ = "component_images"

    component_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("components.id", ondelete="CASCADE"), nullable=False
    )
    storage_key: Mapped[str] = mapped_column(Text, nullable=False)
    alt_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    component: Mapped["Component"] = relationship("Component", back_populates="images")

    __table_args__ = (
        Index("idx_component_images_component", "component_id"),
    )


# Import forward references after all models defined
from shared.models.knowledge import KBChunk  # noqa: E402
from shared.models.order import OrderItem, InventoryEvent  # noqa: E402
