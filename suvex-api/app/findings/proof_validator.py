"""P1-2：确定性 ProofBundle 验证器与零 Token「1-Click Verify」引擎。

把漏洞验证从“再拉一个 LLM 猜一次”彻底升级为代码级确定性重放与 HMAC 签章：
- `http_replay`：N 次幂等重放 + 状态/Header/标记断言；
- `cross_identity_diff`：双身份（对照 vs 实验）确定性差异检验；
- `oob_callback`：触发请求（可选）+ 校验 `stage_oob_hits` 真实带外回连记录。

全程 **0 LLM Token**，通过后由服务端使用 `SUPEX_SECRET_KEY` 签发 `attestation_sig`
并写入时间线。
"""

from __future__ import annotations

import hashlib
import hmac
import time
from dataclasses import dataclass
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.netguard import GuardedHTTPTransport, ensure_guarded
from app.core.timeutil import now_utc
from app.core.vocab import TimelineActor, TimelineKind, Verification
from app.findings.models import Finding
from app.scans import validators
from app.stage import service as stage_service

SUPPORTED_PROOF_KINDS = (
    "http_replay",
    "cross_identity_diff",
    "oob_callback",
    "browser_dom_assert",
    "sandbox_script",
)


@dataclass(frozen=True)
class ProofVerifyOutcome:
    finding_id: str
    kind: str
    passed: bool
    confidence: str
    summary: str
    evidence: str
    attestation_sig: str | None
    duration_ms: int
    llm_tokens_used: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "findingId": self.finding_id,
            "kind": self.kind,
            "passed": self.passed,
            "confidence": self.confidence,
            "summary": self.summary,
            "evidence": self.evidence,
            "attestationSig": self.attestation_sig,
            "durationMs": self.duration_ms,
            "llmTokensUsed": self.llm_tokens_used,
        }


def _sign_attestation(*, finding_id: str, kind: str, evidence: str) -> str:
    secret = (get_settings().secret_key or "suvex-dev-attestation").encode("utf-8")
    ev_hash = hashlib.sha256((evidence or "").encode("utf-8")).hexdigest()[:24]
    msg = f"{finding_id}|{kind}|{ev_hash}".encode("utf-8")
    return "v1:" + hmac.new(secret, msg, hashlib.sha256).hexdigest()


def _guarded_client_factory() -> httpx.Client:
    client = httpx.Client(
        transport=GuardedHTTPTransport(),
        trust_env=False,
        follow_redirects=False,
        timeout=validators.DEFAULT_TIMEOUT_SECONDS,
    )
    ensure_guarded(client)
    return client


def _spec_from_dict(data: dict[str, Any]) -> validators.HttpRequestSpec:
    url = str(data.get("url") or "").strip()
    if not url:
        raise ApiError.validation("ProofBundle 缺少 url 字段")
    headers = data.get("headers") or {}
    if not isinstance(headers, dict):
        raise ApiError.validation("ProofBundle headers 必须是对象")
    body = data.get("body")
    body_bytes: bytes | None = None
    if isinstance(body, str) and body:
        body_bytes = body.encode("utf-8")
    return validators.HttpRequestSpec(
        method=str(data.get("method") or "GET").upper(),
        url=url,
        headers={str(k): str(v) for k, v in headers.items()},
        body=body_bytes,
    )


def _check_scope_if_enabled(db: Session, urls: list[str]) -> None:
    if not get_settings().chat_shell_scope_guard:
        return
    from types import SimpleNamespace

    from app.chat import scope as chat_scope

    ctx = SimpleNamespace(db=db, session=None)
    for url in urls:
        blocked = chat_scope.reject_reason(ctx, text=url, tool="verify_proof")
        if blocked:
            raise ApiError.validation(blocked)


