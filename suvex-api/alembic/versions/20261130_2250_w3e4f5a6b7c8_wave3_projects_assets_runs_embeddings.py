"""Wave 3: 多租户项目空间（projects/project_memberships）、独立物理资产表（assets）、Durable execution_runs 与 Playbook 向量列。

Revision ID: w3e4f5a6b7c8
Revises: v2d3e4f5a6b7
Create Date: 2026-11-30 22:50:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "w3e4f5a6b7c8"
down_revision = "v2d3e4f5a6b7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_by", sa.String(length=64), nullable=False, server_default="admin"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("slug", name="uq_projects_slug"),
    )
    op.create_index("ix_projects_slug", "projects", ["slug"])

    op.create_table(
        "project_memberships",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column(
            "project_id",
            sa.String(length=64),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False, server_default="analyst"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "role IN ('viewer', 'analyst', 'operator', 'admin')",
            name="project_membership_role_valid",
        ),
        sa.UniqueConstraint("project_id", "user_id", name="uq_project_member"),
    )
    op.create_index("ix_project_memberships_user", "project_memberships", ["user_id"])

    op.create_table(
        "assets",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column(
            "project_id",
            sa.String(length=64),
            sa.ForeignKey("projects.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("target", sa.String(length=512), nullable=False),
        sa.Column("kind", sa.String(length=24), nullable=False, server_default="web"),
        sa.Column("owner", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("tags_json", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("risk_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("last_scan_id", sa.String(length=64), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "kind IN ('web', 'api', 'host', 'repo', 'cloud', 'service')",
            name="asset_entity_kind_valid",
        ),
        sa.UniqueConstraint("project_id", "target", name="uq_assets_project_target"),
    )
    op.create_index("ix_assets_project_risk", "assets", ["project_id", "risk_score"])
    op.create_index("ix_assets_target", "assets", ["target"])

    op.create_table(
        "execution_runs",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column(
            "project_id",
            sa.String(length=64),
            sa.ForeignKey("projects.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("engagement_id", sa.String(length=64), nullable=True),
        sa.Column("mode", sa.String(length=32), nullable=False, server_default="engagement"),
        sa.Column("autonomy_level", sa.String(length=24), nullable=False, server_default="supervised"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="queued"),
        sa.Column("lease_owner", sa.String(length=120), nullable=True),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("checkpoint_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'paused', 'completed', 'failed', 'cancelled')",
            name="execution_run_status_valid",
        ),
    )
    op.create_index("ix_execution_runs_status_hb", "execution_runs", ["status", "heartbeat_at"])
    op.create_index("ix_execution_runs_project", "execution_runs", ["project_id"])

    op.add_column("attack_playbooks", sa.Column("embedding_json", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("attack_playbooks", "embedding_json")

    op.drop_index("ix_execution_runs_project", table_name="execution_runs")
    op.drop_index("ix_execution_runs_status_hb", table_name="execution_runs")
    op.drop_table("execution_runs")

    op.drop_index("ix_assets_target", table_name="assets")
    op.drop_index("ix_assets_project_risk", table_name="assets")
    op.drop_table("assets")

    op.drop_index("ix_project_memberships_user", table_name="project_memberships")
    op.drop_table("project_memberships")

    op.drop_index("ix_projects_slug", table_name="projects")
    op.drop_table("projects")
