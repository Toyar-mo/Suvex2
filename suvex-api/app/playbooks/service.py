"""P2-2 攻防经验库脱敏、混合语义召回、从 L2 漏洞蒸馏与 LLM Trace / ROI 统计服务。"""

from __future__ import annotations

import math
import re
from collections import Counter
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.ids import new_id
from app.core.timeutil import now_utc
from app.findings.models import Finding
from app.playbooks.models import AttackPlaybook, LlmTrace

# ── 严格白名单脱敏规则（严防跨客户域名/IP/JWT/Cookie/Flag 泄露）──────────

_RE_JWT = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")
_RE_BEARER = re.compile(r"(?i)(authorization\s*:\s*bearer\s+|bearer\s+)[A-Za-z0-9._~+/=-]{12,}")
_RE_COOKIE_HDR = re.compile(r"(?i)(cookie\s*:\s*)[^\r\n]{6,}")
_RE_SECRET_KV = re.compile(
    r"(?i)\b(api[_-]?key|secret|token|password|passwd|access[_-]?key)\s*[:=]\s*['\"]?[^\s'\",;]{6,}['\"]?"
)
_RE_FLAG = re.compile(r"(?i)\b(?:flag|ctf|dasctf|suvex|htb)\{[^}\r\n]{3,160}\}")
_RE_URL_ORIGIN = re.compile(r"\bhttps?://[A-Za-z0-9._-]+(?::\d+)?")
_RE_IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_RE_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")

_SAFE_PLACEHOLDER_IPS = {"127.0.0.1", "0.0.0.0"}


def sanitize_playbook_text(text: str) -> str:
    """确定性脱敏：在入库前剥离客户域名、IP、凭据、JWT、Cookie 与真实 Flag。"""
    if not text:
        return ""
    s = _RE_FLAG.sub("<REDACTED_FLAG>", text)
    s = _RE_JWT.sub("<REDACTED_JWT>", s)
    s = _RE_BEARER.sub(r"\1<REDACTED_TOKEN>", s)
    s = _RE_COOKIE_HDR.sub(r"\1<REDACTED_COOKIE>", s)
    s = _RE_SECRET_KV.sub(r"\1=<REDACTED_SECRET>", s)
    s = _RE_EMAIL.sub("<REDACTED_EMAIL>", s)
    s = _RE_URL_ORIGIN.sub("<TARGET_ORIGIN>", s)

    def _replace_ip(match: re.Match[str]) -> str:
        ip = match.group(0)
        return ip if ip in _SAFE_PLACEHOLDER_IPS else "<TARGET_IP>"

    s = _RE_IPV4.sub(_replace_ip, s)
    return s.strip()


def _tokenize(text: str) -> list[str]:
    """中英混合词元化（英文/标识符 + 中文双字切分），离线零外部依赖。"""
    low = (text or "").lower()
    ascii_tokens = re.findall(r"[a-z0-9][a-z0-9_.-]{1,}", low)
    cjk_chunks = re.findall(r"[\u4e00-\u9fff]{2,}", low)
    cjk_tokens: list[str] = []
    for chunk in cjk_chunks:
        if len(chunk) <= 4:
            cjk_tokens.append(chunk)
        for i in range(len(chunk) - 1):
            cjk_tokens.append(chunk[i : i + 2])
    return ascii_tokens + cjk_tokens


