"""P2-2 攻防经验库与模型 ROI 出入参模型。"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.core.schemas import CamelModel, StrictModel
from app.core.timeutil import IsoDateTime

PlaybookDomainLiteral = Literal["web", "api", "ad", "ctf", "ir", "cloud", "generic"]


class PlaybookCreateIn(StrictModel):
    title: str = Field(min_length=2, max_length=240)
    domain: PlaybookDomainLiteral = "web"
    techStack: list[str] = Field(default_factory=list, max_length=20)
    cwe: str | None = Field(default=None, max_length=32)
    triggerSignals: str = Field(default="", max_length=2000)
    stepsMd: str = Field(min_length=1, max_length=12000)
    deadEndsMd: str = Field(default="", max_length=4000)
    toolsUsed: list[str] = Field(default_factory=list, max_length=20)
    verifiedCount: int = Field(default=1, ge=0, le=10000)


class PlaybookOut(CamelModel):
    id: str
    title: str
    domain: str
    techStack: list[str]
    cwe: str | None = None
    triggerSignals: str
    stepsMd: str
    deadEndsMd: str
    toolsUsed: list[str]
    verifiedCount: int
    successRate: float
    sourceFindingId: str | None = None
    sanitized: bool
    createdAt: IsoDateTime
    updatedAt: IsoDateTime


class PlaybookRecallHitOut(CamelModel):
    playbook: PlaybookOut
    score: float
    matchedReasons: list[str]


class PlaybookRecallOut(CamelModel):
    query: str
    hits: list[PlaybookRecallHitOut]
    promptBlock: str


class ModelRoiRowOut(CamelModel):
    modelName: str
    providerName: str
    totalCalls: int
    promptTokens: int
    completionTokens: int
    cachedTokens: int
    cacheHitRatio: float
    totalCostUsd: float
    avgLatencyMs: int
    verifiedFindings: int
    usdPerVerifiedFinding: float | None = None


class ModelRoiSummaryOut(CamelModel):
    windowDays: int
    totalCalls: int
    totalCostUsd: float
    totalVerifiedFindings: int
    models: list[ModelRoiRowOut]
