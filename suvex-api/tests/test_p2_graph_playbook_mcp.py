"""P2 端到端回归测试：主动攻击图谱（递归 CTE 咽喉点）、脱敏经验库、模型 ROI、虚拟补丁、PR Diff 与双向 MCP Server。"""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.attack_graph import service as ag_service
from app.core.ids import new_id
from app.core.timeutil import now_utc
from app.facts.models import ScanFact
from app.findings.models import Finding
from app.playbooks import service as pb_service
from tests.factories import make_scan


def _seed_finding(db: Session, *, target: str, title: str, severity: str = "high", category: str = "injection", verification: str = "verified") -> Finding:
    scan = make_scan(db, target=target, status="completed")
    finding = Finding(
        id=new_id("fnd"),
        scan_id=scan.id,
        severity=severity,
        category=category,
        title=title,
        target=target,
        verification=verification,
        status="confirmed",
        detail_description=f"SQL injection detected on {target}/api/orders?id=1",
        detail_affected=[target],
        detail_reasoning="Boolean differential confirmed on order id parameter.",
        detail_evidence="HTTP/1.1 200 OK ... SQL syntax",
        remediation="Use parameterized queries.",
        discovered_at=now_utc(),
        proof_bundle={
            "kind": "http_replay",
            "method": "GET",
            "url": f"{target}/api/orders?id=1",
            "expectStatus": 200,
        },
    )
    db.add(finding)
    db.commit()
    db.refresh(finding)
    return finding


class TestP2AttackGraph:
    def test_auto_sync_and_recursive_cte_chokepoint(
        self, ready_client: TestClient, db_session: Session
    ) -> None:
        target = "https://shop.p2-demo.local"
        finding = _seed_finding(db_session, target=target, title="Order API SQLi", severity="critical")
        fact = ScanFact(
            id=new_id("fact"),
            scan_id=finding.scan_id,
            target=target,
            fact_key="endpoint/api-orders",
            category="endpoint",
            confidence="confirmed",
            summary="GET /api/orders accepts unvalidated id parameter",
            detail="Observed 200 OK",
            evidence_excerpt="id=1",
            created_at=now_utc(),
            updated_at=now_utc(),
        )
        db_session.add(fact)
        db_session.commit()

        res = ready_client.post("/api/v1/attack-graph/sync", json={"target": target})
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["nodesUpserted"] >= 3
        assert body["totalPaths"] >= 1
        assert body["topChokePoint"] is not None

        # 构造菱形瓶颈图：entry -> choke -> (vulnA, vulnB) -> crown，验证单点修复阻断 100% 路径
        g_target = "https://diamond.p2-demo.local"
        n_entry = ag_service.upsert_node(
            db_session, target=g_target, node_key="entry/web", kind="entry", label="公网入口", is_entry=True, risk_score=1.0
        )
        n_choke = ag_service.upsert_node(
            db_session, target=g_target, node_key="cred/shared-jwt", kind="credential", label="弱签发 JWT 密钥", risk_score=8.5
        )
        n_v1 = ag_service.upsert_node(
            db_session, target=g_target, node_key="vuln/admin-export", kind="vuln", label="后台导出越权", risk_score=8.0
        )
        n_v2 = ag_service.upsert_node(
            db_session, target=g_target, node_key="vuln/rce-plugin", kind="vuln", label="插件上传 RCE", risk_score=9.5
        )
        n_crown = ag_service.upsert_node(
            db_session, target=g_target, node_key="crown/prod-db", kind="crown_jewel", label="生产核心库", is_crown_jewel=True, risk_score=10.0
        )
        ag_service.upsert_edge(db_session, target=g_target, src_node_id=n_entry.id, dst_node_id=n_choke.id, relation="authenticates")
        ag_service.upsert_edge(db_session, target=g_target, src_node_id=n_choke.id, dst_node_id=n_v1.id, relation="exploits")
        ag_service.upsert_edge(db_session, target=g_target, src_node_id=n_choke.id, dst_node_id=n_v2.id, relation="exploits")
        ag_service.upsert_edge(db_session, target=g_target, src_node_id=n_v1.id, dst_node_id=n_crown.id, relation="grants")
        ag_service.upsert_edge(db_session, target=g_target, src_node_id=n_v2.id, dst_node_id=n_crown.id, relation="grants")
        db_session.commit()

        g_res = ready_client.get("/api/v1/attack-graph", params={"target": g_target})
        assert g_res.status_code == 200
        g_body = g_res.json()
        assert len(g_body["paths"]) == 2
        top_cp = g_body["chokePoints"][0]
        assert top_cp["nodeKey"] == "cred/shared-jwt"
        assert top_cp["pathsCovered"] == 2
        assert top_cp["reductionRatio"] == 1.0

        # 2 跳邻域子图导出
        nb = ready_client.get(
            "/api/v1/attack-graph/neighborhood",
            params={"target": g_target, "nodeKey": "cred/shared-jwt", "hops": 1},
        )
        assert nb.status_code == 200
        nb_body = nb.json()
        assert len(nb_body["nodes"]) == 4  # center + entry + v1 + v2
        assert "cred/shared-jwt" in nb_body["promptSummary"]


