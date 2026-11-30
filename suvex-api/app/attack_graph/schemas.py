"""P2-1 主动攻击图谱 API 出入参模型。"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from app.core.schemas import CamelModel, StrictModel
from app.core.timeutil import IsoDateTime

NodeKindLiteral = Literal[
    "entry", "endpoint", "service", "credential", "vuln", "privilege", "crown_jewel"
]
EdgeRelationLiteral = Literal[
    "exposes", "authenticates", "exploits", "pivots_to", "chains_to", "grants"
]


class AttackNodeIn(StrictModel):
    target: str = Field(min_length=1, max_length=512)
    nodeKey: str = Field(min_length=1, max_length=200)
    kind: NodeKindLiteral = "endpoint"
    label: str = Field(min_length=1, max_length=300)
    riskScore: float = Field(default=0.0, ge=0.0, le=10.0)
    isEntry: bool = False
    isCrownJewel: bool = False
    metadata: dict[str, Any] | None = None


class AttackEdgeIn(StrictModel):
    target: str = Field(min_length=1, max_length=512)
    srcNodeKey: str = Field(min_length=1, max_length=200)
    dstNodeKey: str = Field(min_length=1, max_length=200)
    relation: EdgeRelationLiteral = "chains_to"
    weight: float = Field(default=1.0, ge=0.1, le=10.0)
    evidence: str = Field(default="", max_length=1000)


class AttackNodeOut(CamelModel):
    id: str
    target: str
    nodeKey: str
    kind: str
    label: str
    riskScore: float
    isEntry: bool
    isCrownJewel: bool
    sourceKind: str
    sourceId: str | None = None
    metadata: dict[str, Any] | None = None
    firstSeenAt: IsoDateTime
    lastSeenAt: IsoDateTime


class AttackEdgeOut(CamelModel):
    id: str
    target: str
    srcNodeId: str
    dstNodeId: str
    relation: str
    weight: float
    evidence: str
    createdAt: IsoDateTime


class AttackPathOut(CamelModel):
    nodeIds: list[str]
    nodeKeys: list[str]
    labels: list[str]
    hopCount: int
    totalRisk: float


class ChokePointOut(CamelModel):
    nodeId: str
    nodeKey: str
    label: str
    kind: str
    riskScore: float
    pathsCovered: int
    totalPaths: int
    reductionRatio: float
    recommendation: str


class AttackGraphOut(CamelModel):
    target: str
    nodes: list[AttackNodeOut]
    edges: list[AttackEdgeOut]
    paths: list[AttackPathOut]
    chokePoints: list[ChokePointOut]
    engine: str


class SyncAttackGraphIn(StrictModel):
    target: str = Field(min_length=1, max_length=512)


class SyncAttackGraphOut(CamelModel):
    target: str
    nodesUpserted: int
    edgesUpserted: int
    totalPaths: int
    topChokePoint: ChokePointOut | None = None


class NeighborhoodOut(CamelModel):
    target: str
    centerNodeKey: str
    hops: int
    nodes: list[AttackNodeOut]
    edges: list[AttackEdgeOut]
    promptSummary: str
