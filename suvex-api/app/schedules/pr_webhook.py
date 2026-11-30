"""Wave 4：GitHub / GitLab PR Diff Webhook（HMAC-SHA256 验签 + PR Comment Markdown + SARIF 2.1.0）。"""

from __future__ import annotations

import hashlib
import hmac
from typing import Any

from app.schedules.pr_diff import analyze_pr_diff


def verify_github_signature(raw_body: bytes, signature_header: str, secret: str) -> bool:
    if not secret or not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header.strip())


def verify_gitlab_token(token_header: str, expected_token: str) -> bool:
    if not expected_token or not token_header:
        return False
    return hmac.compare_digest(expected_token.strip(), token_header.strip())


def render_pr_markdown_comment(plan: dict[str, Any]) -> str:
    """生成可直接回写至 GitHub/GitLab PR 的精炼 Markdown 安全微渗透评论。"""
    lines = [
        f"## Suvex 2 PR 增量安全微渗透报告（风险：{plan['riskLevel'].upper()} · {plan['riskScore']}/10）",
        "",
        plan["summary"],
        "",
    ]
    if plan["routes"]:
        lines.append("### 变更端点")
        for r in plan["routes"][:10]:
            lines.append(f"- `{r['method']} {r['path']}` (`{r['file']}`)")
        lines.append("")
    if plan["sinkHits"]:
        lines.append("### 命中危险 Sink")
        for s in plan["sinkHits"][:10]:
            lines.append(f"- **{s['cwe']}** ({s['category']}) @ `{s['file']}`: `{s['snippet']}`")
        lines.append("")
    if plan["planSteps"]:
        lines.append("### 定向微渗透验证计划")
        for idx, step in enumerate(plan["planSteps"], 1):
            lines.append(f"{idx}. **{step['title']}** — 工具：`{', '.join(step['tools'])}`")
    return "\n".join(lines) + "\n"


def render_pr_sarif(plan: dict[str, Any]) -> dict[str, Any]:
    """生成标准 SARIF 2.1.0 静态/增量灰盒结果对象，可直接上传 GitHub Code Scanning。"""
    results: list[dict[str, Any]] = []
    for s in plan.get("sinkHits", []):
        results.append(
            {
                "ruleId": s.get("cwe") or "SUVEX-PR-SINK",
                "level": "error" if plan["riskLevel"] in ("critical", "high") else "warning",
                "message": {"text": f"{s['category']}: {s['snippet']}"},
                "locations": [
                    {"physicalLocation": {"artifactLocation": {"uri": s.get("file") or "unknown"}}}
                ],
            }
        )
    for a in plan.get("authChanges", []):
        if a.get("change") == "removed":
            results.append(
                {
                    "ruleId": "CWE-862",
                    "level": "error",
                    "message": {"text": f"鉴权/权限校验被移除: {a['snippet']}"},
                    "locations": [
                        {"physicalLocation": {"artifactLocation": {"uri": a.get("file") or "unknown"}}}
                    ],
                }
            )
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "Suvex 2 PR Micro-Pentest",
                        "version": "2.4.0",
                    }
                },
                "results": results,
            }
        ],
    }


def process_pr_diff_payload(
    *, diff_text: str, pr_title: str = "", base_url: str = ""
) -> dict[str, Any]:
    plan = analyze_pr_diff(diff_text, base_url=base_url, pr_title=pr_title)
    return {
        **plan,
        "markdownComment": render_pr_markdown_comment(plan),
        "sarif": render_pr_sarif(plan),
    }
