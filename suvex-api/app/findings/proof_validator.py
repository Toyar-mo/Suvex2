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

SUPPORTED_PROOF_KINDS = ("http_replay", "cross_identity_diff", "oob_callback")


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
    return {**bundle, "kind": kind}


def run_proof_bundle(
    db: Session,
    finding: Finding,
    *,
    override_bundle: dict[str, Any] | None = None,
    client_factory: Any = None,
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
    markers = tuple(str(m) for m in (bundle.get("markers") or ()))
    started = time.monotonic()

    if kind == "http_replay":
        spec = _spec_from_dict(bundle)
        _check_scope_if_enabled(db, [spec.url])
        outcome = validators.replay(
            spec,
            attempts=max(2, min(int(bundle.get("attempts") or 2), 5)),
            markers=markers,
            client_factory=factory,
        )
        passed, confidence, summary, evidence = (
            outcome.passed,
            outcome.confidence,
            outcome.summary,
            outcome.evidence,
        )
    elif kind == "cross_identity_diff":
        ctrl_spec = _spec_from_dict(bundle["control"])
        exp_spec = _spec_from_dict(bundle["experiment"])
        _check_scope_if_enabled(db, [ctrl_spec.url, exp_spec.url])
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
