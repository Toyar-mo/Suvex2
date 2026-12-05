"""P2-2 脱敏攻防经验库与 LLM Trace / Model ROI 路由。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.deps import Identity, require_read, require_scan
from app.core.db import get_db
from app.core.errors import ApiError
from app.playbooks import service
from app.playbooks.schemas import (
    ModelRoiSummaryOut,
    PlaybookCreateIn,
    PlaybookOut,
    PlaybookRecallOut,
)

router = APIRouter(prefix="/playbooks", tags=["攻防经验库"])

ReadDep = Annotated[Identity, Depends(require_read)]
ScanDep = Annotated[Identity, Depends(require_scan)]
DbDep = Annotated[Session, Depends(get_db)]


@router.get("", response_model=list[PlaybookOut], summary="列出脱敏攻防经验卡")
def list_playbooks(
    _identity: ReadDep,
    db: DbDep,
    domain: Annotated[str | None, Query(max_length=24)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[PlaybookOut]:
    rows = service.list_playbooks(db, domain=domain, limit=limit)
    return [PlaybookOut.model_validate(service.serialize_playbook(r)) for r in rows]


@router.post("", response_model=PlaybookOut, status_code=201, summary="新建脱敏攻防经验卡")
def create_playbook(
    payload: PlaybookCreateIn, _identity: ScanDep, db: DbDep
) -> PlaybookOut:
    row = service.create_playbook(
        db,
        title=payload.title,
        domain=payload.domain,
        tech_stack=payload.techStack,
        cwe=payload.cwe,
        trigger_signals=payload.triggerSignals,
        steps_md=payload.stepsMd,
        dead_ends_md=payload.deadEndsMd,
        tools_used=payload.toolsUsed,
        verified_count=payload.verifiedCount,
    )
    return PlaybookOut.model_validate(service.serialize_playbook(row))


@router.delete("/{playbook_id}", summary="删除经验卡")
def delete_playbook(
    playbook_id: str, _identity: ScanDep, db: DbDep
) -> dict[str, bool]:
    if not service.delete_playbook(db, playbook_id):
        raise ApiError.not_found("经验卡不存在")
    return {"deleted": True}


@router.post(
    "/distill/{finding_id}",
    response_model=PlaybookOut,
    status_code=201,
    summary="从单条漏洞一键蒸馏脱敏经验卡",
)
def distill_from_finding(
    finding_id: str, _identity: ScanDep, db: DbDep
) -> PlaybookOut:
    row = service.distill_from_finding(db, finding_id)
    if row is None:
        raise ApiError.not_found("漏洞不存在或已删除")
    return PlaybookOut.model_validate(service.serialize_playbook(row))


@router.get("/recall", response_model=PlaybookRecallOut, summary="按场景与语义混合召回经验卡")
def recall_playbooks(
    _identity: ReadDep,
    db: DbDep,
    q: Annotated[str, Query(min_length=1, max_length=500)],
    domain: Annotated[str | None, Query(max_length=24)] = None,
    cwe: Annotated[str | None, Query(max_length=32)] = None,
    tech: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
) -> PlaybookRecallOut:
    tech_list = [s.strip() for s in (tech or "").split(",") if s.strip()]
    data = service.recall_playbooks(
        db, query=q, domain=domain, cwe=cwe, tech_stack=tech_list, limit=limit
    )
    return PlaybookRecallOut.model_validate(data)


@router.get(
    "/model-roi",
    response_model=ModelRoiSummaryOut,
    summary="按模型统计调用量、缓存命中率与单位实证漏洞成本（$/Verified-Finding）",
)
def get_model_roi(
    _identity: ReadDep,
    db: DbDep,
    windowDays: Annotated[int, Query(ge=1, le=365)] = 30,
) -> ModelRoiSummaryOut:
    data = service.model_roi_summary(db, window_days=windowDays)
    return ModelRoiSummaryOut.model_validate(data)


@router.post(
    "/route-model",
    summary="通用多模型级联与锦标赛路由器（recon/summary 低价，exploit 高 ROI，stuck 双模赛跑）",
)
def route_model(
    payload: dict,
    _identity: ReadDep,
    db: DbDep,
) -> dict:
    from app.playbooks.model_router import choose_model_route

    try:
        stuck_turns = int(payload.get("stuckTurns") or 0)
    except (TypeError, ValueError) as exc:
        raise ApiError.validation("stuckTurns 必须为整数", {"stuckTurns": "格式错误"}) from exc
    return choose_model_route(
        db,
        stage=str(payload.get("stage") or "recon"),
        budget_tier=str(payload.get("budgetTier") or "balanced"),
        stuck_turns=stuck_turns,
    )