def validate_proof_bundle_shape(bundle: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(bundle, dict):
        raise ApiError.validation("proofBundle 必须是 JSON 对象")
    kind = str(bundle.get("kind") or "").strip().lower()
    if kind not in SUPPORTED_PROOF_KINDS:
        raise ApiError.validation(
            f"proofBundle.kind 不支持：{kind!r}（可选：{', '.join(SUPPORTED_PROOF_KINDS)}）"
        )
    if kind == "http_replay":
        _spec_from_dict(bundle)
    elif kind == "cross_identity_diff":
        ctrl = bundle.get("control")
        exp = bundle.get("experiment")
        if not isinstance(ctrl, dict) or not isinstance(exp, dict):
            raise ApiError.validation("cross_identity_diff 需要 control 与 experiment 对象")
        _spec_from_dict(ctrl)
        _spec_from_dict(exp)
    elif kind == "oob_callback":
        token = str(bundle.get("token") or "").strip()
        if not token:
            raise ApiError.validation("oob_callback 需要 token")
        trigger = bundle.get("trigger")
        if trigger is not None:
            if not isinstance(trigger, dict):
                raise ApiError.validation("oob_callback.trigger 必须是对象")
            _spec_from_dict(trigger)
    elif kind == "browser_dom_assert":
        url = str(bundle.get("url") or "").strip()
        if not url:
            raise ApiError.validation("browser_dom_assert 需要 url")
    elif kind == "sandbox_script":
        script = str(bundle.get("script") or "").strip()
        if not script:
            raise ApiError.validation("sandbox_script 需要 script")
        interp = str(bundle.get("interpreter") or "python3").strip().lower()
        if interp not in ("python3", "bash", "sh"):
            raise ApiError.validation("sandbox_script.interpreter 仅支持 python3 / bash / sh")
    return {**bundle, "kind": kind}


def _sandbox_image_name() -> str:
    from app.kernel import runner as kernel_runner

    return getattr(kernel_runner, "IMAGE_BASE", None) or "suvex-sandbox"


def _default_browser_dom_runner(
    *,
    url: str,
    assert_expr: str,
    expect_text: str,
    timeout_s: int = 20,
) -> tuple[bool, str]:
    """在隔离沙箱无头浏览器中打开目标 URL 并断言无害 DOM Canary（0 LLM Token）。"""
    import json as _json
    import shlex
    import subprocess

    from app.core import netguard

    # 确定性防 SSRF：即便 scope_guard 关闭，也拒绝元数据/私网地址
    try:
        netguard.check_url(url)
    except Exception as exc:  # noqa: BLE001
        return False, f"URL 被 netguard 阻断: {exc}"

    image = _sandbox_image_name()
    shell_cmd = (
        f"agent-browser open {shlex.quote(url)} --timeout 15000 >/dev/null 2>&1 && "
        f"EXPR_RES=$(agent-browser eval {shlex.quote(assert_expr)} 2>/dev/null || echo 'false') && "
        f"BODY=$(agent-browser eval 'document.documentElement.outerHTML.slice(0,4000)' 2>/dev/null || echo '') && "
        "python3 -c 'import json,sys; exp=sys.argv[3]; expr_raw=sys.argv[1].strip().lower(); "
        "body=sys.argv[2]; val=expr_raw in (\"true\",\"1\"); ok=val or (bool(exp) and exp in body); "
        f"print(json.dumps({{\"ok\": ok, \"expr\": val}}))' \"$EXPR_RES\" \"$BODY\" {shlex.quote(expect_text)}"
    )
    try:
        proc = subprocess.run(
            [
                "docker", "run", "--rm", "--network", "suvex-pentest",
                "--memory", "512m", "--cpus", "1",
                image, "bash", "-lc", shell_cmd,
            ],
            capture_output=True,
            text=True,
            timeout=max(5, min(timeout_s, 30)),
            check=False,
        )
        out = (proc.stdout or "").strip().splitlines()
        if proc.returncode == 0 and out:
            data = _json.loads(out[-1])
            return bool(data.get("ok")), f"dom_assert={data}"
        return False, f"browser exit={proc.returncode}: {(proc.stderr or proc.stdout)[:400]}"
    except Exception as exc:  # noqa: BLE001
        return False, f"browser_dom_assert 不可用或执行失败: {type(exc).__name__}: {exc}"


def _default_sandbox_script_runner(
    *,
    script: str,
    interpreter: str,
    expect_exit_code: int,
    markers: tuple[str, ...],
    network: str = "none",
    timeout_s: int = 20,
) -> tuple[bool, str]:
    """在一次性隔离容器内运行确定性校验脚本并断言退出码与输出标记（0 LLM Token）。"""
    import subprocess

    image = _sandbox_image_name()
    net_arg = "suvex-pentest" if network == "pentest" else "none"
    cmd = [
        "docker", "run", "--rm", "--read-only",
        "--network", net_arg,
        "--memory", "256m", "--cpus", "0.5",
        image, interpreter, "-c", script,
    ]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=max(5, min(timeout_s, 30)),
            check=False,
        )
        combined = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
        code_ok = proc.returncode == expect_exit_code
        markers_ok = all(m in combined for m in markers) if markers else True
        passed = code_ok and markers_ok
        return passed, f"exit={proc.returncode} (expect {expect_exit_code}); output={combined[:600]}"
    except Exception as exc:  # noqa: BLE001
        return False, f"sandbox_script 执行失败: {type(exc).__name__}: {exc}"


