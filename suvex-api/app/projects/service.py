"""Wave 3：多租户项目空间、4 级 RBAC 校验、物理资产台账与 Durable `execution_runs` 调度服务。"""

from __future__ import annotations

import re
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import Identity
from app.core.errors import ApiError
from app.core.ids import new_id
from app.core.security import scope_allows
from app.core.timeutil import now_utc
from app.projects.models import (
    PROJECT_ROLE_RANK,
    PROJECT_ROLES,
    AssetEntity,
    ExecutionRun,
    Project,
    ProjectMembership,
)


def _slugify(raw: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9-]+", "-", (raw or "").strip().lower()).strip("-")
    return (s or "project")[:80]


def create_project(
    db: Session, *, name: str, slug: str | None = None, description: str = "", created_by: str
) -> Project:
    clean_slug = _slugify(slug or name)
    exists = db.execute(select(Project).where(Project.slug == clean_slug)).scalar_one_or_none()
    if exists is not None:
        raise ApiError.conflict("PROJECT_SLUG_EXISTS", f"项目标识 `{clean_slug}` 已存在")
    now = now_utc()
    proj = Project(
        id=new_id("prj"),
        slug=clean_slug,
        name=name.strip()[:160],
        description=(description or "").strip()[:2000],
        created_by=created_by,
        created_at=now,
        updated_at=now,
    )
    db.add(proj)
    db.flush()
    db.add(
        ProjectMembership(
            id=new_id("pm"),
            project_id=proj.id,
            user_id=created_by,
            role="admin",
            created_at=now,
        )
    )
    db.commit()
    db.refresh(proj)
    return proj


def list_projects_for_identity(db: Session, identity: Identity) -> list[Project]:
    if scope_allows(identity.scopes, "admin"):
        return list(db.execute(select(Project).order_by(Project.created_at.desc())).scalars())
    uid = identity.user_id or identity.label
    mems = list(
        db.execute(select(ProjectMembership.project_id).where(ProjectMembership.user_id == uid)).scalars()
    )
    if not mems:
        return []
    return list(
        db.execute(
            select(Project).where(Project.id.in_(mems)).order_by(Project.created_at.desc())
        ).scalars()
    )


def assign_member_role(
    db: Session, *, project_id: str, user_id: str, role: str
) -> ProjectMembership:
    if role not in PROJECT_ROLES:
        raise ApiError.validation(f"非法项目角色 {role!r}，可选：{', '.join(PROJECT_ROLES)}")
    row = db.execute(
        select(ProjectMembership).where(
            ProjectMembership.project_id == project_id, ProjectMembership.user_id == user_id
        )
    ).scalar_one_or_none()
    if row is None:
        row = ProjectMembership(
            id=new_id("pm"),
            project_id=project_id,
            user_id=user_id,
            role=role,
            created_at=now_utc(),
        )
        db.add(row)
    else:
        row.role = role
    db.commit()
    db.refresh(row)
    return row


def require_project_role(
    db: Session, *, project_id: str, identity: Identity, min_role: str = "viewer"
) -> str:
    """强制 4 级 RBAC 租户隔离检查：全局 admin 直接放行，其余用户必须命中项目成员且角色达标。"""
    if scope_allows(identity.scopes, "admin"):
        return "admin"
    uid = identity.user_id or identity.label
    row = db.execute(
        select(ProjectMembership).where(
            ProjectMembership.project_id == project_id, ProjectMembership.user_id == uid
        )
    ).scalar_one_or_none()
    if row is None:
        raise ApiError.forbidden("跨项目租户隔离拦截：你不是该项目成员。")
    if PROJECT_ROLE_RANK.get(row.role, -1) < PROJECT_ROLE_RANK.get(min_role, 99):
        raise ApiError.forbidden(
            f"项目权限不足：当前角色 `{row.role}`，该操作至少需要 `{min_role}`。"
        )
    return row.role


# ── 独立物理 `assets` 实体台账 ─────────────────────────────────────────────

