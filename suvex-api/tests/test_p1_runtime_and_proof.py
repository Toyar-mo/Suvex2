"""P1 核心能力回归测试：并行 DAG + 租约自愈 + 自治滑块 + ProofBundle/OOB 1-Click Verify + 执行平面三件套。"""

from __future__ import annotations

import asyncio
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy.orm import Session

from app.agents import graph_service, runner_service
from app.agents.graph_models import AgentIntent, AgentTask
from app.chat import auth_pool, engine as chat_engine, mcp_tools, prompts as chat_prompts, service as chat_service
from app.chat.schemas import ChatSettingsIn
from app.core.output_summarizer import summarize_tool_output
from app.core.timeutil import now_utc
from app.credentials import service as cred_service
from app.events.bus import ActivityEventBus
from app.findings import proof_validator, service as findings_service
from app.findings.models import Finding
from app.stage import service as stage_service
from tests.conftest import vuln_record, write_vulns
from tests.factories import make_scan


class TestP1DagAndEventBus:
    def test_dag_depends_on_gating_and_stale_lease_recovery(self, db_session: Session) -> None:
        task = graph_service.create_task(
            db_session, created_by="admin", title="DAG 并行验证", objective="测试依赖边"
        )
        i1 = graph_service.add_intent(db_session, task=task, summary="侦察端点")
        i2 = graph_service.add_intent(db_session, task=task, summary="并发侦察子域")
        i3 = graph_service.add_intent(
            db_session, task=task, summary="针对端点执行越权矩阵", depends_on=[i1.id]
        )

        # i3 依赖 i1，初始就绪集合仅含 i1 与 i2
        ready = graph_service.ready_intents(db_session, task=task)
        assert [r.id for r in ready] == [i1.id, i2.id]

        # 完成 i1 后，i3 自动解锁进入就绪集合
        graph_service.claim_intent(db_session, intent_id=i1.id, worker_session_id="chat_w1")
        graph_service.finish_intent(
            db_session, intent_id=i1.id, status="done", result="发现 /api/v1/orders", worker_session_id="chat_w1"
        )
        ready_after = graph_service.ready_intents(db_session, task=task)
        assert i3.id in [r.id for r in ready_after]

        # 模拟进程崩溃遗留过期租约与孤儿 running 意图
        graph_service.claim_intent(db_session, intent_id=i2.id, worker_session_id="chat_w2")
        task.lease_owner = "pid:99999:dead"
        task.heartbeat_at = now_utc() - timedelta(minutes=20)
        db_session.commit()

        recovered = graph_service.recover_stale_tasks(db_session, lease_ttl_seconds=300)
        assert recovered == 1
        db_session.refresh(task)
        db_session.refresh(i2)
        assert task.lease_owner is None
        assert i2.status == "open"

    def test_event_bus_dsn_conversion_and_local_publish(self) -> None:
        bus = ActivityEventBus()
        assert bus._to_psycopg_dsn("sqlite:///tmp.db") is None
        assert (
            bus._to_psycopg_dsn("postgresql+psycopg://u:p@127.0.0.1:55434/suvex2")
            == "postgresql://u:p@127.0.0.1:55434/suvex2"
        )
        stats = bus.stats()
        assert stats["mode"] == "async-event-bus"


class TestP1AutonomySlider:
    def test_autonomy_level_syncs_and_gates_tools(self, db_session: Session) -> None:
        sess = chat_service.create_session(db_session, created_by="admin", title="自治测试")
        assert sess.autonomy_level == "autonomous"

        # 切换到 copilot：执行类工具全部挂起审批
        chat_service.update_settings(
            db_session, session=sess, payload=ChatSettingsIn(autonomyLevel="copilot")
        )
        assert sess.autonomy_level == "copilot"
        assert sess.require_approval is True
        assert chat_engine._must_approve(sess, "run_shell", True) is True
        assert chat_engine._must_approve(sess, "cross_auth_matrix", True) is True
        assert chat_engine._must_approve(sess, "pty_open", True) is True
        assert chat_engine._must_approve(sess, "list_findings", True) is False

        # 切换到 supervised：run_shell 不拦，create_scan 仍拦
        chat_service.update_settings(
            db_session, session=sess, payload=ChatSettingsIn(autonomyLevel="supervised")
        )
        assert sess.autonomy_level == "supervised"
        assert sess.require_approval is True
        assert chat_engine._must_approve(sess, "run_shell", True) is False
        assert chat_engine._must_approve(sess, "create_scan", True) is True

        # 切换到 autonomous：仅 ALWAYS_APPROVAL_TOOLS 仍拦
        chat_service.update_settings(
            db_session, session=sess, payload=ChatSettingsIn(autonomyLevel="autonomous")
        )
        assert sess.autonomy_level == "autonomous"
        assert sess.require_approval is False
        assert chat_engine._must_approve(sess, "create_scan", False) is False
        assert chat_engine._must_approve(sess, "add_mcp_server", False) is True


