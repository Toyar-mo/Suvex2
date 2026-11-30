"""P2-3 PR Diff 增量灰盒微渗透分析器。

解析标准 Unified Diff（GitHub / GitLab PR），自动识别：
1. 新增/变更的 HTTP 路由与 API 端点（FastAPI / Flask / Express / Go / Spring）；
2. 认证/鉴权/角色校验相关改动（提权与 BOLA/IDOR 高风险点）；
3. 危险 Sink 改动（SQL 拼接、命令执行、模板渲染、SSRF、反序列化、文件读取）；
4. 产出优先级排序的「增量微渗透计划」，并支持一键转化为 `AgentTask` 并行 DAG 任务。
"""

from __future__ import annotations

import re
from typing import Any

_RE_DIFF_FILE = re.compile(r"^\+\+\+\s+(?:b/)?(.+)$")
_RE_ROUTE_PATTERNS = (
    re.compile(r"""@(?:router|app|bp)\.(get|post|put|patch|delete|route)\(\s*["']([^"']+)["']""", re.I),
    re.compile(r"""(?:app|router)\.(get|post|put|patch|delete)\(\s*["']([^"']+)["']""", re.I),
    re.compile(r"""@(?:Get|Post|Put|Patch|Delete|Request)Mapping\(\s*(?:value\s*=\s*)?["']([^"']+)["']""", re.I),
    re.compile(r"""HandleFunc\(\s*["']([^"']+)["']""", re.I),
)
_RE_AUTH_KEYWORDS = re.compile(
    r"(?i)\b(require_admin|require_scan|require_read|login_required|jwt|authorize|permission|role|is_admin|auth|csrf|cors|session)\b"
)
_SINK_PATTERNS: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    ("SQL 拼接/原生查询", "CWE-89", re.compile(r"(?i)(execute\(\s*f[\"']|\.raw\(|SELECT\s+.+\+|WHERE\s+.+%s|text\(\s*f[\"'])")),
    ("命令执行", "CWE-78", re.compile(r"(?i)\b(subprocess\.(?:run|Popen|call)|os\.system|exec\(|spawn\(|shell\s*=\s*True)\b")),
    ("SSRF/出站请求", "CWE-918", re.compile(r"(?i)\b(requests\.(?:get|post|request)|httpx\.|urllib\.request|fetch\(|axios\.)")),
    ("模板注入/XSS", "CWE-79", re.compile(r"(?i)\b(render_template_string|dangerouslySetInnerHTML|innerHTML|v-html|mark_safe)\b")),
    ("反序列化", "CWE-502", re.compile(r"(?i)\b(pickle\.loads|yaml\.load\(|marshal\.loads|ObjectInputStream)\b")),
    ("路径/文件读写", "CWE-22", re.compile(r"(?i)\b(send_file|os\.path\.join|open\(|readFileSync|FileResponse)\b")),
)


