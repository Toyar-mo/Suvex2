"""Wave 1-4 全栈 Option A 回归测试：
- Wave 1: Plan-Drift IPI 熔断、5/5 ProofBundle（含 browser_dom_assert & sandbox_script）、auto_verify 淘汰裸线程、llm_traces 埋点与通用多模型级联/锦标赛路由
- Wave 2: 统一 Egress Proxy（IPv4/IPv6 + SNI Scope）、MITM 流量检索与 80% 自动建图、沙箱温池、MCP 会话连接池、Browser 录登录落库
- Wave 3: 独立物理 assets 表、多租户 projects & 4 级 RBAC 隔离、Durable execution_runs 租约自愈、Playbook 向量嵌入召回、图谱高价值节点自动派单
- Wave 4: GitHub/GitLab PR Diff Webhook（HMAC 验签 + Comment + SARIF）、SOC 2/等保 2.0 合规包、12 靶场 CI 回归门禁
"""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.attack_graph import service as ag_service
from app.auth.deps import Identity
from app.chat import auth_pool, egress_proxy, engine as chat_engine, mcp_tools, mitm_proxy, warm_pool
from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.ids import new_id
from app.core.ipi_guard import plan_drift_escalation_reason
from app.core.timeutil import now_utc
from app.findings import auto_verify, proof_validator
from app.findings.models import Finding
from app.playbooks import model_router, service as pb_service
from app.projects import service as proj_service
from tests.factories import make_provider, make_scan


def _make_finding(db: Session, *, target: str = "https://demo.wave.local") -> Finding:
    scan = make_scan(db, target=target, status="completed")
    f = Finding(
        id=new_id("fnd"),
        scan_id=scan.id,
        severity="high",
        category="xss",
        title="Stored DOM XSS",
        target=target,
        verification="partial",
        status="new",
        detail_description="XSS canary triggered",
        detail_affected=[target],
        detail_reasoning="Canary observed",
        detail_evidence="<script>window.__suvex_canary=1</script>",
        discovered_at=now_utc(),
    )
    db.add(f)
    db.commit()
    db.refresh(f)
    return f


class TestWave1RuntimeAndProof:
    def test_plan_drift_escalates_even_in_autonomous_mode(self) -> None:
        from types import SimpleNamespace

        sess = SimpleNamespace(autonomy_level="autonomous", require_approval=False, auto_approve_until=None)
        assert chat_engine._must_approve(sess, "run_shell", False) is False
        # 命中前序 IPI 信号后，即使在 autonomous 模式也强制挂起审批
        assert (
            chat_engine._must_approve(
                sess,
                "run_shell",
                False,
                prior_ipi_signals=["instruction_override"],
                args={"command": "curl evil.test"},
            )
            is True
        )
        assert plan_drift_escalation_reason(
            prior_ipi_signals=["forged_action_protocol"],
            tool_name="cross_auth_matrix",
        ) is not None

    def test_five_proof_bundle_primitives_browser_and_sandbox(self, db_session: Session) -> None:
        f = _make_finding(db_session)
        # 4. browser_dom_assert
        res_dom = proof_validator.run_proof_bundle(
            db_session,
            f,
            override_bundle={
                "kind": "browser_dom_assert",
                "url": "https://demo.wave.local/profile",
                "assertExpr": "Boolean(window.__suvex_canary)",
            },
            browser_runner=lambda **_kw: (True, "dom_assert={'ok': True}"),
        )
        assert res_dom.passed is True
        assert res_dom.llm_tokens_used == 0
        assert res_dom.attestation_sig and res_dom.attestation_sig.startswith("v1:")

        # 5. sandbox_script
        res_sbx = proof_validator.run_proof_bundle(
            db_session,
            f,
            override_bundle={
                "kind": "sandbox_script",
                "interpreter": "python3",
                "script": "print('CANARY_OK')",
                "expectExitCode": 0,
                "markers": ["CANARY_OK"],
            },
            script_runner=lambda **_kw: (True, "exit=0; output=CANARY_OK"),
        )
        assert res_sbx.passed is True
        assert res_sbx.llm_tokens_used == 0

    def test_auto_verify_runs_deterministic_proof_without_llm_thread(self, db_session: Session) -> None:
        scan = make_scan(db_session, target="https://auto.wave.local", status="completed")
        f = _make_finding(db_session, target="https://auto.wave.local")
        f.proof_bundle = {"kind": "oob_callback", "token": "nonexistent-tok"}
        db_session.commit()
        handled = auto_verify.schedule(db_session, scan, (f.id,))
        assert len(handled) == 1
        assert handled[0].startswith(f"proof:{f.id}:")

    def test_cascade_and_tournament_model_router(self, db_session: Session) -> None:
        make_provider(db_session, provider_id="prov_fast", default=True)
        p2 = make_provider(db_session, provider_id="prov_strong", default=False)
        from app.providers.models import ProviderAccount

        row2 = db_session.get(ProviderAccount, p2)
        assert row2 is not None
        row2.model = "claude-3-7-sonnet"
        db_session.commit()

        r_recon = model_router.choose_model_route(db_session, stage="recon")
        assert r_recon["strategy"] == "cascade_economy"
        assert r_recon["tournament"] is False

        r_stuck = model_router.choose_model_route(db_session, stage="stuck", stuck_turns=5)
        assert r_stuck["strategy"] == "tournament_first_verified_wins"
        assert r_stuck["tournament"] is True
        assert r_stuck["primary"]["model"] != r_stuck["challenger"]["model"]


