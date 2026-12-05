"""Wave 2：容器内透明 MITM 代理（mitmdump）与 80% 流量自动建图引擎。

零外部组件（无需独立 Caido/Burp 服务）：
- 在沙箱容器内按需拉起轻量 `mitmdump`（监听 `127.0.0.1:8088`），通过极简 addon 脚本
  把非静态 HTTP/HTTPS 流量写入 `/work/persist/.mitm/flows.jsonl`（自动跳过图片/字体/CSS/JS）；
- 提供 `proxy_search` / `proxy_get` / `proxy_replay` 工具；
- 提供 `ingest_flows_to_attack_graph(db, target, flows)` 确定性解析流量端点与鉴权头形态，
  自动写入 PostgreSQL `attack_nodes` / `attack_edges`（彻底绕开“模型不爱写黑板”的痛点）。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from app.attack_graph import service as ag_service

_STATIC_EXT_RE = re.compile(
    r"\.(?:png|jpe?g|gif|webp|svg|ico|woff2?|ttf|eot|css|map|mp4|webm|pdf)(?:\?|$)",
    re.I,
)

#: 注入沙箱容器运行的轻量 mitmdump addon 脚本（仅记录 API/动态请求，脱敏敏感凭据值）。
MITM_ADDON_SCRIPT = """\
import json, os, re, time, uuid
STATIC_RE = re.compile(r"\\.(?:png|jpe?g|gif|webp|svg|ico|woff2?|ttf|eot|css|map)(?:\\?|$)", re.I)
LOG_PATH = "/work/persist/.mitm/flows.jsonl"
os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
REDACT_HDRS = {"authorization", "cookie", "set-cookie", "x-api-key"}

