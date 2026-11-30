"""P2-1 主动攻击图谱 API 路由。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.attack_graph import service
from app.attack_graph.models import AttackNode
from app.attack_graph.schemas import (
    AttackEdgeIn,
    AttackEdgeOut,
    AttackGraphOut,
    AttackNodeIn,
    AttackNodeOut,
    NeighborhoodOut,
    SyncAttackGraphIn,
    SyncAttackGraphOut,
)
from app.auth.deps import Identity, require_read, require_scan
from app.core.db import get_db
from app.core.errors import ApiError

router = APIRouter(prefix="/attack-graph", tags=["主动攻击图谱"])

ReadDep = Annotated[Identity, Depends(require_read)]
ScanDep = Annotated[Identity, Depends(require_scan)]
DbDep = Annotated[Session, Depends(get_db)]


@router.post("/sync", response_model=SyncAttackGraphOut, summary="从黑板/漏洞/凭据自动同步攻击图谱")
def sync_graph(payload: SyncAttackGraphIn, _identity: ScanDep, db: DbDep) -> SyncAttackGraphOut:
    data = service.sync_target_graph(db, target=payload.target)
    return SyncAttackGraphOut.model_validate(data)


@router.get("", response_model=AttackGraphOut, summary="查询目标主动攻击图谱、攻击路径与咽喉修复点")
def get_graph(
    _identity: ReadDep,
    db: DbDep,
    target: Annotated[str, Query(min_length=1, max_length=512)],
    maxDepth: Annotated[int, Query(ge=1, le=8)] = 6,
) -> AttackGraphOut:
    data = service.get_attack_graph(db, target=target, max_depth=maxDepth)
    return AttackGraphOut.model_validate(data)


@router.post("/nodes", response_model=AttackNodeOut, status_code=201, summary="写入或更新攻击图节点")
def create_or_update_node(
    payload: AttackNodeIn, _identity: ScanDep, db: DbDep
) -> AttackNodeOut:
    node = service.upsert_node(
        db,
        target=payload.target.strip(),
        node_key=payload.nodeKey.strip(),
        kind=payload.kind,
        label=payload.label.strip(),
        risk_score=payload.riskScore,
        is_entry=payload.isEntry,
        is_crown_jewel=payload.isCrownJewel,
        source_kind="manual",
        metadata=payload.metadata,
    )
    db.commit()
    return AttackNodeOut.model_validate(service._serialize_node(node))


@router.post("/edges", response_model=AttackEdgeOut, status_code=201, summary="写入攻击图有向边")
def create_or_update_edge(
    payload: AttackEdgeIn, _identity: ScanDep, db: DbDep
) -> AttackEdgeOut:
    target = payload.target.strip()
    src = db.execute(
        select(AttackNode).where(
            AttackNode.target == target, AttackNode.node_key == payload.srcNodeKey.strip()
        )
    ).scalar_one_or_none()
    dst = db.execute(
        select(AttackNode).where(
            AttackNode.target == target, AttackNode.node_key == payload.dstNodeKey.strip()
        )
    ).scalar_one_or_none()
    if src is None or dst is None:
        raise ApiError.not_found("边的起点或终点节点不存在，请先创建节点或同步图谱。")
    edge = service.upsert_edge(
        db,
        target=target,
        src_node_id=src.id,
        dst_node_id=dst.id,
        relation=payload.relation,
        weight=payload.weight,
        evidence=payload.evidence,
    )
    db.commit()
    return AttackEdgeOut.model_validate(service._serialize_edge(edge))


@router.get("/neighborhood", response_model=NeighborhoodOut, summary="获取节点 2 跳邻域子图上下文")
def get_neighborhood(
    _identity: ReadDep,
    db: DbDep,
    target: Annotated[str, Query(min_length=1, max_length=512)],
    nodeKey: Annotated[str, Query(min_length=1, max_length=200)],
    hops: Annotated[int, Query(ge=1, le=3)] = 2,
) -> NeighborhoodOut:
    data = service.neighborhood_context(db, target=target, node_key=nodeKey, hops=hops)
    return NeighborhoodOut.model_validate(data)
