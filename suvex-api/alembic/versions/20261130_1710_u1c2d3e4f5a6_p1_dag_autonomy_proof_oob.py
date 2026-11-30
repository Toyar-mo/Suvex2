"""P1-1 & P1-2: Agent DAG 依赖与租约、会话三档自治滑块、Finding ProofBundle 签章与 OOB 回调表。

Revision ID: u1c2d3e4f5a6
Revises: t0b1c2d3e4f5
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "u1c2d3e4f5a6"
down_revision = "t0b1c2d3e4f5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. AgentTask 持久化租约 + AgentIntent 真实 DAG depends_on
    op.add_column("agent_tasks", sa.Column("lease_owner", sa.String(length=64), nullable=True))
    op.add_column(
        "agent_tasks", sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("agent_intents", sa.Column("depends_on", sa.JSON(), nullable=True))

    # 2. ChatSession 三档自治滑块（兼容既有 require_approval）
    op.add_column(
        "chat_sessions",
        sa.Column(
            "autonomy_level",
            sa.String(length=16),
            nullable=False,
            server_default="autonomous",
        ),
    )
    op.execute(
        "UPDATE chat_sessions SET autonomy_level = 'supervised' WHERE require_approval = true"
    )

    # 3. Finding 确定性 ProofBundle 与服务端签章
    op.add_column("findings", sa.Column("proof_bundle", sa.JSON(), nullable=True))
    op.add_column("findings", sa.Column("attestation_sig", sa.String(length=128), nullable=True))

    # 4. Stage OOB 回调命中记录表
    op.create_table(
        "stage_oob_hits",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("token", sa.String(length=64), nullable=False),
        sa.Column("method", sa.String(length=16), nullable=False, server_default="GET"),
        sa.Column("source_ip", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("path", sa.String(length=512), nullable=False, server_default=""),
        sa.Column("headers_json", sa.JSON(), nullable=False),
        sa.Column("body_preview", sa.Text(), nullable=False, server_default=""),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_stage_oob_hits_token", "stage_oob_hits", ["token"], unique=False)
    op.create_index(
        "ix_stage_oob_hits_received", "stage_oob_hits", ["received_at"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_stage_oob_hits_received", table_name="stage_oob_hits")
    op.drop_index("ix_stage_oob_hits_token", table_name="stage_oob_hits")
    op.drop_table("stage_oob_hits")

    op.drop_column("findings", "attestation_sig")
    op.drop_column("findings", "proof_bundle")

    op.drop_column("chat_sessions", "autonomy_level")

    op.drop_column("agent_intents", "depends_on")
    op.drop_column("agent_tasks", "heartbeat_at")
    op.drop_column("agent_tasks", "lease_owner")
