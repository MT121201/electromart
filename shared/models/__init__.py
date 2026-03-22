"""
Module: shared.models
Purpose: Export all SQLAlchemy models for Alembic autogenerate and service imports
Part of: shared
"""

from shared.models.base import Base
from shared.models.admin import AdminUser, AgentLog, DailyReport, RestockImport
from shared.models.component import Category, Component, ComponentImage, ComponentSpec
from shared.models.knowledge import KBChunk, Manual, Project, ProjectComponent, VectorEmbedding
from shared.models.order import (
    CodeServiceRequest,
    InventoryEvent,
    Order,
    OrderItem,
    PaymentRecord,
)

__all__ = [
    "Base",
    "AdminUser", "AgentLog", "DailyReport", "RestockImport",
    "Category", "Component", "ComponentImage", "ComponentSpec",
    "KBChunk", "Manual", "Project", "ProjectComponent", "VectorEmbedding",
    "CodeServiceRequest", "InventoryEvent", "Order", "OrderItem", "PaymentRecord",
]