class TestP2PlaybooksAndRoi:
    def test_sanitizer_strips_sensitive_customer_artifacts(self) -> None:
        raw = (
            "Attacked https://corp.internal.example.com:8443/api/admin (10.24.8.19) "
            "using Authorization: Bearer supersecret_token_99999999 "
            "and eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJhZG1pbiJ9.abcdef1234567890 "
            "getting flag{real_secret_flag_value} with password=MySecretPass123"
        )
        cleaned = pb_service.sanitize_playbook_text(raw)
        assert "corp.internal.example.com" not in cleaned
        assert "10.24.8.19" not in cleaned
        assert "supersecret_token_99999999" not in cleaned
        assert "eyJhbGciOiJIUzI1NiJ9" not in cleaned
        assert "real_secret_flag_value" not in cleaned
        assert "MySecretPass123" not in cleaned
        assert "<TARGET_ORIGIN>" in cleaned
        assert "<REDACTED_FLAG>" in cleaned
        assert "<REDACTED_JWT>" in cleaned

    def test_distill_recall_and_model_roi(
        self, ready_client: TestClient, db_session: Session
    ) -> None:
        finding = _seed_finding(
            db_session,
            target="https://billing.secret-corp.local",
            title="GraphQL BOLA on invoice endpoint",
            category="broken_access_control",
            verification="verified",
        )
        distill = ready_client.post(f"/api/v1/playbooks/distill/{finding.id}")
        assert distill.status_code == 201, distill.text
        pbk = distill.json()
        assert pbk["sanitized"] is True
        assert "secret-corp.local" not in pbk["stepsMd"]

        recall = ready_client.get(
            "/api/v1/playbooks/recall",
            params={"q": "GraphQL BOLA invoice idor", "domain": "api"},
        )
        assert recall.status_code == 200
        r_body = recall.json()
        assert len(r_body["hits"]) >= 1
        assert r_body["hits"][0]["playbook"]["id"] == pbk["id"]
        assert "AttackPlaybook" in r_body["promptBlock"]

        # 记录两条 LLM Trace 并验证 Model ROI 统计
        pb_service.record_llm_trace(
            db_session,
            run_kind="scan",
            run_id="scan_1",
            provider_name="anthropic",
            model_name="claude-3-7-sonnet",
            prompt_tokens=10000,
            completion_tokens=2000,
            cached_tokens=6000,
            latency_ms=1450,
        )
        pb_service.record_llm_trace(
            db_session,
            run_kind="chat",
            run_id="chat_1",
            provider_name="deepseek",
            model_name="deepseek-chat",
            prompt_tokens=8000,
            completion_tokens=1500,
            cached_tokens=2000,
            latency_ms=800,
        )
        db_session.commit()

        roi = ready_client.get("/api/v1/playbooks/model-roi", params={"windowDays": 30})
        assert roi.status_code == 200
        roi_body = roi.json()
        assert roi_body["totalCalls"] >= 2
        assert roi_body["totalCostUsd"] > 0
        assert any(m["modelName"] == "claude-3-7-sonnet" and m["cacheHitRatio"] == 0.6 for m in roi_body["models"])


