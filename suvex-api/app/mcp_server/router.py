"""P2-3 Suvex 2 双向 Streamable-HTTP MCP Server (`POST /api/v1/mcp`)。

支持 JSON-RPC 2.0 协议（`2024-11-05`）：
- `initialize`
- `notifications/initialized`
- `tools/list`
- `tools/call`

安全纪律：
- 严格复用 Suvex 2 既有的 `Bearer svx_...` / 会话鉴权（`require_read`），
  涉及写操作/发包的工具（如 `suvex_verify_finding`）额外校验 `scan` 权限；
- 绝不暴露任意 Shell 或明文凭据，仅暴露 5 个高价值受控工具。
"""

from __future__ import annotations

import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.attack_graph import service as ag_service
from app.auth.deps import Identity, require_read
from app.core.db import get_db
from app.core.security import scope_allows
from app.findings import proof_validator
from app.findings.models import Finding
from app.playbooks import service as pb_service
from app.schedules.pr_diff import analyze_pr_diff

router = APIRouter(prefix="/mcp", tags=["双向 MCP Server"])

MCP_PROTOCOL_VERSION = "2024-11-05"

_MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "suvex_list_findings",
        "description": "查询 Suvex 2 漏洞发现列表（支持按 severity / verification / status 筛选）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "severity": {"type": "string", "description": "critical|high|medium|low|info"},
                "verification": {"type": "string", "description": "verified|partial|none"},
                "status": {"type": "string", "description": "new|confirmed|fixed|retesting|closed|false_positive"},
                "limit": {"type": "integer", "default": 20, "minimum": 1, "maximum": 100},
            },
        },
    },
    {
        "name": "suvex_verify_finding",
        "description": "对指定漏洞执行 0-Token 确定性 ProofBundle 重放验证，通过则自动签发 L2 签章（需要 scan 权限）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "finding_id": {"type": "string", "description": "漏洞 ID"},
            },
            "required": ["finding_id"],
        },
    },
    {
        "name": "suvex_attack_chokepoints",
        "description": "基于 PostgreSQL 递归 CTE 计算目标的主动攻击路径与 Top-K 咽喉修复点（Choke Points）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "目标资产标识（如 https://app.example.com）"},
                "sync_first": {"type": "boolean", "default": False, "description": "是否在计算前同步最新黑板与漏洞"},
            },
            "required": ["target"],
        },
    },
    {
        "name": "suvex_recall_playbooks",
        "description": "从 Suvex 2 脱敏攻防经验库（AttackPlaybook）中按关键词、领域与 CWE 召回可复用方法卡。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "查询关键词或技术栈描述"},
                "domain": {"type": "string", "description": "web|api|ad|ctf|ir|cloud|generic"},
                "cwe": {"type": "string", "description": "例如 CWE-89"},
                "limit": {"type": "integer", "default": 5, "minimum": 1, "maximum": 20},
            },
            "required": ["query"],
        },
    },
    {
        "name": "suvex_analyze_pr_diff",
        "description": "解析 Git Unified Diff，自动提取新增路由、鉴权改动与危险 Sink 并生成增量微渗透计划。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff_text": {"type": "string", "description": "Unified Diff 文本"},
                "pr_title": {"type": "string", "default": ""},
                "base_url": {"type": "string", "default": ""},
            },
            "required": ["diff_text"],
        },
    },
]


