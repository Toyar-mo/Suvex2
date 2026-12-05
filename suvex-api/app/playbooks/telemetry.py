"""Wave 1：全链路 LLM Trace 自动埋点与可选 OTel OTLP/HTTP JSON 导出（零重 SDK 依赖）。"""

from __future__ import annotations

import logging
import secrets
import threading
import time
from typing import Any

import httpx

from app.core.config import get_settings

logger = logging.getLogger("suvex.playbooks.telemetry")


def _send_otlp_span_async(
    *,
    endpoint: str,
    run_kind: str,
    run_id: str | None,
    provider_name: str,
    model_name: str,
    prompt_tokens: int,
    completion_tokens: int,
    cached_tokens: int,
    cost_usd: float,
    latency_ms: int,
    status: str,
) -> None:
    """后台非阻塞发送标准 OTLP/HTTP JSON Span（不引入 opentelemetry 依赖包）。"""
    end_ns = time.time_ns()
    start_ns = max(0, end_ns - max(1, latency_ms) * 1_000_000)
    trace_id = secrets.token_hex(16)
    span_id = secrets.token_hex(8)
    payload = {
        "resourceSpans": [
            {
                "resource": {
                    "attributes": [
                        {"key": "service.name", "value": {"stringValue": "suvex2-api"}},
                    ]
                },
                "scopeSpans": [
                    {
                        "scope": {"name": "suvex.llm"},
                        "spans": [
                            {
                                "traceId": trace_id,
                                "spanId": span_id,
                                "name": f"llm.{run_kind}",
                                "kind": 3,  # CLIENT
                                "startTimeUnixNano": str(start_ns),
                                "endTimeUnixNano": str(end_ns),
                                "attributes": [
                                    {"key": "gen_ai.system", "value": {"stringValue": provider_name}},
                                    {"key": "gen_ai.request.model", "value": {"stringValue": model_name}},
                                    {"key": "gen_ai.usage.input_tokens", "value": {"intValue": str(prompt_tokens)}},
                                    {"key": "gen_ai.usage.output_tokens", "value": {"intValue": str(completion_tokens)}},
                                    {"key": "gen_ai.usage.cached_tokens", "value": {"intValue": str(cached_tokens)}},
                                    {"key": "suvex.cost_usd", "value": {"doubleValue": float(cost_usd)}},
                                    {"key": "suvex.run_id", "value": {"stringValue": str(run_id or "")}},
                                    {"key": "suvex.status", "value": {"stringValue": status}},
                                ],
                                "status": {"code": 1 if status == "ok" else 2},
                            }
                        ],
                    }
                ],
            }
        ]
    }
    url = endpoint.rstrip("/")
    if not url.endswith("/v1/traces"):
        url = f"{url}/v1/traces"

    def _post() -> None:
        try:
            with httpx.Client(timeout=3.0, trust_env=False) as client:
                client.post(url, json=payload)
        except Exception:  # noqa: BLE001
            logger.debug("OTLP Span 导出失败（已忽略，不影响主链路）", exc_info=True)

    threading.Thread(target=_post, name="suvex-otlp", daemon=True).start()


def emit_llm_trace(
    *,
    run_kind: str = "kernel",
    run_id: str | None = None,
    provider_name: str = "unknown",
    model_name: str = "unknown",
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    cached_tokens: int = 0,
    latency_ms: int = 0,
    status: str = "ok",
    db: Any = None,
) -> float:
    """安全落库一条 `llm_traces` 并按配置发送 OTLP Span；任何异常均吞掉不干扰主流程。"""
    from app.playbooks import service as pb_service

    cost_usd = pb_service.estimate_cost_usd(
        model_name, prompt_tokens, completion_tokens, cached_tokens
    )
    try:
        if db is not None:
            with db.begin_nested():
                pb_service.record_llm_trace(
                    db,
                    run_kind=run_kind,
                    run_id=run_id,
                    provider_name=provider_name,
                    model_name=model_name,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    cached_tokens=cached_tokens,
                    latency_ms=latency_ms,
                    status=status,
                    cost_usd=cost_usd,
                )
        else:
            from app.core.db import get_session_factory

            factory = get_session_factory()
            with factory() as session:
                pb_service.record_llm_trace(
                    session,
                    run_kind=run_kind,
                    run_id=run_id,
                    provider_name=provider_name,
                    model_name=model_name,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    cached_tokens=cached_tokens,
                    latency_ms=latency_ms,
                    status=status,
                    cost_usd=cost_usd,
                )
                session.commit()
    except Exception:  # noqa: BLE001
        logger.debug("llm_traces 写入跳过（数据库未初始化或不可用）")

    otlp_ep = (get_settings().otel_exporter_otlp_endpoint or "").strip()
    if otlp_ep:
        _send_otlp_span_async(
            endpoint=otlp_ep,
            run_kind=run_kind,
            run_id=run_id,
            provider_name=provider_name,
            model_name=model_name,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cached_tokens=cached_tokens,
            cost_usd=cost_usd,
            latency_ms=latency_ms,
            status=status,
        )
    return cost_usd