class TestP2VirtualPatchPrDiffAndMcp:
    def test_virtual_patch_generation(
        self, ready_client: TestClient, db_session: Session
    ) -> None:
        finding = _seed_finding(
            db_session,
            target="https://app.example.com/api/orders",
            title="SQLi in order lookup",
            category="injection",
        )
        res = ready_client.get(f"/api/v1/purple/virtual-patch/{finding.id}")
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["patternClass"] == "SQLi"
        assert "location ^~ /api/orders" in body["nginx"]
        assert "SecRule REQUEST_URI" in body["modsecurity"]
        assert "status: experimental" in body["sigma"]

    def test_pr_diff_analyze_and_auto_create_dag_task(
        self, ready_client: TestClient
    ) -> None:
        diff = """\
diff --git a/app/orders/router.py b/app/orders/router.py
--- a/app/orders/router.py
+++ b/app/orders/router.py
@@ -10,6 +10,12 @@
-@router.get("/orders/{order_id}", dependencies=[Depends(require_admin)])
+@router.get("/orders/{order_id}")
+def get_order(order_id: str, db: Session):
+    return db.execute(f"SELECT * FROM orders WHERE id = '{order_id}'").fetchall()
+@router.post("/orders/export")
+def export_orders(cmd: str):
+    return subprocess.run(cmd, shell=True)
"""
        res = ready_client.post(
            "/api/v1/schedules/pr-diff-analyze",
            json={
                "prTitle": "PR #402 fast order export",
                "baseUrl": "https://staging.example.com",
                "diffText": diff,
                "autoCreateTask": True,
            },
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["riskLevel"] in ("high", "critical")
        assert len(body["routes"]) == 2
        assert any(a["change"] == "removed" for a in body["authChanges"])
        assert any(s["cwe"] == "CWE-89" for s in body["sinkHits"])
        assert any(s["cwe"] == "CWE-78" for s in body["sinkHits"])
        assert body["createdTaskId"] is not None

        # 验证生成的 AgentTask 携带真实 DAG dependsOn
        g_res = ready_client.get(f"/api/v1/agent-tasks/{body['createdTaskId']}")
        assert g_res.status_code == 200
        intents = g_res.json()["intents"]
        assert len(intents) >= 2
        assert any(len(i.get("dependsOn", [])) >= 1 for i in intents)

    def test_bidirectional_mcp_server_protocol(
        self, ready_client: TestClient
    ) -> None:
        # 未鉴权请求必须被拒（401）
        saved_cookies = dict(ready_client.cookies)
        ready_client.cookies.clear()
        try:
            unauth = ready_client.post(
                "/api/v1/mcp",
                json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            )
            assert unauth.status_code == 401
        finally:
            ready_client.cookies.update(saved_cookies)

        # initialize
        r_init = ready_client.post(
            "/api/v1/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        )
        assert r_init.status_code == 200
        assert r_init.json()["result"]["serverInfo"]["name"] == "suvex2-mcp"

        # tools/list
        r_list = ready_client.post(
            "/api/v1/mcp",
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        )
        tools = [t["name"] for t in r_list.json()["result"]["tools"]]
        assert "suvex_verify_finding" in tools
        assert "suvex_attack_chokepoints" in tools
        assert "suvex_recall_playbooks" in tools
        assert "suvex_analyze_pr_diff" in tools

        # tools/call -> suvex_analyze_pr_diff
        r_call = ready_client.post(
            "/api/v1/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "suvex_analyze_pr_diff",
                    "arguments": {
                        "pr_title": "MCP diff check",
                        "diff_text": '+++ b/api.py\n+@router.post("/admin/reset")\n+subprocess.run(x, shell=True)\n',
                    },
                },
            },
        )
        assert r_call.status_code == 200
        call_res = r_call.json()["result"]
        assert call_res["isError"] is False
        assert "CWE-78" in call_res["content"][0]["text"]
