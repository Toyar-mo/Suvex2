"""P2-1 & P2-2: 主动攻击图谱（attack_nodes/attack_edges）、脱敏经验库（attack_playbooks）与模型轨迹表（llm_traces）。

Revision ID: v2d3e4f5a6b7
Revises: u1c2d3e4f5a6
Create Date: 2026-11-30 17:50:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "v2d3e4f5a6b7"
down_revision = "u1c2d3e4f5a6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "attack_nodes",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("target", sa.String(length=512), nullable=False),
        sa.Column("node_key", sa.String(length=200), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False, server_default="endpoint"),
        sa.Column("label", sa.String(length=300), nullable=False),
        sa.Column("risk_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("is_entry", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_crown_jewel", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("source_kind", sa.String(length=32), nullable=False, server_default="auto"),
        sa.Column("source_id", sa.String(length=64), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "kind IN ('entry', 'endpoint', 'service', 'credential', 'vuln', 'privilege', 'crown_jewel')",
            name="attack_node_kind_valid",
        ),
        sa.UniqueConstraint("target", "node_key", name="uq_attack_nodes_target_key"),
    )
    op.create_index("ix_attack_nodes_target", "attack_nodes", ["target"])
    op.create_index("ix_attack_nodes_kind", "attack_nodes", ["kind"])

    op.create_table(
        "attack_edges",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("target", sa.String(length=512), nullable=False),
        sa.Column(
            "src_node_id",
            sa.String(length=64),
            sa.ForeignKey("attack_nodes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "dst_node_id",
            sa.String(length=64),
            sa.ForeignKey("attack_nodes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("relation", sa.String(length=32), nullable=False, server_default="chains_to"),
        sa.Column("weight", sa.Float(), nullable=False, server_default="1"),
        sa.Column("evidence", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "relation IN ('exposes', 'authenticates', 'exploits', 'pivots_to', 'chains_to', 'grants')",
            name="attack_edge_relation_valid",
        ),
        sa.UniqueConstraint(
            "target", "src_node_id", "dst_node_id", "relation",
            name="uq_attack_edges_triple",
        ),
    )
    op.create_index("ix_attack_edges_target", "attack_edges", ["target"])
    op.create_index("ix_attack_edges_src", "attack_edges", ["src_node_id"])
    op.create_index("ix_attack_edges_dst", "attack_edges", ["dst_node_id"])

    op.create_table(
        "attack_playbooks",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("domain", sa.String(length=24), nullable=False, server_default="web"),
        sa.Column("tech_stack", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("cwe", sa.String(length=32), nullable=True),
        sa.Column("trigger_signals", sa.Text(), nullable=False, server_default=""),
        sa.Column("steps_md", sa.Text(), nullable=False, server_default=""),
        sa.Column("dead_ends_md", sa.Text(), nullable=False, server_default=""),
        sa.Column("tools_used", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("verified_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("success_rate", sa.Float(), nullable=False, server_default="0"),
        sa.Column("source_finding_id", sa.String(length=64), nullable=True),
        sa.Column("sanitized", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "domain IN ('web', 'api', 'ad', 'ctf', 'ir', 'cloud', 'generic')",
            name="attack_playbook_domain_valid",
        ),
    )
    op.create_index("ix_attack_playbooks_domain", "attack_playbooks", ["domain"])
    op.create_index("ix_attack_playbooks_cwe", "attack_playbooks", ["cwe"])

    op.create_table(
        "llm_traces",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("run_kind", sa.String(length=32), nullable=False, server_default="chat"),
        sa.Column("run_id", sa.String(length=64), nullable=True),
        sa.Column("provider_name", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("model_name", sa.String(length=160), nullable=False, server_default=""),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completion_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cached_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cost_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("latency_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="ok"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('ok', 'error', 'timeout', 'cancelled')",
            name="llm_trace_status_valid",
        ),
    )
    op.create_index("ix_llm_traces_model_created", "llm_traces", ["model_name", "created_at"])
    op.create_index("ix_llm_traces_run", "llm_traces", ["run_kind", "run_id"])


def downgrade() -> None:
    op.drop_index("ix_llm_traces_run", table_name="llm_traces")
    op.drop_index("ix_llm_traces_model_created", table_name="llm_traces")
    op.drop_table("llm_traces")

    op.drop_index("ix_attack_playbooks_cwe", table_name="attack_playbooks")
    op.drop_index("ix_attack_playbooks_domain", table_name="attack_playbooks")
    op.drop_table("attack_playbooks")

    op.drop_index("ix_attack_edges_dst", table_name="attack_edges")
    op.drop_index("ix_attack_edges_src", table_name="attack_edges")
    op.drop_index("ix_attack_edges_target", table_name="attack_edges")
    op.drop_table("attack_edges")

    op.drop_index("ix_attack_nodes_kind", table_name="attack_nodes")
    op.drop_index("ix_attack_nodes_target", table_name="attack_nodes")
    op.drop_table("attack_nodes")