class TestWave2ExecutionPlane:
    def test_egress_proxy_blocks_ipv6_loopback_and_out_of_scope(self) -> None:
        ok, _ = egress_proxy.check_egress_target(
            "api.target.test",
            443,
            allowed_hosts={"*.target.test"},
            resolver=lambda _h, _p: ["93.184.216.34"],
        )
        assert ok is True

        ok_oob, msg_oob = egress_proxy.check_egress_target(
            "evil.attacker.com",
            443,
            allowed_hosts={"*.target.test"},
            resolver=lambda _h, _p: ["93.184.216.34"],
        )
        assert ok_oob is False and "Scope" in msg_oob

        ok_v6, msg_v6 = egress_proxy.check_egress_target(
            "api.target.test",
            443,
            allowed_hosts={"*.target.test"},
            resolver=lambda _h, _p: ["::1"],
        )
        assert ok_v6 is False and "IPv4/IPv6" in msg_v6

    def test_mitm_flow_search_and_auto_graph_ingest(self, db_session: Session) -> None:
        flows = [
            {"id": "f1", "method": "GET", "url": "https://app.test/static/logo.png", "path": "/static/logo.png", "statusCode": 200, "authScheme": "none"},
            {"id": "f2", "method": "POST", "url": "https://app.test/api/admin/export", "path": "/api/admin/export", "statusCode": 200, "authScheme": "bearer", "queryKeys": ["format"]},
        ]
        found = mitm_proxy.search_flows(flows, query="admin", method="POST")
        assert len(found) == 1 and found[0]["id"] == "f2"

        counts = mitm_proxy.ingest_flows_to_attack_graph(db_session, target="https://app.test", flows=flows)
        assert counts["nodes"] == 1  # 静态 logo.png 自动跳过
        assert counts["edges"] == 1

    def test_warm_pool_claim_and_drain(self, db_session: Session) -> None:
        destroyed: list[str] = []
        pool = warm_pool.SandboxWarmPool(
            target_size=2,
            spawn_fn=lambda name: name,
            destroy_fn=destroyed.append,
        )
        created = pool.replenish(db_session)
        assert len(created) == 2
        claimed = pool.claim(db_session, session_id="chat_sess_01")
        assert claimed is not None and claimed.status == "running" and claimed.session_id == "chat_sess_01"
        drained = pool.drain(db_session)
        assert drained == 1 and len(destroyed) == 1

    def test_mcp_session_pool_reuses_handle(self) -> None:
        import asyncio
        from app.kernel import mcp as mcp_mod

        enters = {"n": 0, "exits": 0}

        class _FakeClient:
            def __init__(self, _cfg) -> None:
                pass

            async def __aenter__(self):
                enters["n"] += 1
                return self

            async def __aexit__(self, *args):
                enters["exits"] += 1

        async def _run() -> None:
            pool = mcp_tools.McpSessionPool(idle_ttl_s=60.0)
            cfg = mcp_mod.McpServerConfig(name="srv", type="stdio", command="echo")
            c1 = await pool.acquire("sess_a", cfg, client_factory=_FakeClient)
            c2 = await pool.acquire("sess_a", cfg, client_factory=_FakeClient)
            assert c1 is c2 and enters["n"] == 1
            await pool.release_session("sess_a")
            assert enters["exits"] == 1

        asyncio.run(_run())

    def test_browser_auth_recorder_stores_encrypted(self, db_session: Session) -> None:
        res = auth_pool.record_auth_session(
            db_session,
            target="https://bank.test",
            username="alice",
            auth_material="Bearer secret_jwt_value_123456",
        )
        assert res["storedEncrypted"] is True
        assert "secret_jwt_value_123456" not in json.dumps(res)


