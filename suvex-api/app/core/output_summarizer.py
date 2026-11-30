"""P1-3：确定性命令输出摘要器（借鉴 EnIGMA Command Summarizer）。

解决 nmap / ffuf / gobuster / nuclei / sqlmap / 超大 HTML 响应刷屏导致的
上下文窗口膨胀与模型“自言自语（Soliloquizing）”幻觉：
- 短输出（<= max_chars）原样透传，零额外开销；
- 长输出按安全工具语义提取高价值信号（开放端口、状态码直方图、命中路径、
  告警/脆弱点行、错误行），再拼接头尾窗口，大幅压缩 Token 并保留完整可排查线索。
"""

from __future__ import annotations

import re
from collections import Counter

_NMAP_PORT_RE = re.compile(r"^\s*\d+/(tcp|udp)\s+(open|filtered|open\|filtered)\b.*$", re.IGNORECASE)
_NMAP_HOST_RE = re.compile(r"^Nmap scan report for .+$", re.IGNORECASE)
_HTTP_HIT_RE = re.compile(
    r"(?:Status:\s*(?P<s1>\d{3})|\b(?P<s2>[2345]\d{2})\b.*?(?:Size|Words|Len|->|\[))",
    re.IGNORECASE,
)
_HIGH_SIGNAL_RE = re.compile(
    r"(?i)(\[(critical|high|medium|low|info|\+|!)\]|vulnerable|sql syntax|injection|"
    r"flag\{|ctf\{|traceback|exception|unauthorized|forbidden|200 ok|302 found|"
    r"set-cookie:|authorization:|password|secret|token|jwt|admin)"
)


def summarize_tool_output(
    raw: str,
    *,
    tool: str = "run_shell",
    command: str = "",
    max_chars: int = 12_000,
) -> tuple[str, bool]:
    """当工具输出超过 `max_chars` 时生成结构化摘要。返回 `(输出文本, 是否经过摘要)`。"""
    if not raw or len(raw) <= max_chars:
        return raw or "", False

    lines = raw.splitlines()
    cmd_low = (command or "").lower()
    extracted: list[str] = []
    kind_label = "通用大输出"

    # 1. Nmap 端口扫描语义提取
    if "nmap" in cmd_low or any(_NMAP_PORT_RE.match(line) for line in lines[:200]):
        kind_label = "Nmap 扫描"
        for line in lines:
            if _NMAP_HOST_RE.match(line) or _NMAP_PORT_RE.match(line):
                extracted.append(line.strip())
                if len(extracted) >= 80:
                    break

    # 2. 目录爆破（ffuf / gobuster / feroxbuster / dirsearch）状态码分布 + 命中行
    elif any(k in cmd_low for k in ("ffuf", "gobuster", "feroxbuster", "dirsearch", "wfuzz")):
        kind_label = "目录/参数爆破"
        status_counts: Counter[str] = Counter()
        hits: list[str] = []
        for line in lines:
            m = _HTTP_HIT_RE.search(line)
            if m:
                code = m.group("s1") or m.group("s2") or "?"
                status_counts[code] += 1
                if len(hits) < 60:
                    hits.append(line.strip()[:220])
        if status_counts:
            dist = ", ".join(f"{k}:{v}" for k, v in status_counts.most_common(10))
            extracted.append(f"状态码分布：{dist}")
        extracted.extend(hits)

    # 3. 通用安全工具高价值信号抽取（nuclei / sqlmap / curl / 报错 / 凭据线索）
    if not extracted:
        for line in lines:
            if _HIGH_SIGNAL_RE.search(line):
                extracted.append(line.strip()[:240])
                if len(extracted) >= 60:
                    break

    head_budget = max(1200, max_chars // 4)
    tail_budget = max(1200, max_chars // 4)
    signal_budget = max(1500, max_chars - head_budget - tail_budget - 400)

    signal_block = ""
    if extracted:
        joined = "\n".join(extracted)
        if len(joined) > signal_budget:
            joined = joined[:signal_budget] + "\n…（更多命中行已省略）"
        signal_block = f"\n### 关键信号提取（{kind_label}，共 {len(extracted)} 条）\n{joined}\n"

    summary = (
        f"[输出摘要器 · {tool}] 原始输出共 {len(raw)} 字符（{len(lines)} 行），已压缩至上下文预算内。"
        f"{signal_block}"
        f"\n### 头部原文\n{raw[:head_budget]}"
        f"\n\n…（中间省略 {max(0, len(raw) - head_budget - tail_budget)} 字符，可用 grep/sed/head 精确检索）…\n\n"
        f"### 尾部原文\n{raw[-tail_budget:]}"
    )
    return summary, True


__all__ = ["summarize_tool_output"]