def run_proof_bundle(
    db: Session,
    finding: Finding,
    *,
    override_bundle: dict[str, Any] | None = None,
    client_factory: Any = None,
    browser_runner: Any = None,
    script_runner: Any = None,
) -> ProofVerifyOutcome:
    """对单条漏洞执行确定性 1-Click Verify（0 LLM Token）。"""
    from app.findings import service as findings_service

    bundle_raw = override_bundle if override_bundle is not None else finding.proof_bundle
    if not isinstance(bundle_raw, dict):
        raise ApiError.validation(
            "该漏洞尚未附带结构化 proofBundle，请先补充验证定义或在请求中传入 proofBundle。"
        )
    bundle = validate_proof_bundle_shape(bundle_raw)
    if override_bundle is not None:
        finding.proof_bundle = bundle

    factory = client_factory or _guarded_client_factory
    kind = bundle["kind"]
    raw_markers = bundle.get("markers")
    if raw_markers is None:
        markers: tuple[str, ...] = ()
    elif isinstance(raw_markers, (list, tuple)):
        markers = tuple(str(m) for m in raw_markers)
    else:
        raise ApiError.validation("proofBundle.markers 必须为字符串数组。")

    def _safe_int(val: Any, default: int) -> int:
        if val is None or val == "":
            return default
        try:
            return int(val)
        except (TypeError, ValueError) as exc:
            raise ApiError.validation(f"proofBundle 数值字段格式非法：{val!r}") from exc

    started = time.monotonic()

    if kind == "http_replay":
        spec = _spec_from_dict(bundle)
        _check_scope_if_enabled(db, [spec.url])
        try:
            outcome = validators.replay(
                spec,
                attempts=max(2, min(_safe_int(bundle.get("attempts"), 2), 5)),
                markers=markers,
                client_factory=factory,
            )
            passed, confidence, summary, evidence = (
                outcome.passed,
                outcome.confidence,
                outcome.summary,
                outcome.evidence,
            )
        except Exception as exc:  # noqa: BLE001
            passed, confidence, summary, evidence = (
                False,
                "low",
                f"HTTP 重放异常：{type(exc).__name__}",
                str(exc)[:400],
            )
    elif kind == "cross_identity_diff":
        ctrl_spec = _spec_from_dict(bundle["control"])
        exp_spec = _spec_from_dict(bundle["experiment"])
        _check_scope_if_enabled(db, [ctrl_spec.url, exp_spec.url])
        try:
            outcome = validators.differential(
                ctrl_spec,
                exp_spec,
                markers=markers,
                client_factory=factory,
            )
            passed, confidence, summary, evidence = (
                outcome.passed,
                outcome.confidence,
                outcome.summary,
                outcome.evidence,
            )
        except Exception as exc:  # noqa: BLE001
            passed, confidence, summary, evidence = (
                False,
                "low",
                f"双身份差分重放异常：{type(exc).__name__}",
                str(exc)[:400],
            )
    elif kind == "browser_dom_assert":
        url = str(bundle["url"]).strip()
        _check_scope_if_enabled(db, [url])
        assert_expr = str(bundle.get("assertExpr") or "Boolean(window.__suvex_canary)")
        expect_text = str(bundle.get("expectText") or "")
        runner = browser_runner or _default_browser_dom_runner
        passed, evidence = runner(
            url=url,
            assert_expr=assert_expr,
            expect_text=expect_text,
            timeout_s=max(5, min(_safe_int(bundle.get("timeoutSeconds"), 20), 60)),
        )
        confidence = "high" if passed else "low"
        summary = (
            f"DOM Canary 断言通过（{assert_expr[:60]}）"
            if passed
            else f"DOM Canary 断言未通过：{evidence[:160]}"
        )
    elif kind == "sandbox_script":
        script = str(bundle["script"])
        interp = str(bundle.get("interpreter") or "python3").strip().lower()
        expect_exit = _safe_int(bundle.get("expectExitCode"), 0)
        net = str(bundle.get("network") or "none")
        if bundle.get("targetUrl"):
            _check_scope_if_enabled(db, [str(bundle["targetUrl"])])
        if net == "pentest" and get_settings().chat_shell_scope_guard:
            from types import SimpleNamespace
            from app.chat import scope as chat_scope

            blocked = chat_scope.reject_reason(
                SimpleNamespace(db=db, session=None, identity=None),
                text=script,
                tool="sandbox_script",
            )
            if blocked:
                raise ApiError.target_not_authorized(blocked)
        runner = script_runner or _default_sandbox_script_runner
        passed, evidence = runner(
            script=script,
            interpreter=interp,
            expect_exit_code=expect_exit,
            markers=markers,
            network=net,
            timeout_s=max(5, min(_safe_int(bundle.get("timeoutSeconds"), 20), 60)),
        )
        confidence = "high" if passed else "low"
        summary = (
            f"隔离脚本复现通过（{interp}, exit={expect_exit}）"
            if passed
            else f"隔离脚本复现未通过：{evidence[:160]}"
        )
    else:
        # oob_callback
        token = str(bundle["token"]).strip()
        trigger = bundle.get("trigger")
        trigger_note = ""
        if isinstance(trigger, dict):
            trig_spec = _spec_from_dict(trigger)
            _check_scope_if_enabled(db, [trig_spec.url])
            try:
                with factory() as client:
                    resp = client.request(
                        trig_spec.method,
                        trig_spec.url,
                        headers=trig_spec.headers,
                        content=trig_spec.body,
                    )
                    trigger_note = f"trigger={resp.status_code} ({len(resp.content)}B); "
            except Exception as exc:  # noqa: BLE001
                trigger_note = f"trigger_error={type(exc).__name__}; "
        hits = stage_service.list_oob_hits(db, token=token, limit=10)
        passed = len(hits) > 0
        confidence = "high" if passed else "low"
        summary = (
            f"{trigger_note}收到 {len(hits)} 次真实带外回调"
            if passed
            else f"{trigger_note}未检测到带外回调（token={token[:8]}…）"
        )
        evidence = "\n".join(
            f"[{h.received_at.isoformat()}] {h.method} {h.path} from {h.source_ip}"
            for h in hits[:5]
        ) or summary

    duration_ms = int((time.monotonic() - started) * 1000)
    sig: str | None = None
    now = now_utc()
    if passed:
        sig = _sign_attestation(finding_id=finding.id, kind=kind, evidence=evidence)
        finding.verification = Verification.VERIFIED.value
        finding.attestation_sig = sig
        findings_service._add_timeline(
            db,
            finding,
            actor=TimelineActor.AGENT.value,
            kind=TimelineKind.VERIFIED.value,
            summary=f"[1-Click Verify · 0 Token] 确定性复测通过（{kind}）：{summary}",
            at=now,
        )
    else:
        finding.attestation_sig = None
        findings_service._add_timeline(
            db,
            finding,
            actor=TimelineActor.AGENT.value,
            kind=TimelineKind.NOTE.value,
            summary=f"[1-Click Verify · 0 Token] 确定性复测未复现（{kind}）：{summary}",
            at=now,
        )
    finding.updated_at = now
    db.commit()
    db.refresh(finding)

    return ProofVerifyOutcome(
        finding_id=finding.id,
        kind=kind,
        passed=passed,
        confidence=confidence,
        summary=summary,
        evidence=evidence,
        attestation_sig=sig,
        duration_ms=duration_ms,
        llm_tokens_used=0,
    )


def verify_proof_bundle(
    db: Session, finding: Finding, bundle: dict[str, Any] | None = None
) -> dict[str, Any]:
    """便捷字典返回封装（供 MCP Server 与外部调用方复用）。"""
    return run_proof_bundle(db, finding, override_bundle=bundle).to_dict()