class TestP1ProofBundleAndOob:
    def test_zero_token_one_click_verify_http_replay_and_oob(
        self, db_session: Session, tmp_path: Path
    ) -> None:
        scan = make_scan(db_session, status="completed", scan_id="scan_proof", target="api.proof.test")
        scan.run_dir = str(tmp_path / "run")
        Path(scan.run_dir).mkdir(parents=True, exist_ok=True)
        write_vulns(Path(scan.run_dir), [vuln_record(id="vp1", confidence="medium")])
        findings_service.import_from_run(db_session, scan)
        finding = db_session.query(Finding).filter(Finding.scan_id == scan.id).one()
        assert finding.verification == "partial"

        # 1) HTTP Replay 零 Token 确定性复测
        transport = httpx.MockTransport(
            lambda req: httpx.Response(200, text="AWS_SECRET_ACCESS_KEY=demo_marker")
        )
        res = proof_validator.run_proof_bundle(
            db_session,
            finding,
            override_bundle={
                "kind": "http_replay",
                "url": "https://api.proof.test/debug/env",
                "attempts": 2,
                "markers": ["AWS_SECRET_ACCESS_KEY"],
            },
            client_factory=lambda: httpx.Client(transport=transport),
        )
        assert res.passed is True
        assert res.llm_tokens_used == 0
        assert res.attestation_sig and res.attestation_sig.startswith("v1:")
        db_session.refresh(finding)
        assert finding.verification == "verified"
        assert finding.attestation_sig == res.attestation_sig

        # 2) OOB 回调接收器 + oob_callback 确定性实证
        stage_row = stage_service.create_oob_token(
            db_session, label="ssrf-check", ttl_minutes=15, created_by="admin"
        )
        hit = stage_service.record_oob_hit(
            db_session,
            token=stage_row.token,
            method="GET",
            source_ip="10.0.0.9",
            path=f"/api/v1/stage/oob/{stage_row.token}?x=1",
            headers={"User-Agent": "curl/8.0", "Authorization": "Bearer secret"},
            body_preview="",
        )
        assert hit is not None
        assert "Authorization" not in hit.headers_json  # 敏感头自动脱敏

        oob_res = proof_validator.run_proof_bundle(
            db_session,
            finding,
            override_bundle={"kind": "oob_callback", "token": stage_row.token},
        )
        assert oob_res.passed is True
        assert oob_res.llm_tokens_used == 0
        assert "10.0.0.9" in oob_res.evidence


class TestP1ExecutionPlane:
    def test_output_summarizer_extracts_nmap_and_ffuf_signals(self) -> None:
        nmap_noise = "Starting Nmap 7.95\n" + ("Scanning host...\n" * 1000) + (
            "Nmap scan report for 10.0.0.5\n"
            "22/tcp   open  ssh     OpenSSH 9.6\n"
            "8080/tcp open  http    nginx 1.25\n"
        )
        out, summarized = summarize_tool_output(
            nmap_noise, tool="run_shell", command="nmap -sV 10.0.0.5", max_chars=2500
        )
        assert summarized is True
        assert len(out) < len(nmap_noise)
        assert "22/tcp   open  ssh" in out
        assert "8080/tcp open  http" in out

    def test_auth_pool_loads_vault_and_detects_bola_without_leaking_secrets(
        self, db_session: Session
    ) -> None:
        cred_service.create(
            db_session,
            kind="key",
            username="alice",
            secret="SUPER_SECRET_JWT_ALICE_999",
            target="https://app.bola.test",
        )
        cred_service.create(
            db_session,
            kind="key",
            username="bob",
            secret="SUPER_SECRET_JWT_BOB_888",
            target="https://app.bola.test",
        )
        personas = auth_pool.load_personas_for_target(
            db_session, url="https://app.bola.test/api/orders/1"
        )
        names = [p.name for p in personas]
        assert "anon" in names
        assert any("alice" in n for n in names)
        assert any("bob" in n for n in names)

        verdict = auth_pool.analyze_matrix(
            [
                {"persona": "anon", "statusCode": 401, "contentLength": 20, "bodyHash": "aaa"},
                {"persona": "vault:alice", "statusCode": 200, "contentLength": 120, "bodyHash": "samehash1234"},
                {"persona": "vault:bob", "statusCode": 200, "contentLength": 120, "bodyHash": "samehash1234"},
            ]
        )
        assert verdict["suspectedBolaOrUnauth"] is True
        assert "SUPER_SECRET" not in str(verdict)

    def test_new_execution_tools_registered_consistently(self) -> None:
        for tool_name in ("cross_auth_matrix", "pty_open", "pty_send", "pty_read", "pty_close"):
            assert tool_name in chat_prompts.CHAT_TOOL_NAMES
            assert tool_name in chat_engine._TOOL_IMPLS

    @pytest.mark.asyncio
    async def test_mcp_discovery_cache_avoids_redundant_handshakes(self, monkeypatch) -> None:
        from app.kernel import mcp as mcp_mod

        mcp_tools.clear_discovery_cache()
        calls = {"n": 0}

        class _FakeClient:
            def __init__(self, cfg) -> None:  # noqa: ANN001
                self.cfg = cfg

            async def __aenter__(self):  # noqa: ANN204
                calls["n"] += 1
                return self

            async def __aexit__(self, *args) -> None:  # noqa: ANN002
                return None

            async def list_tools(self) -> list[dict]:
                return [{"name": "ping", "description": "pong", "inputSchema": {"type": "object"}}]

        monkeypatch.setattr(mcp_mod, "McpClient", _FakeClient)
        cfg = mcp_mod.McpServerConfig(name="demo", type="stdio", command="echo", args=["hi"])
        s1, t1 = await mcp_tools._discover_one(cfg)
        s2, t2 = await mcp_tools._discover_one(cfg)
        assert s1.connected and s2.connected
        assert len(t1) == 1 and len(t2) == 1
        assert calls["n"] == 1
        mcp_tools.clear_discovery_cache()