def _jsonrpc_ok(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _jsonrpc_err(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def _tool_text(payload: Any, *, is_error: bool = False) -> dict[str, Any]:
    text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False, indent=2, default=str)
    return {
        "content": [{"type": "text", "text": text}],
        "isError": is_error,
    }


@router.post("", summary="Suvex 2 双向 MCP Server JSON-RPC 2.0 端点")
def mcp_rpc(
    body: dict[str, Any],
    identity: Annotated[Identity, Depends(require_read)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    req_id = body.get("id")
    method = str(body.get("method") or "")
    params = body.get("params") if isinstance(body.get("params"), dict) else {}

    if method == "initialize":
        return _jsonrpc_ok(
            req_id,
            {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "suvex2-mcp", "version": "2.3.0"},
            },
        )
    if method == "notifications/initialized":
        return _jsonrpc_ok(req_id, {"ok": True})
    if method == "tools/list":
        return _jsonrpc_ok(req_id, {"tools": _MCP_TOOLS})
    if method != "tools/call":
        return _jsonrpc_err(req_id, -32601, f"Unsupported MCP method: {method}")

    tool_name = str(params.get("name") or "")
    args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}

    if tool_name == "suvex_list_findings":
        stmt = select(Finding).where(Finding.deleted_at.is_(None))
        if args.get("severity"):
            stmt = stmt.where(Finding.severity == str(args["severity"]))
        if args.get("verification"):
            stmt = stmt.where(Finding.verification == str(args["verification"]))
        if args.get("status"):
            stmt = stmt.where(Finding.status == str(args["status"]))
        try:
            limit = max(1, min(100, int(args.get("limit") or 20)))
        except (TypeError, ValueError):
            return _jsonrpc_ok(req_id, _tool_text("limit 必须为整数", is_error=True))
        rows = list(db.execute(stmt.order_by(Finding.discovered_at.desc()).limit(limit)).scalars())
        items = [
            {
                "id": f.id,
                "severity": f.severity,
                "category": f.category,
                "title": f.title,
                "target": f.target,
                "verification": f.verification,
                "status": f.status,
                "seenCount": int(getattr(f, "seen_count", 1) or 1),
                "attested": bool(f.attestation_sig),
            }
            for f in rows
        ]
        return _jsonrpc_ok(req_id, _tool_text({"count": len(items), "items": items}))

    if tool_name == "suvex_verify_finding":
        if not scope_allows(identity.scopes, "scan"):
            return _jsonrpc_ok(
                req_id,
                _tool_text("权限不足：调用 suvex_verify_finding 需要 scan 权限。", is_error=True),
            )
        fid = str(args.get("finding_id") or "").strip()
        finding = db.get(Finding, fid)
        if finding is None or finding.deleted_at is not None:
            return _jsonrpc_ok(req_id, _tool_text(f"未找到漏洞 {fid}", is_error=True))
        if not finding.proof_bundle:
            return _jsonrpc_ok(req_id, _tool_text(f"漏洞 {fid} 尚未配置 ProofBundle", is_error=True))
        try:
            res = proof_validator.verify_proof_bundle(db, finding, finding.proof_bundle)
            db.commit()
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            return _jsonrpc_ok(
                req_id,
                _tool_text(f"复测执行失败：{getattr(exc, 'message', None) or exc}", is_error=True),
            )
        return _jsonrpc_ok(req_id, _tool_text(res))

    if tool_name == "suvex_attack_chokepoints":
        target = str(args.get("target") or "").strip()
        if not target:
            return _jsonrpc_ok(req_id, _tool_text("缺少必填参数 target", is_error=True))
        if bool(args.get("sync_first")):
            if scope_allows(identity.scopes, "scan"):
                ag_service.sync_target_graph(db, target=target)
        graph = ag_service.get_attack_graph(db, target=target)
        return _jsonrpc_ok(
            req_id,
            _tool_text(
                {
                    "target": graph["target"],
                    "engine": graph["engine"],
                    "nodeCount": len(graph["nodes"]),
                    "edgeCount": len(graph["edges"]),
                    "totalPaths": len(graph["paths"]),
                    "chokePoints": graph["chokePoints"],
                }
            ),
        )

    if tool_name == "suvex_recall_playbooks":
        query = str(args.get("query") or "").strip()
        if not query:
            return _jsonrpc_ok(req_id, _tool_text("缺少必填参数 query", is_error=True))
        try:
            pb_limit = max(1, min(20, int(args.get("limit") or 5)))
        except (TypeError, ValueError):
            return _jsonrpc_ok(req_id, _tool_text("limit 必须为整数", is_error=True))
        raw_domain = args.get("domain")
        raw_cwe = args.get("cwe")
        res = pb_service.recall_playbooks(
            db,
            query=query,
            domain=str(raw_domain).strip() if raw_domain is not None else None,
            cwe=str(raw_cwe).strip() if raw_cwe is not None else None,
            limit=pb_limit,
        )
        return _jsonrpc_ok(req_id, _tool_text(res))

    if tool_name == "suvex_analyze_pr_diff":
        diff_text = str(args.get("diff_text") or "")
        if not diff_text.strip():
            return _jsonrpc_ok(req_id, _tool_text("缺少必填参数 diff_text", is_error=True))
        res = analyze_pr_diff(
            diff_text,
            pr_title=str(args.get("pr_title") or ""),
            base_url=str(args.get("base_url") or ""),
        )
        return _jsonrpc_ok(req_id, _tool_text(res))

    return _jsonrpc_err(req_id, -32602, f"Unknown MCP tool: {tool_name}")
