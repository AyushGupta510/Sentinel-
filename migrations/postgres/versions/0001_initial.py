"""Initial Sentinel schema with PostgreSQL pgvector support.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-24
"""

from __future__ import annotations

from alembic import op
from sqlalchemy import text

from packages.core.models import Base

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        bind.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind=bind)
    if bind.dialect.name == "postgresql":
        # Provision pgvector column & HNSW index for fast runbook similarity search in production.
        bind.execute(
            text(
                "ALTER TABLE runbook_chunks ADD COLUMN IF NOT EXISTS embedding_vec vector(128)"
            )
        )
        bind.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_runbook_chunks_embedding_hnsw "
                "ON runbook_chunks USING hnsw (embedding_vec vector_cosine_ops)"
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
