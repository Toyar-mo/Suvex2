"""Wave 3 ORM 模型：`projects`、`project_memberships`（4 级 RBAC）、`assets`（真实资产实体表）与 `execution_runs`（Durable Runtime）。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.columns import JsonColumn, UtcDateTime
from app.core.db import Base
from app.core.timeutil import now_utc

#: 4 级项目 RBAC：viewer（只读）< analyst（研判/报告）< operator（发起扫描/验证）< admin（成员与策略管理）
PROJECT_ROLES = ("viewer", "analyst", "operator", "admin")
PROJECT_ROLE_RANK = {role: idx for idx, role in enumerate(PROJECT_ROLES)}
ASSET_KINDS = ("web", "api", "host", "repo", "cloud", "service")
EXEC_RUN_STATUSES = ("queued", "running", "paused", "completed", "failed", "cancelled")


class Project(Base):
    """多租户工作空间 / 项目实体。"""

    __tablename__ = "projects"
    __table_args__ = (UniqueConstraint("slug", name="uq_projects_slug"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="admin")
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, nullable=False, default=now_utc, onupdate=now_utc
    )


class ProjectMembership(Base):
    """项目级 4 级 RBAC 成员绑定。"""

    __tablename__ = "project_memberships"
    __table_args__ = (
        CheckConstraint(
            f"role IN ({', '.join(repr(r) for r in PROJECT_ROLES)})",
            name="project_membership_role_valid",
        ),
        UniqueConstraint("project_id", "user_id", name="uq_project_member"),
        Index("ix_project_memberships_user", "user_id"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="analyst")
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=now_utc)


class AssetEntity(Base):
    """独立物理 `assets` 资产实体表（彻底突破 500 条动态聚合上限，支持多租户 `project_id` 归属）。"""

    __tablename__ = "assets"
    __table_args__ = (
        CheckConstraint(
            f"kind IN ({', '.join(repr(k) for k in ASSET_KINDS)})",
            name="asset_entity_kind_valid",
        ),
        UniqueConstraint("project_id", "target", name="uq_assets_project_target"),
        Index("ix_assets_project_risk", "project_id", "risk_score"),
        Index("ix_assets_target", "target"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True
    )
    target: Mapped[str] = mapped_column(String(512), nullable=False)
    kind: Mapped[str] = mapped_column(String(24), nullable=False, default="web")
    owner: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    tags_json: Mapped[list[str]] = mapped_column(JsonColumn, nullable=False, default=list)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    last_scan_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, nullable=False, default=now_utc, onupdate=now_utc
    )


class ExecutionRun(Base):
    """PG Durable Runtime 统一执行检查点表（支持 `SKIP LOCKED` 认领、`kill -9` 断点续跑与多 Worker 扩展）。"""

    __tablename__ = "execution_runs"
    __table_args__ = (
        CheckConstraint(
            f"status IN ({', '.join(repr(s) for s in EXEC_RUN_STATUSES)})",
            name="execution_run_status_valid",
        ),
        Index("ix_execution_runs_status_hb", "status", "heartbeat_at"),
        Index("ix_execution_runs_project", "project_id"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True
    )
    engagement_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    mode: Mapped[str] = mapped_column(String(32), nullable=False, default="engagement")
    autonomy_level: Mapped[str] = mapped_column(String(24), nullable=False, default="supervised")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued")
    lease_owner: Mapped[str | None] = mapped_column(String(120), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    checkpoint_json: Mapped[dict[str, Any]] = mapped_column(JsonColumn, nullable=False, default=dict)
    started_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=now_utc)
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
