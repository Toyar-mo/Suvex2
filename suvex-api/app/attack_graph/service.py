"""P2-1 主动攻击图谱服务：确定性自动建图、PostgreSQL 递归 CTE 路径与咽喉点计算。"""

from __future__ import annotations

import re
from collections import Counter, deque
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.attack_graph.models import AttackEdge, AttackNode
from app.core.ids import new_id
from app.core.timeutil import now_utc
from app.credentials.models import Credential
from app.facts.models import ScanFact
from app.findings.models import Finding

_SEVERITY_RISK: dict[str, float] = {
    "critical": 9.5,
    "high": 7.8,
    "medium": 5.0,
    "low": 2.5,
    "info": 1.0,
}

_CROWN_CATEGORIES = (
    "injection",
    "broken_access_control",
    "rce",
    "command",
    "auth",
    "bypass",
    "privilege",
    "idor",
    "bola",
    "sqli",
    "ssrf",
    "deserial",
    "takeover",
)


def _slug(raw: str, max_len: int = 120) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._:/-]+", "-", (raw or "").strip().lower()).strip("-")
    return (cleaned or "item")[:max_len]


def _normalize_target_match(raw: str) -> str:
    s = (raw or "").strip().lower()
    if "://" in s:
        parsed = urlparse(s)
        if parsed.netloc:
            return parsed.netloc.lower()
    return s.rstrip("/")