def analyze_pr_diff(
    diff_text: str,
    *,
    base_url: str = "",
    pr_title: str = "",
) -> dict[str, Any]:
    """解析 Unified Diff，输出增量灰盒攻击面与定向微渗透计划。"""
    current_file = "<unknown>"
    changed_files: list[str] = []
    routes: list[dict[str, str]] = []
    auth_changes: list[dict[str, str]] = []
    sink_hits: list[dict[str, str]] = []

    seen_files: set[str] = set()
    seen_routes: set[tuple[str, str, str]] = set()

    for raw_line in (diff_text or "").splitlines():
        m_file = _RE_DIFF_FILE.match(raw_line)
        if m_file:
            fname = m_file.group(1).strip()
            if fname != "/dev/null":
                current_file = fname
                if fname not in seen_files:
                    seen_files.add(fname)
                    changed_files.append(fname)
            continue

        if raw_line.startswith(("+++", "---", "@@")):
            continue
        is_added = raw_line.startswith("+")
        is_removed = raw_line.startswith("-")
        if not (is_added or is_removed):
            continue
        code = raw_line[1:]

        # 路由识别（主要关注新增/修改的路由）
        if is_added:
            for pat in _RE_ROUTE_PATTERNS:
                for m in pat.finditer(code):
                    if len(m.groups()) == 2:
                        method, path = m.group(1).upper(), m.group(2)
                    else:
                        method, path = "ANY", m.group(1)
                    key = (current_file, method, path)
                    if key not in seen_routes:
                        seen_routes.add(key)
                        routes.append({"file": current_file, "method": method, "path": path})

        # 鉴权变更（删除鉴权行尤为高危！）
        if _RE_AUTH_KEYWORDS.search(code):
            auth_changes.append(
                {
                    "file": current_file,
                    "change": "removed" if is_removed else "added",
                    "snippet": code.strip()[:160],
                }
            )

        # 危险 Sink（仅看新增代码）
        if is_added:
            for label, cwe, pat in _SINK_PATTERNS:
                if pat.search(code):
                    sink_hits.append(
                        {
                            "file": current_file,
                            "category": label,
                            "cwe": cwe,
                            "snippet": code.strip()[:160],
                        }
                    )

    # 风险打分与微渗透任务编排
    removed_auth = [a for a in auth_changes if a["change"] == "removed"]
    risk_score = min(
        10.0,
        round(
            len(routes) * 1.2
            + len(removed_auth) * 3.0
            + (len(auth_changes) - len(removed_auth)) * 0.8
            + len(sink_hits) * 2.2,
            1,
        ),
    )
    risk_level = (
        "critical"
        if risk_score >= 8.0
        else "high"
        if risk_score >= 5.0
        else "medium"
        if risk_score >= 2.0
        else "low"
    )

    plan_steps: list[dict[str, Any]] = []
    if routes:
        plan_steps.append(
            {
                "id": "step_routes",
                "title": f"增量路由鉴权与参数矩阵测试（{len(routes)} 个端点）",
                "dependsOn": [],
                "tools": ["cross_auth_matrix", "verify_http"],
                "targets": [f"{r['method']} {r['path']}" for r in routes[:10]],
                "rationale": "针对本次 PR 新增/变更路由执行匿名/普通用户/管理员三身份矩阵测试与异常参数边界探测。",
            }
        )
    if removed_auth or auth_changes:
        plan_steps.append(
            {
                "id": "step_auth_regression",
                "title": f"鉴权逻辑变更防绕过复核（变更 {len(auth_changes)} 处，移除 {len(removed_auth)} 处）",
                "dependsOn": ["step_routes"] if routes else [],
                "tools": ["cross_auth_matrix", "verify_http"],
                "targets": list({a["file"] for a in auth_changes})[:8],
                "rationale": "重点检查被移除或改写的鉴权装饰器/角色判断是否存在水平越权（IDOR/BOLA）或未授权访问。",
            }
        )
    if sink_hits:
        cwes = sorted({s["cwe"] for s in sink_hits})
        plan_steps.append(
            {
                "id": "step_sink_verify",
                "title": f"危险 Sink 定向实证（{', '.join(cwes)}）",
                "dependsOn": ["step_routes"] if routes else [],
                "tools": ["verify_http", "stage_oob", "run_shell"],
                "targets": [f"{s['cwe']} @ {s['file']}" for s in sink_hits[:8]],
                "rationale": "对新增的危险函数调用构造最小无害探测载荷，实证通过后生成 ProofBundle。",
            }
        )
    if not plan_steps:
        plan_steps.append(
            {
                "id": "step_smoke",
                "title": "常规回归冒烟检查",
                "dependsOn": [],
                "tools": ["verify_http"],
                "targets": changed_files[:5],
                "rationale": "本次 Diff 未命中高危路由/鉴权/Sink 模式，执行常规回归验证即可。",
            }
        )

    summary = (
        f"PR「{pr_title or '未命名变更'}」共涉及 {len(changed_files)} 个文件："
        f"发现 {len(routes)} 个路由变更、{len(auth_changes)} 处鉴权相关改动"
        f"（含 {len(removed_auth)} 处移除）、{len(sink_hits)} 处危险 Sink。"
        f"综合风险：{risk_level.upper()} ({risk_score}/10)。"
    )
    return {
        "prTitle": pr_title,
        "baseUrl": base_url,
        "riskScore": risk_score,
        "riskLevel": risk_level,
        "summary": summary,
        "changedFiles": changed_files,
        "routes": routes,
        "authChanges": auth_changes[:30],
        "sinkHits": sink_hits[:30],
        "planSteps": plan_steps,
    }
