"""P2-1 主动攻击图谱 ORM 模型：`attack_nodes` 与 `attack_edges`。

零重中间件原则：直接存储在 PostgreSQL 16 中，利用 `WITH RECURSIVE`
计算从入口节点（`is_entry=True`）到核心资产/高危影响节点（`is_crown_jewel=True`）
的所有攻击链，并基于节点路径覆盖率计算 Top-K 咽喉修复点（Choke Points）。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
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

NODE_KINDS = ("entry", "endpoint", "service", "credential", "vuln", "privilege", "crown_jewel")
EDGE_RELATIONS = ("exposes", "authenticates", "exploits", "pivots_to", "chains_to", "grants")


class AttackNode(Base):
    """攻击图节点（同一 target 下 `node_key` 唯一，支持幂等 UPSERT）。"""

    __tablename__ = "attack_nodes"
    __table_args__ = (
        CheckConstraint(
            f"kind IN ({', '.join(repr(k) for k in NODE_KINDS)})",
            name="attack_node_kind_valid",
        ),
        UniqueConstraint("target", "node_key", name="uq_attack_nodes_target_key"),
        Index("ix_attack_nodes_target", "target"),
        Index("ix_attack_nodes_kind", "kind"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    target: Mapped[str] = mapped_column(String(512), nullable=False)
    node_key: Mapped[str] = mapped_column(String(200), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False, default="endpoint")
    label: Mapped[str] = mapped_column(String(300), nullable=False)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    is_entry: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_crown_jewel: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_kind: Mapped[str] = mapped_column(String(32), nullable=False, default="auto")
    source_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column(JsonColumn, nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=now_utc)
    last_seen_at: Mapped[datetime] = mapped_column(
        UtcDateTime, nullable=False, default=now_utc, onupdate=now_utc
    )


class AttackEdge(Base):
    """攻击图有向边（同一 target 下 `(src_node_id, dst_node_id, relation)` 唯一）。"""

    __tablename__ = "attack_edges"
    __table_args__ = (
        CheckConstraint(
            f"relation IN ({', '.join(repr(r) for r in EDGE_RELATIONS)})",
            name="attack_edge_relation_valid",
        ),
        UniqueConstraint(
            "target", "src_node_id", "dst_node_id", "relation",
            name="uq_attack_edges_triple",
        ),
        Index("ix_attack_edges_target", "target"),
        Index("ix_attack_edges_src", "src_node_id"),
        Index("ix_attack_edges_dst", "dst_node_id"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    target: Mapped[str] = mapped_column(String(512), nullable=False)
    src_node_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("attack_nodes.id", ondelete="CASCADE"), nullable=False
    )
    dst_node_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("attack_nodes.id", ondelete="CASCADE"), nullable=False
    )
    relation: Mapped[str] = mapped_column(String(32), nullable=False, default="chains_to")
    weight: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    evidence: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=now_utc)
