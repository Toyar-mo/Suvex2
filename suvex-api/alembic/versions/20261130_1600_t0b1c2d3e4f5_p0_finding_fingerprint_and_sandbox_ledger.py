"""P0-4 & P0-5: findings 跨扫描规范指纹字段与 sandbox_instances 容器生命周期账本。

Revision ID: t0b1c2d3e4f5
Revises: s9a0b1c2d3e4
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "t0b1c2d3e4f5"
down_revision = "s9a0b1c2d3e4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. findings 跨扫描去重与复发追踪字段
    op.add_column(
        "findings",
        sa.Column("canonical_fingerprint", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "findings",
        sa.Column("seen_count", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column(
        "findings",
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "findings",
        sa.Column("last_seen_scan_id", sa.String(length=64), nullable=True),
    )
    op.create_index(
        "ix_findings_canonical_fingerprint",
        "findings",
        ["canonical_fingerprint"],
        unique=False,
        postgresql_where=sa.text("deleted_at IS NULL AND canonical_fingerprint IS NOT NULL"),
        sqlite_where=sa.text("deleted_at IS NULL AND canonical_fingerprint IS NOT NULL"),
    )

    # 2. sandbox_instances 容器持久化账本（防止重启/异常退出导致孤儿容器失联）
    op.create_table(
        "sandbox_instances",
        sa.Column("container_name", sa.String(length=96), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False, server_default="chat"),
        sa.Column("session_id", sa.String(length=64), nullable=True),
        sa.Column("image", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="running"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reaped_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reap_reason", sa.String(length=64), nullable=True),
        sa.PrimaryKeyConstraint("container_name"),
    )
    op.create_index("ix_sandbox_instances_status", "sandbox_instances", ["status"], unique=False)
    op.create_index(
        "ix_sandbox_instances_session_id", "sandbox_instances", ["session_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_sandbox_instances_session_id", table_name="sandbox_instances")
    op.drop_index("ix_sandbox_instances_status", table_name="sandbox_instances")
    op.drop_table("sandbox_instances")

    op.drop_index("ix_findings_canonical_fingerprint", table_name="findings")
    op.drop_column("findings", "last_seen_scan_id")
    op.drop_column("findings", "last_seen_at")
    op.drop_column("findings", "seen_count")
    op.drop_column("findings", "canonical_fingerprint")
