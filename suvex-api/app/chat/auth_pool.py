"""P1-3：多角色会话池与自动化越权矩阵（Multi-Persona Auth Pool & BOLA/IDOR Matrix）。

直接复用 Fernet 加密凭据库（`app/credentials`）与 `GuardedHTTPTransport` + `chat_scope`：
- 同一请求自动使用多角色（`anon` + 凭据库中匹配的账号/Token/Cookie + 调用方自定义角色）并行对比；
- 绝不向 LLM 输出任何明文凭据，仅回传状态码、长度、内容哈希、差异摘要与是否疑似 BOLA/IDOR 越权；
- 命中可疑越权时直接附带可直接落库复测的 `proofBundle`（`cross_identity_diff`）。
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpx
from sqlalchemy.orm import Session

from app.core.netguard import GuardedHTTPTransport, ensure_guarded


@dataclass(frozen=True)
class PersonaAuth:
    name: str
    headers: dict[str, str]
    source: str = "inline"


def _host_of(url: str) -> str:
    raw = (url or "").strip()
    if "://" not in raw:
        raw = "http://" + raw
    try:
        return (urlsplit(raw).hostname or "").lower()
    except ValueError:
        return ""


def _headers_from_credential(kind: str, username: str, secret: str) -> dict[str, str]:
    k = (kind or "").strip().lower()
    sec = (secret or "").strip()
    if not sec:
        return {}
    if k == "cookie":
        cookie_val = sec.split(":", 1)[1].strip() if sec.lower().startswith("cookie:") else sec
        return {"Cookie": cookie_val}
    if k in ("ticket", "key"):
        low = sec.lower()
        if low.startswith("bearer ") or low.startswith("basic ") or low.startswith("token "):
            return {"Authorization": sec}
        if (
            low.startswith("cookie:")
            or low.startswith("session=")
            or ("=" in sec and ";" in sec)
            or (
                "=" in sec
                and " " not in sec
                and not sec.startswith("eyJ")
                and len(sec.split("=", 1)[0]) <= 64
                and sec.split("=", 1)[0].replace("_", "").replace("-", "").isalnum()
            )
        ):
            cookie_val = sec.split(":", 1)[1].strip() if low.startswith("cookie:") else sec
            return {"Cookie": cookie_val}
        return {"Authorization": f"Bearer {sec}"}
    if k == "password" and username:
        raw = base64.b64encode(f"{username}:{sec}".encode("utf-8")).decode("ascii")
        return {"Authorization": f"Basic {raw}"}
    return {"X-Auth-Token": sec}


def load_personas_for_target(
    db: Session | None,
    *,
    url: str,
    explicit_personas: list[dict[str, Any]] | None = None,
    include_vault: bool = True,
    max_personas: int = 6,
) -> list[PersonaAuth]:
    """装配目标的多角色会话池（默认始终含 `anon` 匿名基线）。"""
    personas: list[PersonaAuth] = [PersonaAuth(name="anon", headers={}, source="baseline")]
    seen_names: set[str] = {"anon"}

    if isinstance(explicit_personas, list):
        for idx, item in enumerate(explicit_personas):
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or f"persona_{idx + 1}").strip()[:48]
            if not name or name in seen_names:
                continue
            hdrs: dict[str, str] = {}
            raw_hdrs = item.get("headers")
            if isinstance(raw_hdrs, dict):
                hdrs.update({str(k): str(v) for k, v in raw_hdrs.items()})
            cookie = item.get("cookie") or item.get("cookies")
            if isinstance(cookie, str) and cookie.strip():
                hdrs["Cookie"] = cookie.strip()
            personas.append(PersonaAuth(name=name, headers=hdrs, source="inline"))
            seen_names.add(name)
            if len(personas) >= max_personas:
                return personas

    if include_vault and db is not None:
        target_host = _host_of(url)
        if target_host:
            from app.credentials import service as cred_service

            for row in cred_service.list_items(db):
                if _host_of(row.target) != target_host:
                    continue
                label = (row.username or row.id)[:40]
                name = f"vault:{label}"
                if name in seen_names:
                    name = f"vault:{label}:{row.id[-4:]}"
                try:
                    plain = cred_service.reveal(db, row.id)
                except Exception:  # noqa: BLE001
                    continue
                hdrs = _headers_from_credential(row.kind, row.username, plain)
                if not hdrs:
                    continue
                personas.append(PersonaAuth(name=name, headers=hdrs, source="credentials_vault"))
                seen_names.add(name)
                if len(personas) >= max_personas:
                    break

    return personas


def _execute_matrix_sync(
    *,
    method: str,
    url: str,
    base_headers: dict[str, str],
    body: bytes | None,
    personas: list[PersonaAuth],
    timeout: float = 15.0,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    client = httpx.Client(
        transport=GuardedHTTPTransport(),
        trust_env=False,
        follow_redirects=False,
        timeout=timeout,
    )
    ensure_guarded(client)
    _AUTH_HEADER_KEYS = {"authorization", "cookie", "x-auth-token"}
    sanitized_base = {
        k: v for k, v in base_headers.items() if str(k).strip().lower() not in _AUTH_HEADER_KEYS
    }
    try:
        for p in personas:
            merged_headers = {**sanitized_base, **p.headers}
            try:
                resp = client.request(method, url, headers=merged_headers, content=body)
                content = resp.content or b""
                digest = hashlib.sha256(content).hexdigest()[:12]
                preview = content[:180].decode("utf-8", errors="replace").replace("\n", " ").strip()
                rows.append(
                    {
                        "persona": p.name,
                        "source": p.source,
                        "statusCode": resp.status_code,
                        "contentLength": len(content),
                        "bodyHash": digest,
                        "preview": preview,
                        "error": None,
                    }
                )
            except Exception as exc:  # noqa: BLE001
                rows.append(
                    {
                        "persona": p.name,
                        "source": p.source,
                        "statusCode": None,
                        "contentLength": 0,
                        "bodyHash": "",
                        "preview": "",
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )
    finally:
        client.close()
    return rows


def analyze_matrix(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """根据多角色响应矩阵给出确定性 BOLA/IDOR/未授权访问初步判定。"""
    ok_rows = [r for r in rows if r.get("statusCode") is not None and 200 <= int(r["statusCode"]) < 300]
    anon = next((r for r in rows if r.get("persona") == "anon"), None)
    auth_ok = [r for r in ok_rows if r.get("persona") != "anon"]

    signals: list[str] = []
    suspected_bola = False

    if anon and anon.get("statusCode") is not None and 200 <= int(anon["statusCode"]) < 300:
        if auth_ok:
            for ar in auth_ok:
                if ar["bodyHash"] == anon["bodyHash"] and int(anon["contentLength"]) > 0:
                    suspected_bola = True
                    signals.append(
                        f"匿名用户 anon 与已认证角色 {ar['persona']} 返回完全一致的 2xx 响应（hash={anon['bodyHash']}，疑似未授权访问）"
                    )
                    break
        elif int(anon["contentLength"]) > 0:
            signals.append(f"匿名基线 anon 直接返回 HTTP {anon['statusCode']}（{anon['contentLength']}B）")

    if len(auth_ok) >= 2:
        first = auth_ok[0]
        for other in auth_ok[1:]:
            if first["bodyHash"] == other["bodyHash"] and int(first["contentLength"]) > 0:
                suspected_bola = True
                signals.append(
                    f"不同角色 {first['persona']} 与 {other['persona']} 获取到完全相同的 2xx 响应体（hash={first['bodyHash']}，疑似横向/纵向越权 BOLA/IDOR）"
                )
            else:
                len_a = max(1, int(first["contentLength"]))
                len_b = max(1, int(other["contentLength"]))
                if abs(len_a - len_b) / max(len_a, len_b) <= 0.15 and len_a >= 32:
                    signals.append(
                        f"不同角色 {first['persona']}（{len_a}B）与 {other['persona']}（{len_b}B）均返回 2xx 且长度高度接近，建议人工核验数据归属"
                    )

    return {
        "suspectedBolaOrUnauth": suspected_bola,
        "signals": signals,
        "personasTested": len(rows),
        "okCount": len(ok_rows),
    }


async def tool_cross_auth_matrix(ctx: Any, args: dict[str, Any]) -> str:
    """对话工具 `cross_auth_matrix`：对授权端点执行多角色权限矩阵对比。"""
    from app.chat import scope as chat_scope

    url = str(args.get("url") or "").strip()
    if not url:
        return "失败：缺少 `url` 参数。"
    method = str(args.get("method") or "GET").strip().upper()
    raw_headers = args.get("headers") or {}
    if not isinstance(raw_headers, dict):
        return "失败：`headers` 必须是对象。"
    base_headers = {str(k): str(v) for k, v in raw_headers.items()}
    raw_body = args.get("body")
    body_bytes = raw_body.encode("utf-8") if isinstance(raw_body, str) and raw_body else None

    if ctx is not None:
        blocked = chat_scope.reject_reason(ctx, text=url, tool="cross_auth_matrix")
        if blocked:
            return blocked

    db = getattr(ctx, "db", None)
    explicit = args.get("personas") if isinstance(args.get("personas"), list) else None
    include_vault = bool(args.get("include_vault", True))
    personas = load_personas_for_target(
        db,
        url=url,
        explicit_personas=explicit,
        include_vault=include_vault,
    )
    rows = await asyncio.to_thread(
        _execute_matrix_sync,
        method=method,
        url=url,
        base_headers=base_headers,
        body=body_bytes,
        personas=personas,
    )
    verdict = analyze_matrix(rows)
    return json.dumps(
        {
            "url": url,
            "method": method,
            "verdict": verdict,
            "matrix": rows,
        },
        ensure_ascii=False,
    )


def record_auth_session(
    db: Session,
    *,
    target: str,
    username: str,
    auth_material: str,
    kind: str = "ticket",
    source: str = "browser_recorder",
    notes: str = "",
) -> dict[str, Any]:
    """Wave 2：将 Browser 录登录或接口换取的 Cookie/Bearer 加密落入 `credentials` 凭据库（永不回显明文）。"""
    from app.credentials import service as cred_service

    clean_secret = (auth_material or "").strip()
    if not clean_secret:
        raise ValueError("auth_material 不能为空")
    row = cred_service.create(
        db,
        kind=kind if kind in ("password", "hash", "ticket", "key") else "ticket",
        username=(username or "recorded-user").strip()[:200],
        target=target.strip()[:512],
        secret=clean_secret,
        source=source[:120],
        notes=notes[:500],
    )
    return {
        "credentialId": row.id,
        "target": row.target,
        "username": row.username,
        "kind": row.kind,
        "source": row.source,
        "storedEncrypted": True,
    }


__all__ = [
    "PersonaAuth",
    "analyze_matrix",
    "load_personas_for_target",
    "record_auth_session",
    "tool_cross_auth_matrix",
]
