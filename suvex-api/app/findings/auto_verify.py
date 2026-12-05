"""新漏洞确定性自动验证（Option A 升级：淘汰裸线程 LLM 自证）。

优先对附带 `proof_bundle` 的新建漏洞执行 **0-Token 确定性验证**（`proof_validator.run_proof_bundle`）；
无 `proof_bundle` 时仅落库一条可追踪的持久化 `AgentTask` 待编排执行，不再偷偷拉起不可控裸线程烧模型 Token。
"""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.agents import graph_service
from app.findings import proof_validator
from app.findings.models import Finding
from app.scans.models import Scan

log = logging.getLogger("suvex.findings.auto_verify")


def schedule(
    db: Session,
    scan: Scan,
    finding_ids: tuple[str, ...],
    *,
    limit: int = 3,
) -> list[str]:
    """为新建漏洞执行确定性验证或登记可追踪验证任务，返回处理/登记的 ID 列表。"""
    handled: list[str] = []
    for finding_id in finding_ids[: max(0, limit)]:
        finding = db.get(Finding, finding_id)
        if finding is None or finding.deleted_at is not None:
            continue

        # 1. 有结构化 ProofBundle：直接同步执行 0-Token 确定性复测，通过即签发 L2 签章
        if isinstance(finding.proof_bundle, dict) and finding.proof_bundle.get("kind"):
            try:
                outcome = proof_validator.run_proof_bundle(db, finding)
                handled.append(f"proof:{finding.id}:{'pass' if outcome.passed else 'fail'}")
                continue
            except Exception:  # noqa: BLE001
                db.rollback()
                log.warning("确定性自动验证失败 finding=%s", finding.id, exc_info=True)

        # 2. 无 ProofBundle 但有 PoC/证据：仅登记持久化 AgentTask（不再启裸线程烧 LLM 自证）
        if not (finding.poc_code or finding.detail_evidence):
            continue
        owner = scan.authorized_by or f"scan:{scan.id}"
        task = graph_service.create_task(
            db,
            created_by=owner,
            title=f"[待验证] {finding.title}"[:200],
            objective=f"为漏洞 {finding.id} 构造结构化 ProofBundle 并执行确定性验证。",
            scope=finding.target,
        )
        graph_service.add_goal(
            db,
            task=task,
            text=f"为 {finding.id} 完成确定性 ProofBundle 验证并签发 L2 签章",
        )
        graph_service.add_intent(
            db,
            task=task,
            summary=f"核验漏洞 {finding.id}（{finding.target}）并写入 ProofBundle",
            priority=9,
        )
        handled.append(task.id)

    if handled:
        log.info("扫描 %s 完成 %d 条漏洞自动验证/登记", scan.id, len(handled))
    return handled


__all__ = ["schedule"]