def upsert_node(
    db: Session,
    *,
    target: str,
    node_key: str,
    kind: str,
    label: str,
    risk_score: float = 0.0,
    is_entry: bool = False,
    is_crown_jewel: bool = False,
    source_kind: str = "auto",
    source_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> AttackNode:
    row = db.execute(
        select(AttackNode).where(
            AttackNode.target == target, AttackNode.node_key == node_key
        )
    ).scalar_one_or_none()
    now = now_utc()
    if row is None:
        row = AttackNode(
            id=new_id("anode"),
            target=target,
            node_key=node_key,
            kind=kind,
            label=label[:300],
            risk_score=float(risk_score),
            is_entry=bool(is_entry),
            is_crown_jewel=bool(is_crown_jewel),
            source_kind=source_kind,
            source_id=source_id,
            metadata_json=metadata,
            first_seen_at=now,
            last_seen_at=now,
        )
        db.add(row)
        db.flush()
        return row
    row.kind = kind
    row.label = label[:300]
    row.risk_score = max(float(row.risk_score), float(risk_score))
    row.is_entry = bool(row.is_entry or is_entry)
    row.is_crown_jewel = bool(row.is_crown_jewel or is_crown_jewel)
    if source_id:
        row.source_id = source_id
    if metadata:
        merged = dict(row.metadata_json or {})
        merged.update(metadata)
        row.metadata_json = merged
    row.last_seen_at = now
    db.flush()
    return row


def dispatch_high_value_node_event(
    db: Session,
    *,
    node: AttackNode,
    task_id: str | None = None,
) -> dict[str, Any]:
    """Wave 3：事件驱动图谱派单——命中高价值凭据/高危漏洞节点时经 PG LISTEN/NOTIFY 广播并可选派生后续意图。"""
    from app.events.bus import activity_bus

    is_high_value = node.kind == "credential" or float(node.risk_score or 0.0) >= 8.0
    dispatched_intent_id: str | None = None
    if not is_high_value:
        return {"triggered": False, "intentId": None}

    payload = {
        "kind": "graph_node_high_value",
        "target": node.target,
        "nodeId": node.id,
        "nodeKey": node.node_key,
        "nodeKind": node.kind,
        "riskScore": node.risk_score,
        "label": node.label,
    }
    try:
        # ActivityEventBus.publish expects a string scan/topic identifier (for SSE & PG NOTIFY)
        activity_bus.publish(f"graph:{node.id}")
    except Exception:  # noqa: BLE001
        pass

    if task_id:
        from app.agents import graph_service
        from app.agents.graph_models import AgentTask

        task = db.get(AgentTask, task_id)
        if task is not None and task.status not in ("completed", "cancelled"):
            intent = graph_service.add_intent(
                db,
                task=task,
                summary=(
                    f"[图谱自动派单] 基于高价值节点 `{node.node_key}` ({node.label}) "
                    f"执行横向权限矩阵 (cross_auth_matrix) 与 2 跳邻域验证"
                )[:1800],
                priority=8,
            )
            dispatched_intent_id = intent.id
    return {"triggered": True, "intentId": dispatched_intent_id, "event": payload}


def upsert_edge(
    db: Session,
    *,
    target: str,
    src_node_id: str,
    dst_node_id: str,
    relation: str = "chains_to",
    weight: float = 1.0,
    evidence: str = "",
) -> AttackEdge:
    row = db.execute(
        select(AttackEdge).where(
            AttackEdge.target == target,
            AttackEdge.src_node_id == src_node_id,
            AttackEdge.dst_node_id == dst_node_id,
            AttackEdge.relation == relation,
        )
    ).scalar_one_or_none()
    if row is None:
        row = AttackEdge(
            id=new_id("aedge"),
            target=target,
            src_node_id=src_node_id,
            dst_node_id=dst_node_id,
            relation=relation,
            weight=float(weight),
            evidence=(evidence or "")[:1000],
            created_at=now_utc(),
        )
        db.add(row)
        db.flush()
        return row
    row.weight = float(weight)
    if evidence:
        row.evidence = evidence[:1000]
    db.flush()
    return row


def sync_target_graph(db: Session, *, target: str) -> dict[str, Any]:
    """确定性自动建图：从 ScanFact + Finding + Credential 同步构建攻击图（不依赖 LLM 写黑板）。"""
    clean_target = target.strip()
    norm_host = _normalize_target_match(clean_target)
    nodes_touched = 0
    edges_touched = 0

    # 1. 入口根节点
    entry_node = upsert_node(
        db,
        target=clean_target,
        node_key=f"entry/{_slug(norm_host or clean_target)}",
        kind="entry",
        label=f"外部入口: {clean_target}",
        risk_score=1.0,
        is_entry=True,
        source_kind="auto",
    )
    nodes_touched += 1

    # 2. 目标核心皇冠节点（高危影响落点）
    crown_node: AttackNode | None = None

    def _ensure_crown() -> AttackNode:
        nonlocal crown_node, nodes_touched
        if crown_node is None:
            crown_node = upsert_node(
                db,
                target=clean_target,
                node_key=f"crown/{_slug(norm_host or clean_target)}",
                kind="crown_jewel",
                label=f"核心控制权 / 敏感数据 ({norm_host or clean_target})",
                risk_score=10.0,
                is_crown_jewel=True,
                source_kind="auto",
            )
            nodes_touched += 1
        return crown_node

    fact_nodes: dict[str, AttackNode] = {}
    facts = list(
        db.execute(select(ScanFact).where(ScanFact.target == clean_target)).scalars()
    )
    for fact in facts:
        if fact.category == "ruled-out":
            continue
        kind = {
            "endpoint": "endpoint",
            "credential": "credential",
            "surface": "service",
        }.get(fact.category, "endpoint")
        node = upsert_node(
            db,
            target=clean_target,
            node_key=f"fact/{_slug(fact.fact_key)}",
            kind=kind,
            label=fact.summary[:240] or fact.fact_key,
            risk_score=4.5 if kind == "credential" else 2.5,
            source_kind="scan_fact",
            source_id=fact.id,
            metadata={"factKey": fact.fact_key, "confidence": fact.confidence},
        )
        fact_nodes[fact.fact_key] = node
        nodes_touched += 1
        upsert_edge(
            db,
            target=clean_target,
            src_node_id=entry_node.id,
            dst_node_id=node.id,
            relation="exposes",
            evidence=f"ScanFact {fact.fact_key}",
        )
        edges_touched += 1

    # 3. 凭据库节点（仅元数据，绝不解密 secret_token）
    creds = list(
        db.execute(select(Credential).where(Credential.target == clean_target)).scalars()
    )
    cred_nodes: list[AttackNode] = []
    for cred in creds:
        node = upsert_node(
            db,
            target=clean_target,
            node_key=f"cred/{cred.id}",
            kind="credential",
            label=f"凭据 [{cred.kind}] {cred.username or 'anonymous'}",
            risk_score=6.5,
            source_kind="credential",
            source_id=cred.id,
            metadata={"kind": cred.kind, "username": cred.username},
        )
        cred_nodes.append(node)
        nodes_touched += 1
        upsert_edge(
            db,
            target=clean_target,
            src_node_id=entry_node.id,
            dst_node_id=node.id,
            relation="authenticates",
            evidence=f"Credential {cred.id} ({cred.kind})",
        )
        edges_touched += 1

    # 4. 漏洞发现节点（优先连接匹配端点/凭据 -> 漏洞 -> 皇冠资产）
    findings = list(
        db.execute(
            select(Finding).where(Finding.deleted_at.is_(None))
        ).scalars()
    )
    matched_findings = [
        f
        for f in findings
        if f.target == clean_target
        or (norm_host and norm_host in _normalize_target_match(f.target))
    ]
    for finding in matched_findings:
        base_risk = _SEVERITY_RISK.get(finding.severity, 3.0)
        if finding.verification == "verified" or finding.attestation_sig:
            base_risk = min(10.0, base_risk + 0.5)
        is_high_impact = finding.severity in ("critical", "high") or any(
            kw in f"{finding.category} {finding.title}".lower()
            for kw in _CROWN_CATEGORIES
        )
        vuln_node = upsert_node(
            db,
            target=clean_target,
            node_key=f"vuln/{finding.id}",
            kind="vuln",
            label=f"[{finding.severity.upper()}] {finding.title}",
            risk_score=base_risk,
            is_crown_jewel=False,
            source_kind="finding",
            source_id=finding.id,
            metadata={
                "severity": finding.severity,
                "verification": finding.verification,
                "attested": bool(finding.attestation_sig),
                "seenCount": int(getattr(finding, "seen_count", 1) or 1),
            },
        )
        nodes_touched += 1

        # 尽量挂到匹配的端点节点，否则挂在入口节点
        attached_parent = False
        f_target_low = (finding.target or "").lower()
        for fkey, fnode in fact_nodes.items():
            if fnode.kind in ("endpoint", "service") and (
                fkey.split("/", 1)[-1] in f_target_low
                or fnode.label.lower() in f_target_low
            ):
                upsert_edge(
                    db,
                    target=clean_target,
                    src_node_id=fnode.id,
                    dst_node_id=vuln_node.id,
                    relation="exploits",
                    weight=max(1.0, base_risk / 2.0),
                    evidence=f"Finding {finding.id} ({finding.verification})",
                )
                edges_touched += 1
                attached_parent = True
        if not attached_parent:
            # 若存在凭据且漏洞为越权/认证类，挂到凭据节点上形成多跳链
            if cred_nodes and any(
                kw in f"{finding.category} {finding.title}".lower()
                for kw in ("idor", "bola", "auth", "privilege", "admin")
            ):
                for cn in cred_nodes[:2]:
                    upsert_edge(
                        db,
                        target=clean_target,
                        src_node_id=cn.id,
                        dst_node_id=vuln_node.id,
                        relation="exploits",
                        weight=max(1.0, base_risk / 2.0),
                        evidence=f"Authenticated exploit {finding.id}",
                    )
                    edges_touched += 1
            else:
                upsert_edge(
                    db,
                    target=clean_target,
                    src_node_id=entry_node.id,
                    dst_node_id=vuln_node.id,
                    relation="exploits",
                    weight=max(1.0, base_risk / 2.0),
                    evidence=f"Finding {finding.id} ({finding.verification})",
                )
                edges_touched += 1

        if is_high_impact:
            cj = _ensure_crown()
            upsert_edge(
                db,
                target=clean_target,
                src_node_id=vuln_node.id,
                dst_node_id=cj.id,
                relation="grants",
                weight=base_risk,
                evidence=f"Impact escalation from {finding.id}",
            )
            edges_touched += 1

    db.commit()
    graph = get_attack_graph(db, target=clean_target)
    return {
        "target": clean_target,
        "nodesUpserted": nodes_touched,
        "edgesUpserted": edges_touched,
        "totalPaths": len(graph["paths"]),
        "topChokePoint": graph["chokePoints"][0] if graph["chokePoints"] else None,
    }


def _enumerate_paths_pg_cte(
    db: Session, target: str, max_depth: int = 6, max_paths: int = 200
) -> list[list[str]]:
    """使用 PostgreSQL 原生 `WITH RECURSIVE` 枚举从入口到皇冠节点的无环攻击路径。"""
    sql = text(
        """
        WITH RECURSIVE attack_paths(node_id, path_ids, depth) AS (
            SELECT n.id, ARRAY[n.id]::text[], 0
            FROM attack_nodes n
            WHERE n.target = :target AND n.is_entry = TRUE
            UNION ALL
            SELECT e.dst_node_id, ap.path_ids || e.dst_node_id, ap.depth + 1
            FROM attack_paths ap
            JOIN attack_edges e
              ON e.src_node_id = ap.node_id AND e.target = :target
            WHERE ap.depth < :max_depth
              AND NOT (e.dst_node_id = ANY(ap.path_ids))
        )
        SELECT ap.path_ids
        FROM attack_paths ap
        JOIN attack_nodes dst ON dst.id = ap.node_id
        WHERE dst.target = :target
          AND dst.is_crown_jewel = TRUE
          AND ap.depth > 0
        ORDER BY ap.depth ASC
        LIMIT :max_paths
        """
    )
    rows = db.execute(
        sql, {"target": target, "max_depth": max_depth, "max_paths": max_paths}
    ).all()
    return [list(r[0]) for r in rows]


def _enumerate_paths_python(
    nodes: list[AttackNode],
    edges: list[AttackEdge],
    max_depth: int = 6,
    max_paths: int = 200,
) -> list[list[str]]:
    adj: dict[str, list[str]] = {}
    for e in edges:
        adj.setdefault(e.src_node_id, []).append(e.dst_node_id)
    crowns = {n.id for n in nodes if n.is_crown_jewel}
    entries = [n.id for n in nodes if n.is_entry]
    results: list[list[str]] = []
    queue: deque[list[str]] = deque([[eid] for eid in entries])
    while queue and len(results) < max_paths:
        path = queue.popleft()
        cur = path[-1]
        if len(path) > 1 and cur in crowns:
            results.append(path)
            continue
        if len(path) - 1 >= max_depth:
            continue
        for nxt in adj.get(cur, ()):
            if nxt not in path:
                queue.append([*path, nxt])
    return results


def get_attack_graph(
    db: Session, *, target: str, max_depth: int = 6, top_k_chokepoints: int = 8
) -> dict[str, Any]:
    clean_target = target.strip()
    nodes = list(
        db.execute(
            select(AttackNode)
            .where(AttackNode.target == clean_target)
            .order_by(AttackNode.risk_score.desc(), AttackNode.node_key.asc())
        ).scalars()
    )
    edges = list(
        db.execute(
            select(AttackEdge)
            .where(AttackEdge.target == clean_target)
            .order_by(AttackEdge.created_at.asc())
        ).scalars()
    )
    node_map = {n.id: n for n in nodes}

    dialect = db.bind.dialect.name if db.bind is not None else "sqlite"
    if dialect == "postgresql":
        raw_paths = _enumerate_paths_pg_cte(db, clean_target, max_depth=max_depth)
        engine_name = "postgresql_recursive_cte"
    else:
        raw_paths = _enumerate_paths_python(nodes, edges, max_depth=max_depth)
        engine_name = "python_bfs_fallback"

    paths_out: list[dict[str, Any]] = []
    choke_counts: Counter[str] = Counter()

    for path_ids in raw_paths:
        path_nodes = [node_map[nid] for nid in path_ids if nid in node_map]
        if len(path_nodes) < 2:
            continue
        total_risk = round(sum(n.risk_score for n in path_nodes), 2)
        paths_out.append(
            {
                "nodeIds": [n.id for n in path_nodes],
                "nodeKeys": [n.node_key for n in path_nodes],
                "labels": [n.label for n in path_nodes],
                "hopCount": len(path_nodes) - 1,
                "totalRisk": total_risk,
            }
        )
        # 咽喉点优先统计非纯入口、非纯皇冠的中间/漏洞/凭据节点；若两跳直连则统计非入口节点
        intermediates = [
            n for n in path_nodes if not n.is_entry and not n.is_crown_jewel
        ]
        candidates = intermediates or [n for n in path_nodes if not n.is_entry]
        for cn in candidates:
            choke_counts[cn.id] += 1

    total_paths = len(paths_out)
    chokepoints_out: list[dict[str, Any]] = []
    if total_paths > 0:
        ranked = sorted(
            choke_counts.items(),
            key=lambda kv: (-kv[1], -(node_map[kv[0]].risk_score if kv[0] in node_map else 0.0)),
        )[:top_k_chokepoints]
        for nid, covered in ranked:
            n = node_map.get(nid)
            if n is None:
                continue
            ratio = round(covered / total_paths, 4)
            pct = round(ratio * 100, 1)
            rec = (
                f"优先修复/隔离「{n.label}」（{n.kind}），单点可阻断 "
                f"{covered}/{total_paths} 条攻击链（削减 {pct}% 暴露路径）。"
            )
            chokepoints_out.append(
                {
                    "nodeId": n.id,
                    "nodeKey": n.node_key,
                    "label": n.label,
                    "kind": n.kind,
                    "riskScore": n.risk_score,
                    "pathsCovered": covered,
                    "totalPaths": total_paths,
                    "reductionRatio": ratio,
                    "recommendation": rec,
                }
            )

    return {
        "target": clean_target,
        "nodes": [_serialize_node(n) for n in nodes],
        "edges": [_serialize_edge(e) for e in edges],
        "paths": paths_out,
        "chokePoints": chokepoints_out,
        "engine": engine_name,
    }


def neighborhood_context(
    db: Session, *, target: str, node_key: str, hops: int = 2
) -> dict[str, Any]:
    """提取指定节点 2 跳邻域子图，用于向子 Agent 精准注入最小上下文。"""
    clean_target = target.strip()
    nodes = list(
        db.execute(select(AttackNode).where(AttackNode.target == clean_target)).scalars()
    )
    edges = list(
        db.execute(select(AttackEdge).where(AttackEdge.target == clean_target)).scalars()
    )
    by_id = {n.id: n for n in nodes}
    center = next((n for n in nodes if n.node_key == node_key), None)
    if center is None:
        return {
            "target": clean_target,
            "centerNodeKey": node_key,
            "hops": hops,
            "nodes": [],
            "edges": [],
            "promptSummary": f"未在目标 {clean_target} 攻击图谱中找到节点 {node_key}。",
        }

    undirected: dict[str, list[str]] = {}
    for e in edges:
        undirected.setdefault(e.src_node_id, []).append(e.dst_node_id)
        undirected.setdefault(e.dst_node_id, []).append(e.src_node_id)

    visited: set[str] = {center.id}
    frontier: deque[tuple[str, int]] = deque([(center.id, 0)])
    while frontier:
        cur, dist = frontier.popleft()
        if dist >= hops:
            continue
        for nxt in undirected.get(cur, ()):
            if nxt not in visited:
                visited.add(nxt)
                frontier.append((nxt, dist + 1))

    sub_nodes = [by_id[nid] for nid in visited if nid in by_id]
    sub_edges = [
        e for e in edges if e.src_node_id in visited and e.dst_node_id in visited
    ]
    lines = [
        f"目标 {clean_target} 节点 `{node_key}` 的 {hops} 跳邻域子图（{len(sub_nodes)} 节点 / {len(sub_edges)} 边）："
    ]
    for n in sorted(sub_nodes, key=lambda x: -x.risk_score):
        lines.append(f"- [{n.kind}] `{n.node_key}` ({n.label}) risk={n.risk_score:.1f}")
    for e in sub_edges:
        s = by_id.get(e.src_node_id)
        d = by_id.get(e.dst_node_id)
        if s and d:
            lines.append(f"  * `{s.node_key}` --{e.relation}--> `{d.node_key}`")

    return {
        "target": clean_target,
        "centerNodeKey": node_key,
        "hops": hops,
        "nodes": [_serialize_node(n) for n in sub_nodes],
        "edges": [_serialize_edge(e) for e in sub_edges],
        "promptSummary": "\n".join(lines),
    }


def _serialize_node(n: AttackNode) -> dict[str, Any]:
    return {
        "id": n.id,
        "target": n.target,
        "nodeKey": n.node_key,
        "kind": n.kind,
        "label": n.label,
        "riskScore": n.risk_score,
        "isEntry": n.is_entry,
        "isCrownJewel": n.is_crown_jewel,
        "sourceKind": n.source_kind,
        "sourceId": n.source_id,
        "metadata": n.metadata_json,
        "firstSeenAt": n.first_seen_at,
        "lastSeenAt": n.last_seen_at,
    }


def _serialize_edge(e: AttackEdge) -> dict[str, Any]:
    return {
        "id": e.id,
        "target": e.target,
        "srcNodeId": e.src_node_id,
        "dstNodeId": e.dst_node_id,
        "relation": e.relation,
        "weight": e.weight,
        "evidence": e.evidence,
        "createdAt": e.created_at,
    }