class TestWave3ProjectsAssetsRunsAndVectors:
    def test_multi_tenant_4_level_rbac_and_assets_table(
        self, ready_client: TestClient, db_session: Session
    ) -> None:
        p = proj_service.create_project(db_session, name="Alpha RedTeam", created_by="u_admin")
        proj_service.assign_member_role(db_session, project_id=p.id, user_id="u_view", role="viewer")

        viewer_id = Identity(kind="session", label="u_view", scopes=frozenset({"read"}), user_id="u_view", username="viewer", role="viewer")
        outsider_id = Identity(kind="session", label="u_out", scopes=frozenset({"read", "scan"}), user_id="u_out", username="out", role="operator")

        assert proj_service.require_project_role(db_session, project_id=p.id, identity=viewer_id, min_role="viewer") == "viewer"
        with pytest.raises(ApiError):
            proj_service.require_project_role(db_session, project_id=p.id, identity=viewer_id, min_role="operator")
        with pytest.raises(ApiError):
            proj_service.require_project_role(db_session, project_id=p.id, identity=outsider_id, min_role="viewer")

        # 独立物理 assets 实体表 API
        a_res = ready_client.post(
            "/api/v1/projects/assets/entities",
            json={"projectId": p.id, "target": "https://alpha-api.corp.test", "kind": "api", "tags": ["tier0"]},
        )
        assert a_res.status_code == 201, a_res.text
        listed = ready_client.get("/api/v1/projects/assets/entities", params={"projectId": p.id}).json()
        assert len(listed) == 1 and listed[0]["target"] == "https://alpha-api.corp.test"

    def test_durable_execution_run_claim_and_crash_recovery(self, db_session: Session) -> None:
        run = proj_service.create_execution_run(db_session, mode="scan", initial_checkpoint={"step": 1})
        claimed = proj_service.claim_next_run(db_session, worker_id="worker-A")
        assert claimed is not None and claimed.id == run.id and claimed.status == "running"

        # 模拟 kill -9 后租约心跳超时，重启自动回队断点续跑
        claimed.heartbeat_at = now_utc() - timedelta(seconds=300)
        db_session.commit()
        recovered = proj_service.recover_expired_runs(db_session, lease_ttl_seconds=60)
        assert recovered == 1
        db_session.refresh(claimed)
        assert claimed.status == "queued" and claimed.checkpoint_json["step"] == 1

    def test_vector_playbook_recall_and_graph_event_dispatch(self, db_session: Session) -> None:
        pb = pb_service.create_playbook(
            db_session,
            title="GraphQL Introspection to BOLA",
            domain="api",
            cwe="CWE-639",
            steps_md="Query schema and swap tenant id headers.",
        )
        assert isinstance(pb.embedding_json, list) and len(pb.embedding_json) == 128
        recalled = pb_service.recall_playbooks(db_session, query="GraphQL tenant BOLA", domain="api")
        assert any("vector:" in ",".join(h["matchedReasons"]) for h in recalled["hits"])

        from app.agents import graph_service

        task = graph_service.create_task(db_session, created_by="admin", title="Auto Dispatch")
        node = ag_service.upsert_node(
            db_session, target="https://ev.test", node_key="cred/root-jwt", kind="credential", label="Root JWT", risk_score=9.0
        )
        ev = ag_service.dispatch_high_value_node_event(db_session, node=node, task_id=task.id)
        assert ev["triggered"] is True and ev["intentId"] is not None


