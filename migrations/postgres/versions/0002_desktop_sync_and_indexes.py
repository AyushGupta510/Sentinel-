"""Add desktop pairing/sync columns, pairing sessions table, and refresh_tokens expiry index.

Revision ID: 0002_desktop_sync_and_indexes
Revises: 0001_initial
Create Date: 2026-12-31
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect, text

revision = "0002_desktop_sync_and_indexes"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    tables = set(inspector.get_table_names())
    is_pg = bind.dialect.name == "postgresql"
    dt_type = sa.DateTime(timezone=True)

    # 1. notifications acknowledgement columns + index
    if "notifications" in tables:
        cols = {c["name"] for c in inspector.get_columns("notifications")}
        if "acknowledged_at" not in cols:
            op.add_column("notifications", sa.Column("acknowledged_at", dt_type, nullable=True))
        if "acknowledged_by_type" not in cols:
            op.add_column("notifications", sa.Column("acknowledged_by_type", sa.String(32), nullable=True))
        if is_pg:
            bind.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_notifications_acknowledged_at "
                    "ON notifications (acknowledged_at)"
                )
            )
        else:
            existing_idx = {i["name"] for i in inspector.get_indexes("notifications")}
            if "ix_notifications_acknowledged_at" not in existing_idx:
                op.create_index("ix_notifications_acknowledged_at", "notifications", ["acknowledged_at"])

    # 2. desktop_devices metadata & expiry/revocation columns
    if "desktop_devices" in tables:
        cols = {c["name"] for c in inspector.get_columns("desktop_devices")}
        if "platform" not in cols:
            op.add_column(
                "desktop_devices",
                sa.Column("platform", sa.String(32), nullable=False, server_default="unknown"),
            )
        if "token_expires_at" not in cols:
            op.add_column("desktop_devices", sa.Column("token_expires_at", dt_type, nullable=True))
        if "revoked_at" not in cols:
            op.add_column("desktop_devices", sa.Column("revoked_at", dt_type, nullable=True))

    # 3. refresh_tokens expiry index (for cleanup jobs)
    if "refresh_tokens" in tables:
        existing_idx = {i["name"] for i in inspector.get_indexes("refresh_tokens")}
        if "ix_refresh_tokens_expires_at" not in existing_idx:
            op.create_index("ix_refresh_tokens_expires_at", "refresh_tokens", ["expires_at"])

    # 4. desktop_pairing_sessions table (short-lived single-use pairing codes)
    if "desktop_pairing_sessions" not in tables:
        op.create_table(
            "desktop_pairing_sessions",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("org_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("device_name", sa.String(120), nullable=False, server_default="Sentinel Desktop"),
            sa.Column("code_hash", sa.String(64), unique=True, index=True, nullable=False),
            sa.Column("event_filters", sa.JSON(), nullable=False),
            sa.Column("token_expires_days", sa.Integer(), nullable=False, server_default="90"),
            sa.Column("expires_at", dt_type, nullable=False, index=True),
            sa.Column("used_at", dt_type, nullable=True),
            sa.Column("claimed_device_id", sa.String(36), sa.ForeignKey("desktop_devices.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", dt_type, nullable=False),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    tables = set(inspector.get_table_names())

    if "desktop_pairing_sessions" in tables:
        op.drop_table("desktop_pairing_sessions")

    if "refresh_tokens" in tables:
        existing_idx = {i["name"] for i in inspector.get_indexes("refresh_tokens")}
        if "ix_refresh_tokens_expires_at" in existing_idx:
            op.drop_index("ix_refresh_tokens_expires_at", table_name="refresh_tokens")

    if "desktop_devices" in tables:
        cols = {c["name"] for c in inspector.get_columns("desktop_devices")}
        for name in ("revoked_at", "token_expires_at", "platform"):
            if name in cols:
                op.drop_column("desktop_devices", name)

    if "notifications" in tables:
        existing_idx = {i["name"] for i in inspector.get_indexes("notifications")}
        if "ix_notifications_acknowledged_at" in existing_idx:
            op.drop_index("ix_notifications_acknowledged_at", table_name="notifications")
        cols = {c["name"] for c in inspector.get_columns("notifications")}
        for name in ("acknowledged_by_type", "acknowledged_at"):
            if name in cols:
                op.drop_column("notifications", name)
