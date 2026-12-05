"""Wave 3：多租户项目空间、4 级 RBAC、独立物理资产实体与 Durable ExecutionRun 路由。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.deps import Identity, require_read, require_scan
from app.core.db import get_db
from app.core.errors import ApiError
from app.projects import service
from app.projects.models import AssetEntity, ExecutionRun, Project, ProjectMembership

router = APIRouter(prefix="/projects", tags=["项目与多租户"])

ReadDep = Annotated[Identity, Depends(require_read)]
ScanDep = Annotated[Identity, Depends(require_scan)]
DbDep = Annotated[Session, Depends(get_db)]


def _ser_project(p: Project) -> dict:
    return {
        "id": p.id,
        "slug": p.slug,
        "name": p.name,
        "description": p.description,
        "createdBy": p.created_by,
        "createdAt": p.created_at,
        "updatedAt": p.updated_at,
    }


def _ser_asset(a: AssetEntity) -> dict:
    return {
        "id": a.id,
        "projectId": a.project_id,
        "target": a.target,
        "kind": a.kind,
        "owner": a.owner,
        "tags": list(a.tags_json or []),
        "riskScore": a.risk_score,
        "lastScanId": a.last_scan_id,
        "notes": a.notes,
        "createdAt": a.created_at,
        "updatedAt": a.updated_at,
    }


def _ser_run(r: ExecutionRun) -> dict:
    return {
        "id": r.id,
        "projectId": r.project_id,
        "engagementId": r.engagement_id,
        "mode": r.mode,
        "autonomyLevel": r.autonomy_level,
        "status": r.status,
        "leaseOwner": r.lease_owner,
        "heartbeatAt": r.heartbeat_at,
        "checkpoint": r.checkpoint_json,
        "startedAt": r.started_at,
        "finishedAt": r.finished_at,
    }


@router.get("", summary="列出当前用户有权限访问的项目空间")
def list_projects(identity: ReadDep, db: DbDep) -> list[dict]:
    return [_ser_project(p) for p in service.list_projects_for_identity(db, identity)]


@router.post("", status_code=201, summary="新建项目空间（多租户隔离）")
def create_project(payload: dict, identity: ScanDep, db: DbDep) -> dict:
    name = str(payload.get("name") or "").strip()
    if not name:
        raise ApiError.validation("项目名称不能为空", {"name": "必填"})
    raw_slug = payload.get("slug")
    slug_val = str(raw_slug).strip() if raw_slug is not None else None
    p = service.create_project(
        db,
        name=name,
        slug=slug_val or None,
        description=str(payload.get("description") or ""),
        created_by=(identity.user_id or identity.token_id or identity.label)[:64],
    )
    return _ser_project(p)


@router.post("/{project_id}/members", status_code=201, summary="配置项目 4 级 RBAC 成员角色")
def set_member_role(project_id: str, payload: dict, identity: ScanDep, db: DbDep) -> dict:
    if db.get(Project, project_id) is None:
        raise ApiError.not_found("项目")
    service.require_project_role(db, project_id=project_id, identity=identity, min_role="admin")
    uid = str(payload.get("userId") or "").strip()[:64]
    role = str(payload.get("role") or "analyst").strip().lower()
    if not uid:
        raise ApiError.validation("userId 不能为空")
    m: ProjectMembership = service.assign_member_role(
        db, project_id=project_id, user_id=uid, role=role
    )
    return {"id": m.id, "projectId": m.project_id, "userId": m.user_id, "role": m.role}


@router.get("/assets/entities", summary="查询独立物理资产实体表（支持按 projectId 隔离）")
def list_asset_entities(
    identity: ReadDep,
    db: DbDep,
    projectId: Annotated[str | None, Query(max_length=64)] = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 200,
) -> list[dict]:
    from app.core.security import scope_allows

    allowed_ids: list[str] | None = None
    if projectId:
        if db.get(Project, projectId) is None:
            raise ApiError.not_found("项目")
        service.require_project_role(db, project_id=projectId, identity=identity, min_role="viewer")
    elif not scope_allows(identity.scopes, "admin"):
        allowed_ids = [p.id for p in service.list_projects_for_identity(db, identity)]
    return [
        _ser_asset(a)
        for a in service.list_asset_entities(
            db, project_id=projectId, allowed_project_ids=allowed_ids, limit=limit
        )
    ]


@router.post("/assets/entities", status_code=201, summary="登记或更新物理资产实体")
def upsert_asset_entity(payload: dict, identity: ScanDep, db: DbDep) -> dict:
    project_id = payload.get("projectId") or None
    if project_id:
        if db.get(Project, str(project_id)) is None:
            raise ApiError.not_found("项目")
        service.require_project_role(db, project_id=str(project_id), identity=identity, min_role="operator")
    target = str(payload.get("target") or "").strip()
    if not target:
        raise ApiError.validation("target 不能为空")
    try:
        risk_score = float(payload.get("riskScore") or 0.0)
    except (TypeError, ValueError) as exc:
        raise ApiError.validation("riskScore 必须为数字", {"riskScore": "格式错误"}) from exc
    row = service.upsert_asset_entity(
        db,
        target=target,
        project_id=str(project_id)[:64] if project_id else None,
        kind=str(payload.get("kind") or "web"),
        owner=str(payload.get("owner") or ""),
        tags=payload.get("tags") if isinstance(payload.get("tags"), list) else None,
        risk_score=risk_score,
        notes=str(payload.get("notes") or ""),
    )
    return _ser_asset(row)


@router.post("/runs", status_code=201, summary="创建持久化 Durable ExecutionRun")
def create_run(payload: dict, identity: ScanDep, db: DbDep) -> dict:
    project_id = payload.get("projectId") or None
    if project_id:
        if db.get(Project, str(project_id)) is None:
            raise ApiError.not_found("项目")
        service.require_project_role(db, project_id=str(project_id), identity=identity, min_role="operator")
    raw_eng = payload.get("engagementId")
    row = service.create_execution_run(
        db,
        mode=str(payload.get("mode") or "engagement"),
        autonomy_level=str(payload.get("autonomyLevel") or "supervised"),
        engagement_id=str(raw_eng).strip()[:64] if raw_eng else None,
        project_id=str(project_id)[:64] if project_id else None,
        initial_checkpoint=payload.get("checkpoint") if isinstance(payload.get("checkpoint"), dict) else None,
    )
    return _ser_run(row)