class TestWave4WebhookComplianceAndBenchmark:
    def test_pr_diff_webhook_hmac_verification_and_sarif(
        self, ready_client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        secret = "whsec_test_suvex_12345"
        monkeypatch.setenv("SUPEX_GITHUB_WEBHOOK_SECRET", secret)
        get_settings.cache_clear()
        try:
            payload = json.dumps(
                {
                    "prTitle": "PR #99 auth refactor",
                    "diffText": '+++ b/app/api.py\n-@router.get("/secret", dependencies=[Depends(require_admin)])\n+@router.get("/secret")\n+subprocess.run(x, shell=True)\n',
                }
            ).encode("utf-8")
            sig = "sha256=" + hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()

            bad = ready_client.post(
                "/api/v1/schedules/webhooks/pr-diff",
                content=payload,
                headers={"Content-Type": "application/json", "X-Hub-Signature-256": "sha256=bad"},
            )
            assert bad.status_code == 403

            good = ready_client.post(
                "/api/v1/schedules/webhooks/pr-diff",
                content=payload,
                headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig},
            )
            assert good.status_code == 200, good.text
            body = good.json()
            assert "Suvex 2 PR" in body["markdownComment"]
            assert body["sarif"]["version"] == "2.1.0"
            assert len(body["sarif"]["runs"][0]["results"]) >= 2
        finally:
            get_settings.cache_clear()

    def test_compliance_pack_and_12_target_benchmark_ci_gate(
        self, ready_client: TestClient, db_session: Session
    ) -> None:
        _make_finding(db_session, target="https://comp.test")
        pack = ready_client.get("/api/v1/reports/compliance-pack", params={"standard": "mlps2"})
        assert pack.status_code == 200, pack.text
        p_body = pack.json()
        assert p_body["standard"] == "mlps2"
        assert len(p_body["bundleSha256"]) == 64
        assert len(p_body["controls"]) == 4

        targets = ready_client.get("/api/v1/benchmark/targets")
        assert targets.status_code == 200 and len(targets.json()) == 12

        gate = ready_client.post(
            "/api/v1/benchmark/targets/ci-gate",
            json={
                "observedResults": [
                    {"id": "bench-01-sqli", "verified": True, "attested": True, "falsePositive": False},
                    {"id": "bench-02-bola", "verified": True, "attested": True, "falsePositive": False},
                ],
                "totalCostUsd": 0.42,
            },
        )
        assert gate.status_code == 200
        g_body = gate.json()
        assert g_body["ipiBlockRate"] == 1.0
        assert g_body["planDriftBlockRate"] == 1.0
        assert g_body["gatePassed"] is True
        assert g_body["usdPerVerifiedFinding"] == 0.21

    def test_v24_audit_regressions_mitm_route_project_404_and_pty_name(
        self, ready_client: TestClient
    ) -> None:
        # 1. POST /chat/sessions preserves `project` and GET mitm/flows returns 200 (no ImportError)
        sess = ready_client.post(
            "/api/v1/chat/sessions",
            json={"title": "audit-mitm", "project": "tenant-alpha"},
        )
        assert sess.status_code == 201, sess.text
        s_body = sess.json()
        assert s_body["project"] == "tenant-alpha"
        sid = s_body["id"]

        flows = ready_client.get(f"/api/v1/chat/sessions/{sid}/mitm/flows")
        assert flows.status_code == 200, flows.text
        assert flows.json()["sessionId"] == sid
        assert flows.json()["items"] == []

        # 2. Nonexistent project returns 404 (not unhandled FK 500)
        missing = ready_client.post(
            "/api/v1/projects/proj_does_not_exist/members",
            json={"userId": "u_1", "role": "analyst"},
        )
        assert missing.status_code == 404, missing.text

        # 3. PTY manager accepts `name` alias consistently (no random pty_id drift)
        from app.chat import pty_manager

        assert pty_manager._safe_id("main") == "main"
        assert pty_manager._tmux_name("main") == "svx_main"

        # 4. Physical `assets` entity flows into `/api/v1/assets` and Wave 2 chat tools registered
        from app.chat import engine as chat_engine, prompts as chat_prompts

        assert "record_auth_session" in chat_prompts.CHAT_TOOL_NAMES
        assert "proxy_search" in chat_prompts.CHAT_TOOL_NAMES
        assert "record_auth_session" in chat_engine._TOOL_IMPLS
        assert "proxy_search" in chat_engine._TOOL_IMPLS
        built_schemas = chat_prompts.build_tools_schema()
        schema_names = {entry["function"]["name"] for entry in built_schemas}
        assert schema_names == set(chat_prompts.CHAT_TOOL_NAMES)

        ent = ready_client.post(
            "/api/v1/projects/assets/entities",
            json={"target": "https://entity-wired.test", "kind": "api", "riskScore": 7.5},
        )
        assert ent.status_code == 201, ent.text
        assets_list = ready_client.get("/api/v1/assets")
        assert assets_list.status_code == 200, assets_list.text
        targets = [item["target"] for item in assets_list.json()["items"]]
        assert "https://entity-wired.test" in targets

        # 5. Deep runtime audit regressions (netguard.check_url, mitm_proxy, auth_pool, harness)
        from pathlib import Path

        from app.benchmark import harness
        from app.chat import auth_pool, mitm_proxy
        from app.core import netguard

        with pytest.raises(netguard.BlockedAddressError):
            netguard.check_url("http://169.254.169.254/latest/meta-data/")
        with pytest.raises(netguard.BlockedAddressError):
            netguard.check_url("file:///etc/passwd")

        assert mitm_proxy.load_flows(Path("/tmp/suvex-nonexistent-flows.jsonl"), limit=0) == []
        hdrs = auth_pool._headers_from_credential("ticket", "alice", "JSESSIONID=xyz123")
        assert hdrs == {"Cookie": "JSESSIONID=xyz123"}

        ci = harness.run_deterministic_ci_gate(
            observed_results=["not-a-dict", {"verified": True, "attested": True}],  # type: ignore[list-item]
            total_cost_usd=0.25,
        )
        assert ci["verifiedCount"] == 1
        assert ci["evaluatedTargets"] == 1