def upsert_asset_entity(
    db: Session,
    *,
    target: str,
    project_id: str | None = None,
    kind: str = "web",
    owner: str = "",
    tags: list[str] | None = None,
    risk_score: float = 0.0,
    notes: str = "",
) -> AssetEntity:
    clean = target.strip()[:512]
    stmt = select(AssetEntity).where(AssetEntity.target == clean)
    if project_id is None:
        stmt = stmt.where(AssetEntity.project_id.is_(None))
    else:
        stmt = stmt.where(AssetEntity.project_id == project_id)
    row = db.execute(stmt.order_by(AssetEntity.updated_at.desc())).scalars().first()
    now = now_utc()
    if row is None:
        row = AssetEntity(
            id=new_id("ast"),
            project_id=project_id,
            target=clean,
            kind=kind if kind in ("web", "api", "host", "repo", "cloud", "service") else "web",
            owner=owner[:120],
            tags_json=[str(t).strip()[:40] for t in (tags or []) if str(t).strip()][:20],
            risk_score=max(0.0, min(10.0, float(risk_score))),
            notes=(notes or "")[:2000],
            created_at=now,
            updated_at=now,
        )
        db.add(row)
    else:
        row.kind = kind if kind in ("web", "api", "host", "repo", "cloud", "service") else row.kind
        if owner:
            row.owner = owner[:120]
        if tags is not None:
            row.tags_json = [str(t).strip()[:40] for t in tags if str(t).strip()][:20]
        row.risk_score = max(row.risk_score, min(10.0, float(risk_score)))
        if notes:
            row.notes = notes[:2000]
        row.updated_at = now
    db.commit()
    db.refresh(row)
    return row


def list_asset_entities(
    db: Session,
    *,
    project_id: str | None = None,
    allowed_project_ids: list[str] | None = None,
    limit: int = 200,
) -> list[AssetEntity]:
    stmt = select(AssetEntity).order_by(AssetEntity.risk_score.desc(), AssetEntity.updated_at.desc())
    if project_id:
        stmt = stmt.where(AssetEntity.project_id == project_id)
    elif allowed_project_ids is not None:
        if not allowed_project_ids:
            stmt = stmt.where(AssetEntity.project_id.is_(None))
        else:
            stmt = stmt.where(
                (AssetEntity.project_id.is_(None)) | (AssetEntity.project_id.in_(allowed_project_ids))
            )
    return list(db.execute(stmt.limit(max(1, min(limit, 1000)))).scalars())


# ── Durable ExecutionRun（SKIP LOCKED + Checkpoint 断点续跑）────────────────

def create_execution_run(
    db: Session,
    *,
    mode: str = "engagement",
    autonomy_level: str = "supervised",
    engagement_id: str | None = None,
    project_id: str | None = None,
    initial_checkpoint: dict[str, Any] | None = None,
) -> ExecutionRun:
    row = ExecutionRun(
        id=new_id("run"),
        project_id=project_id,
        engagement_id=engagement_id,
        mode=mode[:32],
        autonomy_level=autonomy_level[:24],
        status="queued",
        checkpoint_json=dict(initial_checkpoint or {}),
        started_at=now_utc(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def claim_next_run(db: Session, *, worker_id: str) -> ExecutionRun | None:
    """使用 `FOR UPDATE SKIP LOCKED` 认领下一条就绪任务（支持多 uvicorn Worker 并发零冲突）。"""
    stmt = (
        select(ExecutionRun)
        .where(ExecutionRun.status == "queued")
        .order_by(ExecutionRun.started_at.asc())
        .limit(1)
    )
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)
    row = db.execute(stmt).scalar_one_or_none()
    if row is None:
        return None
    row.status = "running"
    row.lease_owner = worker_id[:120]
    row.heartbeat_at = now_utc()
    db.commit()
    db.refresh(row)
    return row


def save_run_checkpoint(
    db: Session, *, run_id: str, checkpoint: dict[str, Any], status: str | None = None
) -> ExecutionRun | None:
    row = db.get(ExecutionRun, run_id)
    if row is None:
        return None
    merged = dict(row.checkpoint_json or {})
    merged.update(checkpoint)
    row.checkpoint_json = merged
    row.heartbeat_at = now_utc()
    if status:
        row.status = status
        if status in ("completed", "failed", "cancelled"):
            row.finished_at = now_utc()
    db.commit()
    db.refresh(row)
    return row


def recover_expired_runs(db: Session, *, lease_ttl_seconds: int = 120) -> int:
    """进程 `kill -9` 重启自愈：将租约心跳超时的 `running` 执行记录重置为 `queued` 断点续跑。"""
    cutoff = now_utc() - timedelta(seconds=max(10, lease_ttl_seconds))
    rows = list(
        db.execute(
            select(ExecutionRun).where(
                ExecutionRun.status == "running",
                (ExecutionRun.heartbeat_at.is_(None)) | (ExecutionRun.heartbeat_at < cutoff),
            )
        ).scalars()
    )
    for row in rows:
        row.status = "queued"
        row.lease_owner = None
    if rows:
        db.commit()
    return len(rows)
