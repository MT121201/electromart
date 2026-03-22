"""
Module: shared.models.knowledge
Purpose: SQLAlchemy models for the Knowledge Base domain (manuals, chunks, embeddings, projects)
Part of: shared
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    ARRAY,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from shared.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

# pgvector extension — imported conditionally so tests can run without it
try:
    from pgvector.sqlalchemy import Vector
    VECTOR_TYPE = Vector(1536)
except ImportError:
    from sqlalchemy import Text as Vector  # type: ignore[assignment]
    VECTOR_TYPE = Text()


CHUNK_TYPES = (
    "overview",
    "wiring_guide",
    "code_example",
    "config_guide",
    "troubleshooting",
    "spec_table",
    "safety_note",
)

INGESTION_STATUSES = ("pending", "processing", "done", "failed")
DIFFICULTY_LEVELS = ("beginner", "intermediate", "advanced", "expert")
PROJECT_SOURCES = ("internal", "web_discovered", "customer_requested")
PROJECT_STATUSES = ("draft", "published", "archived")


class Manual(Base, UUIDPrimaryKeyMixin):
    """
    Metadata record for a PDF manual/datasheet uploaded to MinIO.
    Actual file lives at MinIO key = storage_key.
    Ingestion pipeline processes it asynchronously.
    """
    __tablename__ = "manuals"

    component_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("components.id"), nullable=True
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    storage_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    file_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ingestion_status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="pending",
        server_default="pending",
    )
    ingestion_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    ingested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("admin_users.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    chunks: Mapped[list["KBChunk"]] = relationship(
        "KBChunk", back_populates="manual", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(f"ingestion_status IN {INGESTION_STATUSES}", name="ck_manual_ingestion_status"),
        Index("idx_manuals_component", "component_id"),
        Index("idx_manuals_status", "ingestion_status"),
    )


class KBChunk(Base, UUIDPrimaryKeyMixin):
    """
    A structured knowledge chunk extracted from a manual by the Ingestion Agent.
    Typed by content category (wiring_guide, code_example, etc.)
    Linked to component and optionally to the source manual.
    """
    __tablename__ = "kb_chunks"

    manual_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("manuals.id", ondelete="SET NULL"), nullable=True
    )
    component_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("components.id"), nullable=True
    )
    chunk_type: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    language: Mapped[str] = mapped_column(Text, nullable=False, default="en")
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    manual: Mapped["Manual | None"] = relationship("Manual", back_populates="chunks")
    component: Mapped["Component | None"] = relationship("Component", back_populates="kb_chunks")
    embeddings: Mapped[list["VectorEmbedding"]] = relationship(
        "VectorEmbedding", back_populates="kb_chunk", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(f"chunk_type IN {CHUNK_TYPES}", name="ck_kb_chunk_type"),
        Index("idx_kb_chunks_component", "component_id"),
        Index("idx_kb_chunks_type", "chunk_type"),
        Index("idx_kb_chunks_manual", "manual_id"),
    )


class VectorEmbedding(Base, UUIDPrimaryKeyMixin):
    """
    pgvector embeddings for semantic search over KB chunks and projects.
    1536 dimensions — compatible with OpenAI/Anthropic embeddings.
    IVFFlat index for ANN search (rebuilt after 10k, 100k rows).
    """
    __tablename__ = "vector_embeddings"

    kb_chunk_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("kb_chunks.id", ondelete="CASCADE"), nullable=True
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=True
    )
    # pgvector column — 1536 dimensions
    embedding: Mapped[Any] = mapped_column(VECTOR_TYPE, nullable=False)
    # Denormalized for fast filtering without joins
    component_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    chunk_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    kb_chunk: Mapped["KBChunk | None"] = relationship("KBChunk", back_populates="embeddings")
    project: Mapped["Project | None"] = relationship("Project", back_populates="embeddings")

    __table_args__ = (
        Index("idx_vector_embeddings_component", "component_id"),
    )


class Project(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Project blueprints in the KB — pre-loaded by team or discovered via web search.
    Links to components (bill of materials) and KB chunks.
    """
    __tablename__ = "projects"

    slug: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    difficulty: Mapped[str] = mapped_column(Text, nullable=False)
    estimated_budget_vnd: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    tags: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list)
    source: Mapped[str] = mapped_column(Text, nullable=False, default="internal")
    status: Mapped[str] = mapped_column(Text, nullable=False, default="draft")
    raw_web_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    components: Mapped[list["ProjectComponent"]] = relationship(
        "ProjectComponent", back_populates="project", cascade="all, delete-orphan"
    )
    embeddings: Mapped[list["VectorEmbedding"]] = relationship(
        "VectorEmbedding", back_populates="project", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(f"difficulty IN {DIFFICULTY_LEVELS}", name="ck_project_difficulty"),
        CheckConstraint(f"source IN {PROJECT_SOURCES}", name="ck_project_source"),
        CheckConstraint(f"status IN {PROJECT_STATUSES}", name="ck_project_status"),
        Index("idx_projects_status", "status", postgresql_where="status = 'published'"),
    )


class ProjectComponent(Base, UUIDPrimaryKeyMixin):
    """Bill of materials — which components are required for a project."""
    __tablename__ = "project_components"

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    component_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("components.id"), nullable=False
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    role: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    project: Mapped["Project"] = relationship("Project", back_populates="components")

    __table_args__ = (
        Index("idx_project_components_unique", "project_id", "component_id", unique=True),
    )


# Avoid circular import — Component imported after
from shared.models.component import Component  # noqa: E402
