"""P1-3：原生有状态交互式 PTY 会话管理器（借鉴 EnIGMA Interactive Agent Tools）。

通过会话沙箱内的隔离 `tmux` 会话提供结构化持久化交互原语：
- `pty_open(name?, command?)`：在容器内启动持久化交互会话（支持 gdb / msfconsole / ssh / nc / python3 -i）；
- `pty_send(pty_id, input, enter?, wait_seconds?)`：向交互会话发送按键/命令并捕获最新屏幕输出；
- `pty_read(pty_id, lines?)`：读取交互会话最近 N 行缓冲；
- `pty_close(pty_id)`：终止并清理交互会话。

优势：不再依赖模型手拼容易转义出错的 `tmux send-keys` 命令，且受同一套 `chat_scope` 与沙箱隔离边界保护。
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import shlex
import threading
from typing import Any

_LOCK = threading.Lock()
#: (chat_session_id, pty_id) -> tmux session name inside container
_ACTIVE_PTYS: dict[tuple[str, str], str] = {}
_MAX_PTYS_PER_SESSION = 6


def _safe_id(raw: Any) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]", "", str(raw or "").strip())[:24]
    return cleaned or f"pty_{os.urandom(3).hex()}"


def _safe_float(raw: Any, default: float) -> float:
    if raw is None or raw == "":
        return default
    try:
        return float(raw)
    except (TypeError, ValueError):
        return default


def _safe_int(raw: Any, default: int) -> int:
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except (TypeError, ValueError):
        return default


def _tmux_name(pty_id: str) -> str:
    return f"svx_{pty_id}"


def _exec_in_sandbox(sandbox: Any, cmd: str, timeout: int = 30) -> tuple[int, str]:
    res = sandbox.shell(cmd, timeout=timeout)
    code = int(getattr(res, "exit_code", 0) or 0)
    out = (getattr(res, "stdout", "") or "") + (
        ("\n" + getattr(res, "stderr", "")) if getattr(res, "stderr", "") else ""
    )
    return code, out.strip()


async def tool_pty_open(ctx: Any, args: dict[str, Any]) -> str:
    """打开一个持久化容器内 PTY 交互会话（如 gdb / nc / ssh / python3）。"""
    from app.chat import sandbox as chat_sandbox
    from app.chat import scope as chat_scope

    command = str(args.get("command") or "/bin/bash").strip()
    blocked = chat_scope.reject_reason(ctx, text=command, tool="pty_open")
    if blocked:
        return blocked

    session_id = getattr(getattr(ctx, "session", None), "id", "default")
    pty_id = _safe_id(args.get("pty_id") or args.get("name"))
    tmux_sess = _tmux_name(pty_id)

    with _LOCK:
        owned = [k for k in _ACTIVE_PTYS if k[0] == session_id]
        if (session_id, pty_id) not in _ACTIVE_PTYS and len(owned) >= _MAX_PTYS_PER_SESSION:
            return f"失败：当前会话最多同时保留 {_MAX_PTYS_PER_SESSION} 个活跃 PTY，请先 `pty_close` 关闭不再使用的会话。"

    from app.core.config import get_settings

    allowlist_override = chat_scope.allowlist(ctx) if get_settings().chat_shell_scope_guard else None

    def _work() -> str:
        try:
            sb = chat_sandbox.get_sandbox(ctx.session)
        except Exception as exc:  # noqa: BLE001
            return f"失败：无法获取对话沙箱：{type(exc).__name__}: {exc}"
        blocked_net = chat_sandbox._apply_network_guard(
            ctx, sb, allowlist_override=allowlist_override
        )
        if blocked_net:
            return blocked_net
        # 幂等清理同名残留后启动隔离 tmux 会话（历史缓冲 2000 行）
        launch_cmd = (
            f"command -v tmux >/dev/null 2>&1 || {{ echo 'MISSING_TMUX'; exit 127; }}; "
            f"tmux kill-session -t {shlex.quote(tmux_sess)} 2>/dev/null || true; "
            f"tmux new-session -d -s {shlex.quote(tmux_sess)} -x 160 -y 48 {shlex.quote(command)} && "
            f"tmux set-option -t {shlex.quote(tmux_sess)} history-limit 2000 >/dev/null 2>&1 && "
            f"sleep 0.4 && "
            f"tmux capture-pane -p -t {shlex.quote(tmux_sess)} -S -80"
        )
        code, out = _exec_in_sandbox(sb, launch_cmd, timeout=20)
        if code != 0:
            if "MISSING_TMUX" in out:
                return "失败：当前沙箱镜像未安装 `tmux`，无法开启持久化 PTY。"
            return f"失败：启动 PTY 失败（exit={code}）：{out[:600]}"
        with _LOCK:
            _ACTIVE_PTYS[(session_id, pty_id)] = tmux_sess
        return json.dumps(
            {"ptyId": pty_id, "status": "open", "command": command, "screen": out},
            ensure_ascii=False,
        )

    return await asyncio.to_thread(_work)


async def tool_pty_send(ctx: Any, args: dict[str, Any]) -> str:
    """向已打开的持久化 PTY 发送文本/按键并返回最新屏幕输出。"""
    from app.chat import sandbox as chat_sandbox
    from app.chat import scope as chat_scope

    pty_id = _safe_id(args.get("pty_id") or args.get("name"))
    data = str(args.get("input") if args.get("input") is not None else args.get("text") or "")
    enter = bool(args.get("enter", True))
    wait_s = max(0.1, min(_safe_float(args.get("wait_seconds"), 0.6), 15.0))
    lines = max(20, min(_safe_int(args.get("lines"), 120), 400))

    if data:
        blocked = chat_scope.reject_reason(ctx, text=data, tool="pty_send")
        if blocked:
            return blocked

    session_id = getattr(getattr(ctx, "session", None), "id", "default")
    with _LOCK:
        tmux_sess = _ACTIVE_PTYS.get((session_id, pty_id)) or _tmux_name(pty_id)

    from app.core.config import get_settings

    allowlist_override = chat_scope.allowlist(ctx) if get_settings().chat_shell_scope_guard else None

    def _work() -> str:
        try:
            sb = chat_sandbox.get_sandbox(ctx.session)
        except Exception as exc:  # noqa: BLE001
            return f"失败：无法获取对话沙箱：{type(exc).__name__}: {exc}"
        blocked_net = chat_sandbox._apply_network_guard(
            ctx, sb, allowlist_override=allowlist_override
        )
        if blocked_net:
            return blocked_net
        enter_part = f"tmux send-keys -t {shlex.quote(tmux_sess)} C-m && " if enter else ""
        send_part = (
            f"tmux send-keys -t {shlex.quote(tmux_sess)} -l -- {shlex.quote(data)} && "
            if data
            else ""
        )
        cmd = (
            f"tmux has-session -t {shlex.quote(tmux_sess)} 2>/dev/null || {{ echo 'PTY_NOT_FOUND'; exit 44; }}; "
            f"{send_part}{enter_part}sleep {wait_s:.2f} && "
            f"tmux capture-pane -p -t {shlex.quote(tmux_sess)} -S -{lines}"
        )
        code, out = _exec_in_sandbox(sb, cmd, timeout=int(wait_s) + 20)
        if code == 44 or "PTY_NOT_FOUND" in out:
            with _LOCK:
                _ACTIVE_PTYS.pop((session_id, pty_id), None)
            return f"失败：PTY `{pty_id}` 不存在或已退出，请先调用 `pty_open`。"
        return json.dumps(
            {"ptyId": pty_id, "exitCode": code, "screen": out},
            ensure_ascii=False,
        )

    return await asyncio.to_thread(_work)


async def tool_pty_read(ctx: Any, args: dict[str, Any]) -> str:
    """读取持久化 PTY 最近 N 行屏幕缓冲。"""
    from app.chat import sandbox as chat_sandbox

    pty_id = _safe_id(args.get("pty_id") or args.get("name"))
    lines = max(20, min(_safe_int(args.get("lines"), 120), 500))
    session_id = getattr(getattr(ctx, "session", None), "id", "default")
    with _LOCK:
        tmux_sess = _ACTIVE_PTYS.get((session_id, pty_id)) or _tmux_name(pty_id)

    def _work() -> str:
        try:
            sb = chat_sandbox.get_sandbox(ctx.session)
        except Exception as exc:  # noqa: BLE001
            return f"失败：无法获取对话沙箱：{type(exc).__name__}: {exc}"
        cmd = (
            f"tmux has-session -t {shlex.quote(tmux_sess)} 2>/dev/null || {{ echo 'PTY_NOT_FOUND'; exit 44; }}; "
            f"tmux capture-pane -p -t {shlex.quote(tmux_sess)} -S -{lines}"
        )
        code, out = _exec_in_sandbox(sb, cmd, timeout=15)
        if code == 44 or "PTY_NOT_FOUND" in out:
            return f"失败：PTY `{pty_id}` 不存在或已退出。"
        return json.dumps({"ptyId": pty_id, "screen": out}, ensure_ascii=False)

    return await asyncio.to_thread(_work)


async def tool_pty_close(ctx: Any, args: dict[str, Any]) -> str:
    """关闭并清理持久化 PTY 会话。"""
    from app.chat import sandbox as chat_sandbox

    pty_id = _safe_id(args.get("pty_id") or args.get("name"))
    session_id = getattr(getattr(ctx, "session", None), "id", "default")
    with _LOCK:
        tmux_sess = _ACTIVE_PTYS.pop((session_id, pty_id), None) or _tmux_name(pty_id)

    def _work() -> str:
        try:
            sb = chat_sandbox.get_sandbox(ctx.session)
        except Exception as exc:  # noqa: BLE001
            return f"失败：无法获取对话沙箱：{type(exc).__name__}: {exc}"
        _exec_in_sandbox(sb, f"tmux kill-session -t {shlex.quote(tmux_sess)} 2>/dev/null || true", timeout=10)
        return json.dumps({"ptyId": pty_id, "status": "closed"}, ensure_ascii=False)

    return await asyncio.to_thread(_work)


def list_session_ptys(session_id: str) -> list[str]:
    with _LOCK:
        return sorted(pid for sid, pid in _ACTIVE_PTYS if sid == session_id)


__all__ = [
    "list_session_ptys",
    "tool_pty_close",
    "tool_pty_open",
    "tool_pty_read",
    "tool_pty_send",
]
