"""P2-2 ORM 模型：`attack_playbooks`（全场景脱敏经验卡）与 `llm_traces`（模型调用轨迹与 ROI）。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.columns import JsonColumn, UtcDateTime
from app.core.db import Base
from app.core.timeutil import now_utc

PLAYBOOK_DOMAINS = ("web", "api", "ad", "ctf", "ir", "cloud", "generic")
TRACE_STATUSES = ("ok", "error", "timeout", "cancelled")


class AttackPlaybook(Base):
    """跨场景可复用的脱敏攻防方法卡（严禁落盘客户域名、凭据、Token 或真实 Flag）。"""

    __tablename__ = "attack_playbooks"
    __table_args__ = (
        CheckConstraint(
            f"domain IN ({', '.join(repr(d) for d in PLAYBOOK_DOMAINS)})",
            name="attack_playbook_domain_valid",
        ),
        Index("ix_attack_playbooks_domain", "domain"),
        Index("ix_attack_playbooks_cwe", "cwe"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    domain: Mapped[str] = mapped_column(String(24), nullable=False, default="web")
    tech_stack: Mapped[list[str]] = mapped_column(JsonColumn, nullable=False, default=list)
    cwe: Mapped[str | None] = mapped_column(String(32), nullable=True)
    trigger_signals: Mapped[str] = mapped_column(Text, nullable=False, default="")
    steps_md: Mapped[str] = mapped_column(Text, nullable=False, default="")
    dead_ends_md: Mapped[str] = mapped_column(Text, nullable=False, default="")
    tools_used: Mapped[list[str]] = mapped_column(JsonColumn, nullable=False, default=list)
    verified_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    success_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    source_finding_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sanitized: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    embedding_json: Mapped[list[float] | None] = mapped_column(JsonColumn, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, nullable=False, default=now_utc, onupdate=now_utc
    )


class LlmTrace(Base):
    """轻量模型调用轨迹（替代重型 ClickHouse/Langfuse，支撑按模型 `$/Verified-Finding` ROI 统计）。"""

    __tablename__ = "llm_traces"
    __table_args__ = (
        CheckConstraint(
            f"status IN ({', '.join(repr(s) for s in TRACE_STATUSES)})",
            name="llm_trace_status_valid",
        ),
        Index("ix_llm_traces_model_created", "model_name", "created_at"),
        Index("ix_llm_traces_run", "run_kind", "run_id"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_kind: Mapped[str] = mapped_column(String(32), nullable=False, default="chat")
    run_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    provider_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    model_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cached_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="ok")
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=now_utc)