def response(flow):
    url = flow.request.pretty_url
    if STATIC_RE.search(flow.request.path):
        return
    req_hdrs = {k: ("<REDACTED>" if k.lower() in REDACT_HDRS else v[:200]) for k, v in flow.request.headers.items()}
    rec = {
        "id": uuid.uuid4().hex[:12],
        "ts": time.time(),
        "method": flow.request.method,
        "url": url[:600],
        "host": flow.request.pretty_host,
        "path": flow.request.path.split("?", 1)[0][:240],
        "queryKeys": list(flow.request.query.keys())[:20],
        "statusCode": flow.response.status_code if flow.response else 0,
        "contentType": (flow.response.headers.get("content-type", "") if flow.response else "")[:80],
        "reqHeaders": req_hdrs,
        "authScheme": "bearer" if "authorization" in {k.lower() for k in flow.request.headers.keys()} else ("cookie" if "cookie" in {k.lower() for k in flow.request.headers.keys()} else "none"),
        "respBytes": len(flow.response.raw_content or b"") if flow.response else 0,
        "respPreview": ((flow.response.get_text(strict=False) or "")[:800] if flow.response else ""),
    }
    with open(LOG_PATH, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\\n")
"""


def is_static_asset_path(path: str) -> bool:
    return bool(_STATIC_EXT_RE.search(path or ""))


def load_flows(flows_path: Path, *, limit: int = 200) -> list[dict[str, Any]]:
    if not flows_path.exists():
        return []
    rows: list[dict[str, Any]] = []
    try:
        for line in flows_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if isinstance(obj, dict):
                    rows.append(obj)
            except ValueError:
                continue
    except OSError:
        return []
    if limit <= 0:
        return []
    return rows[-limit:]


def search_flows(
    flows: list[dict[str, Any]],
    *,
    query: str = "",
    method: str = "",
    status_code: int | None = None,
    limit: int = 30,
) -> list[dict[str, Any]]:
    q = (query or "").strip().lower()
    m = (method or "").strip().upper()
    out: list[dict[str, Any]] = []
    for f in reversed(flows):
        if m and str(f.get("method") or "").upper() != m:
            continue
        if status_code is not None and int(f.get("statusCode") or 0) != status_code:
            continue
        if q:
            hay = f"{f.get('url', '')} {f.get('path', '')} {f.get('respPreview', '')}".lower()
            if q not in hay:
                continue
        out.append(f)
        if len(out) >= max(1, min(limit, 100)):
            break
    return out


def ingest_flows_to_attack_graph(
    db: Session,
    *,
    target: str,
    flows: list[dict[str, Any]],
) -> dict[str, int]:
    """确定性 80% 自动建图：将 MITM 截获的动态端点与鉴权形态直接落入 `attack_nodes` / `attack_edges`。"""
    clean_target = target.strip()
    if not clean_target:
        return {"nodes": 0, "edges": 0}

    entry = ag_service.upsert_node(
        db,
        target=clean_target,
        node_key=f"entry/{ag_service._slug(ag_service._normalize_target_match(clean_target))}",
        kind="entry",
        label=f"外部入口: {clean_target}",
        risk_score=1.0,
        is_entry=True,
        source_kind="mitm",
    )

    nodes_n = 0
    edges_n = 0
    seen_eps: set[str] = set()
    for f in flows:
        if not isinstance(f, dict):
            continue
        path = str(f.get("path") or "").strip()
        if not path or is_static_asset_path(path):
            continue
        method = str(f.get("method") or "GET").upper()
        ep_slug = ag_service._slug(f"{method}-{path}")
        if ep_slug in seen_eps:
            continue
        seen_eps.add(ep_slug)
        auth_scheme = str(f.get("authScheme") or "none")
        try:
            status_code = int(f.get("statusCode") or 0)
        except (TypeError, ValueError):
            status_code = 0
        raw_qkeys = f.get("queryKeys")
        qkeys = list(raw_qkeys) if isinstance(raw_qkeys, (list, tuple)) else []
        risk = 3.5 if auth_scheme != "none" else 2.0
        if any(k in path.lower() for k in ("admin", "debug", "upload", "export", "graphql", "internal")):
            risk += 2.0
        ep_node = ag_service.upsert_node(
            db,
            target=clean_target,
            node_key=f"mitm/{ep_slug}",
            kind="endpoint",
            label=f"{method} {path} ({status_code}, auth={auth_scheme})",
            risk_score=min(9.0, risk),
            source_kind="mitm",
            metadata={
                "method": method,
                "path": path,
                "statusCode": status_code,
                "authScheme": auth_scheme,
                "queryKeys": qkeys[:12],
            },
        )
        nodes_n += 1
        if ep_node.risk_score >= 8.0:
            ag_service.dispatch_high_value_node_event(db, node=ep_node)
        ag_service.upsert_edge(
            db,
            target=clean_target,
            src_node_id=entry.id,
            dst_node_id=ep_node.id,
            relation="exposes",
            evidence=f"MITM flow {f.get('id', '')} ({status_code})",
        )
        edges_n += 1

    db.commit()
    return {"nodes": nodes_n, "edges": edges_n}


def start_mitm_command() -> str:
    """返回在沙箱容器内幂等启动轻量 mitmdump 的 shell 命令片段。"""
    escaped = MITM_ADDON_SCRIPT.replace("'", "'\"'\"'")
    return (
        "mkdir -p /work/persist/.mitm && "
        f"printf '%s' '{escaped}' > /work/persist/.mitm/addon.py && "
        "(pgrep -f 'mitmdump.*8088' >/dev/null 2>&1 || "
        "(command -v mitmdump >/dev/null 2>&1 && "
        "nohup mitmdump -q -p 8088 --listen-host 127.0.0.1 -s /work/persist/.mitm/addon.py "
        ">/work/persist/.mitm/mitm.log 2>&1 &))"
    )


def format_flow_detail(flow: dict[str, Any]) -> str:
    parsed = urlparse(str(flow.get("url") or ""))
    return (
        f"Flow `{flow.get('id')}`: {flow.get('method')} {parsed.path or flow.get('path')} "
        f"-> HTTP {flow.get('statusCode')} ({flow.get('respBytes', 0)}B, auth={flow.get('authScheme', 'none')})\n"
        f"URL: {flow.get('url')}\n"
        f"Headers: {json.dumps(flow.get('reqHeaders') or {}, ensure_ascii=False)}\n"
        f"Response Preview:\n{flow.get('respPreview') or '(empty)'}"
    )