def create_playbook(
    db: Session,
    *,
    title: str,
    domain: str = "web",
    tech_stack: list[str] | None = None,
    cwe: str | None = None,
    trigger_signals: str = "",
    steps_md: str = "",
    dead_ends_md: str = "",
    tools_used: list[str] | None = None,
    verified_count: int = 1,
    source_finding_id: str | None = None,
) -> AttackPlaybook:
    now = now_utc()
    clean_title = sanitize_playbook_text(title)[:240]
    clean_signals = sanitize_playbook_text(trigger_signals)[:2000]
    clean_steps = sanitize_playbook_text(steps_md)[:12000]
    clean_tech = [
        sanitize_playbook_text(t)[:60] for t in (tech_stack or []) if str(t).strip()
    ][:20]
    from app.playbooks.embeddings import embed_text

    emb = embed_text(f"{clean_title} {domain} {cwe or ''} {' '.join(clean_tech)} {clean_signals} {clean_steps[:800]}")
    row = AttackPlaybook(
        id=new_id("pbk"),
        title=clean_title,
        domain=(domain or "web").strip().lower(),
        tech_stack=clean_tech,
        cwe=(cwe or "").strip().upper()[:32] or None,
        trigger_signals=clean_signals,
        steps_md=clean_steps,
        dead_ends_md=sanitize_playbook_text(dead_ends_md)[:4000],
        tools_used=[
            re.sub(r"[^A-Za-z0-9_.-]+", "", str(t))[:60]
            for t in (tools_used or [])
            if str(t).strip()
        ][:20],
        verified_count=max(0, int(verified_count)),
        success_rate=1.0 if verified_count > 0 else 0.0,
        source_finding_id=source_finding_id,
        sanitized=True,
        embedding_json=emb,
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def list_playbooks(
    db: Session, *, domain: str | None = None, limit: int = 50
) -> list[AttackPlaybook]:
    stmt = select(AttackPlaybook).order_by(
        AttackPlaybook.verified_count.desc(), AttackPlaybook.updated_at.desc()
    )
    if domain:
        stmt = stmt.where(AttackPlaybook.domain == domain.strip().lower())
    return list(db.execute(stmt.limit(limit)).scalars())


def delete_playbook(db: Session, playbook_id: str) -> bool:
    row = db.get(AttackPlaybook, playbook_id)
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True


def distill_from_finding(db: Session, finding_id: str) -> AttackPlaybook | None:
    """从单条漏洞（及其 ProofBundle）一键蒸馏出脱敏可复用 AttackPlaybook。"""
    finding = db.get(Finding, finding_id)
    if finding is None or finding.deleted_at is not None:
        return None
    bundle = finding.proof_bundle if isinstance(finding.proof_bundle, dict) else None
    tools: list[str] = []
    if bundle:
        kind = str(bundle.get("kind") or "")
        if kind == "cross_identity_diff":
            tools.extend(["cross_auth_matrix", "verify_http"])
        elif kind == "oob_callback":
            tools.extend(["stage_oob", "verify_http"])
        else:
            tools.append("verify_http")

    steps_parts = [
        f"### 适用漏洞模式\n- 类别: {finding.category}\n- 严重度: {finding.severity}",
        f"### 检测与推理思路\n{finding.detail_reasoning or finding.detail_description}",
    ]
    if bundle:
        steps_parts.append(
            f"### 确定性验证原语\n- ProofBundle 类型: `{bundle.get('kind', 'http_replay')}`\n"
            f"- 目标形态: `{bundle.get('method', 'GET')} {bundle.get('url', '<TARGET_ORIGIN>/...')}`"
        )
    if finding.remediation:
        steps_parts.append(f"### 对应修复与防回归要点\n{finding.remediation}")

    domain = "api" if "/api" in (finding.target or "").lower() else "web"
    return create_playbook(
        db,
        title=f"{finding.category}: {finding.title}",
        domain=domain,
        tech_stack=[finding.category],
        cwe=getattr(finding, "cwe", None),
        trigger_signals=f"{finding.category} {finding.title} {(finding.detail_description or '')[:300]}",
        steps_md="\n\n".join(steps_parts),
        dead_ends_md="",
        tools_used=tools,
        verified_count=1 if (finding.verification == "verified" or finding.attestation_sig) else 0,
        source_finding_id=finding.id,
    )


def recall_playbooks(
    db: Session,
    *,
    query: str,
    domain: str | None = None,
    cwe: str | None = None,
    tech_stack: list[str] | None = None,
    limit: int = 5,
) -> dict[str, Any]:
    """混合检索：CWE 精确匹配 + 技术栈交集 + TF-IDF 词元余弦 + 实证频次加权。"""
    rows = list(db.execute(select(AttackPlaybook)).scalars())
    q_tokens = Counter(_tokenize(query))
    q_cwe = (cwe or "").strip().upper()
    q_tech = {t.strip().lower() for t in (tech_stack or []) if t.strip()}
    q_domain = (domain or "").strip().lower()

    # 计算语料 IDF
    doc_tokens_map: dict[str, Counter[str]] = {}
    df: Counter[str] = Counter()
    for r in rows:
        corpus = " ".join(
            [
                r.title,
                r.domain,
                r.cwe or "",
                " ".join(r.tech_stack or []),
                r.trigger_signals,
                r.steps_md[:1500],
            ]
        )
        toks = Counter(_tokenize(corpus))
        doc_tokens_map[r.id] = toks
        for tok in toks:
            df[tok] += 1

    from app.playbooks.embeddings import cosine_similarity, embed_text

    q_vec = embed_text(f"{query} {q_domain} {q_cwe} {' '.join(sorted(q_tech))}")
    total_docs = max(1, len(rows))
    scored: list[tuple[float, list[str], AttackPlaybook]] = []

    for r in rows:
        reasons: list[str] = []
        score = 0.0
        if q_domain and r.domain in (q_domain, "generic"):
            score += 0.25 if r.domain == q_domain else 0.12
            reasons.append(f"domain:{r.domain}")
        if q_cwe and r.cwe and r.cwe.upper() == q_cwe:
            score += 0.45
            reasons.append(f"cwe:{r.cwe}")
        r_tech = {str(t).strip().lower() for t in (r.tech_stack or [])}
        overlap_tech = q_tech & r_tech
        if overlap_tech:
            score += 0.25 * min(1.0, len(overlap_tech) / max(1, len(q_tech)))
            reasons.append(f"tech:{','.join(sorted(overlap_tech))}")

        # 向量余弦召回（pgvector / 离线确定性 128 维语义向量；旧数据缺省时按正文即时补算）
        r_vec = (
            r.embedding_json
            if isinstance(r.embedding_json, list) and r.embedding_json
            else embed_text(
                f"{r.title} {r.domain} {r.cwe} {' '.join(r.tech_stack or [])} {r.trigger_signals} {r.steps_md[:600]}"
            )
        )
        if r_vec:
            v_sim = cosine_similarity(q_vec, r_vec)
            if v_sim > 0.15:
                score += v_sim * 0.5
                reasons.append(f"vector:{v_sim:.2f}")

        # TF-IDF 余弦相似度
        d_toks = doc_tokens_map[r.id]
        if q_tokens and d_toks:
            dot = 0.0
            q_norm = 0.0
            d_norm = 0.0
            for tok, qcnt in q_tokens.items():
                idf = math.log((total_docs + 1) / (df.get(tok, 0) + 1)) + 1.0
                qw = qcnt * idf
                q_norm += qw * qw
                if tok in d_toks:
                    dw = d_toks[tok] * idf
                    dot += qw * dw
            for tok, dcnt in d_toks.items():
                idf = math.log((total_docs + 1) / (df.get(tok, 0) + 1)) + 1.0
                dw = dcnt * idf
                d_norm += dw * dw
            if q_norm > 0 and d_norm > 0:
                cos = dot / (math.sqrt(q_norm) * math.sqrt(d_norm))
                if cos > 0.01:
                    score += cos * 0.8
                    reasons.append(f"semantic:{cos:.2f}")

        if score <= 0.0:
            continue
        # 实证次数温和加权（避免高频旧卡垄断）
        score += min(0.2, 0.04 * math.log1p(max(0, r.verified_count)))
        scored.append((round(score, 4), reasons, r))

    scored.sort(key=lambda item: (-item[0], -item[2].verified_count))
    top = scored[:limit]

    prompt_lines: list[str] = []
    if top:
        prompt_lines.append("## 历史脱敏攻防经验召回（AttackPlaybook）")
        for idx, (sc, reasons, pb) in enumerate(top, 1):
            prompt_lines.append(
                f"{idx}. **{pb.title}** [{pb.domain}{'/' + pb.cwe if pb.cwe else ''}] "
                f"(score={sc:.2f}, verified={pb.verified_count}, {', '.join(reasons)})"
            )
            prompt_lines.append(f"   - 工具: {', '.join(pb.tools_used) or '通用'}")
            prompt_lines.append(f"   - 要点: {pb.steps_md[:280].replace(chr(10), ' ')}")
            if pb.dead_ends_md:
                prompt_lines.append(f"   - 避坑: {pb.dead_ends_md[:180].replace(chr(10), ' ')}")

    return {
        "query": query,
        "hits": [
            {
                "playbook": serialize_playbook(pb),
                "score": sc,
                "matchedReasons": reasons,
            }
            for sc, reasons, pb in top
        ],
        "promptBlock": "\n".join(prompt_lines),
    }


def serialize_playbook(pb: AttackPlaybook) -> dict[str, Any]:
    return {
        "id": pb.id,
        "title": pb.title,
        "domain": pb.domain,
        "techStack": list(pb.tech_stack or []),
        "cwe": pb.cwe,
        "triggerSignals": pb.trigger_signals,
        "stepsMd": pb.steps_md,
        "deadEndsMd": pb.dead_ends_md,
        "toolsUsed": list(pb.tools_used or []),
        "verifiedCount": pb.verified_count,
        "successRate": pb.success_rate,
        "sourceFindingId": pb.source_finding_id,
        "sanitized": pb.sanitized,
        "createdAt": pb.created_at,
        "updatedAt": pb.updated_at,
    }


# ── LLM Trace 记录与 Model ROI（$/Verified-Finding）──────────────────────

# 常见模型每百万 token 参考价（USD，输入/输出），未知模型按保守均值估算
_MODEL_PRICE_PER_1M: tuple[tuple[str, float, float], ...] = (
    ("claude-3-7-sonnet", 3.0, 15.0),
    ("claude-sonnet-4", 3.0, 15.0),
    ("claude-3-5-haiku", 0.8, 4.0),
    ("claude-opus", 15.0, 75.0),
    ("gpt-4o-mini", 0.15, 0.60),
    ("gpt-4o", 2.5, 10.0),
    ("o3-mini", 1.1, 4.4),
    ("deepseek-reasoner", 0.55, 2.19),
    ("deepseek-chat", 0.27, 1.10),
    ("gemini-2.5-pro", 1.25, 10.0),
    ("gemini-2.5-flash", 0.15, 0.60),
    ("qwen", 0.30, 1.20),
)


def estimate_cost_usd(
    model_name: str,
    prompt_tokens: int,
    completion_tokens: int,
    cached_tokens: int = 0,
) -> float:
    low = (model_name or "").lower()
    in_price, out_price = 1.0, 4.0
    for prefix, ip, op in _MODEL_PRICE_PER_1M:
        if prefix in low:
            in_price, out_price = ip, op
            break
    billable_prompt = max(0, prompt_tokens - cached_tokens)
    cached_discount = cached_tokens * 0.1
    cost = ((billable_prompt + cached_discount) / 1_000_000.0) * in_price + (
        max(0, completion_tokens) / 1_000_000.0
    ) * out_price
    return round(cost, 6)


def record_llm_trace(
    db: Session,
    *,
    run_kind: str,
    run_id: str | None,
    provider_name: str,
    model_name: str,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    cached_tokens: int = 0,
    latency_ms: int = 0,
    status: str = "ok",
    cost_usd: float | None = None,
) -> LlmTrace:
    final_cost = (
        float(cost_usd)
        if cost_usd is not None
        else estimate_cost_usd(model_name, prompt_tokens, completion_tokens, cached_tokens)
    )
    row = LlmTrace(
        id=new_id("trc"),
        run_kind=run_kind[:32],
        run_id=run_id[:64] if run_id else None,
        provider_name=(provider_name or "unknown")[:120],
        model_name=(model_name or "unknown")[:160],
        prompt_tokens=max(0, int(prompt_tokens)),
        completion_tokens=max(0, int(completion_tokens)),
        cached_tokens=max(0, int(cached_tokens)),
        cost_usd=final_cost,
        latency_ms=max(0, int(latency_ms)),
        status=status if status in ("ok", "error", "timeout", "cancelled") else "ok",
        created_at=now_utc(),
    )
    db.add(row)
    db.flush()
    return row


def model_roi_summary(db: Session, *, window_days: int = 30) -> dict[str, Any]:
    """按模型聚合调用次数、缓存命中率、成本与单位实证漏洞成本（$/Verified-Finding）。"""
    since = now_utc() - timedelta(days=max(1, window_days))
    traces = list(
        db.execute(select(LlmTrace).where(LlmTrace.created_at >= since)).scalars()
    )
    verified_total = int(
        db.scalar(
            select(func.count())
            .select_from(Finding)
            .where(
                Finding.deleted_at.is_(None),
                Finding.verification == "verified",
                Finding.discovered_at >= since,
            )
        )
        or 0
    )

    buckets: dict[tuple[str, str], dict[str, Any]] = {}
    for t in traces:
        key = (t.model_name or "unknown", t.provider_name or "unknown")
        b = buckets.setdefault(
            key,
            {
                "modelName": key[0],
                "providerName": key[1],
                "totalCalls": 0,
                "promptTokens": 0,
                "completionTokens": 0,
                "cachedTokens": 0,
                "totalCostUsd": 0.0,
                "latencySum": 0,
            },
        )
        b["totalCalls"] += 1
        b["promptTokens"] += t.prompt_tokens
        b["completionTokens"] += t.completion_tokens
        b["cachedTokens"] += t.cached_tokens
        b["totalCostUsd"] += t.cost_usd
        b["latencySum"] += t.latency_ms

    models_out: list[dict[str, Any]] = []
    total_calls = len(traces)
    total_cost = round(sum(t.cost_usd for t in traces), 6)

    for b in sorted(buckets.values(), key=lambda x: (-x["totalCostUsd"], -x["totalCalls"])):
        calls = max(1, b["totalCalls"])
        p_toks = b["promptTokens"]
        cache_ratio = round(b["cachedTokens"] / p_toks, 4) if p_toks > 0 else 0.0
        cost = round(b["totalCostUsd"], 6)
        # 按模型调用占比分摊窗口内实证发现数，用于横向比较模型 ROI
        share = b["totalCalls"] / max(1, total_calls)
        attributed_verified = int(round(verified_total * share)) if verified_total > 0 else 0
        usd_per_v = round(cost / attributed_verified, 4) if attributed_verified > 0 else None
        models_out.append(
            {
                "modelName": b["modelName"],
                "providerName": b["providerName"],
                "totalCalls": b["totalCalls"],
                "promptTokens": b["promptTokens"],
                "completionTokens": b["completionTokens"],
                "cachedTokens": b["cachedTokens"],
                "cacheHitRatio": cache_ratio,
                "totalCostUsd": cost,
                "avgLatencyMs": int(b["latencySum"] / calls),
                "verifiedFindings": attributed_verified,
                "usdPerVerifiedFinding": usd_per_v,
            }
        )

    return {
        "windowDays": window_days,
        "totalCalls": total_calls,
        "totalCostUsd": total_cost,
        "totalVerifiedFindings": verified_total,
        "models": models_out,
    }
