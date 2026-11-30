"""Wave 4：SOC 2 Type II / 等保 2.0（MLPS 2.0）一键合规证据包导出引擎。"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit.models import AuditLog
from app.core.timeutil import now_utc
from app.findings.models import Finding
from app.purple import export as purple_export
from app.scans.models import Scan

_STANDARD_CONTROLS: dict[str, list[dict[str, str]]] = {
    "soc2": [
        {"controlId": "CC6.1", "title": "逻辑访问与授权边界控制", "evidenceSource": "Authorization Scope + RBAC"},
        {"controlId": "CC7.1", "title": "持续漏洞检测与确定性验证", "evidenceSource": "L2 Attested ProofBundle Findings"},
        {"controlId": "CC7.2", "title": "异常行为监控与虚拟补丁响应", "evidenceSource": "Purple WAF/Sigma + Audit Trail"},
        {"controlId": "CC8.1", "title": "变更安全审计（PR 增量微渗透）", "evidenceSource": "PR Diff Micro-Pentest"},
    ],
    "mlps2": [
        {"controlId": "MLPS-8.1.3", "title": "安全计算环境—身份鉴别与访问控制", "evidenceSource": "4 级 RBAC + 密文凭据库"},
        {"controlId": "MLPS-8.1.4", "title": "安全计算环境—入侵防范与漏洞闭环", "evidenceSource": "L2 实证漏洞 + 虚拟补丁草案"},
        {"controlId": "MLPS-8.1.5", "title": "安全计算环境—不可篡改安全审计", "evidenceSource": "Append-Only Audit Log"},
        {"controlId": "MLPS-8.1.6", "title": "安全区域边界—容器隔离与出站守卫", "evidenceSource": "Docker enable_icc=false + Egress Scope"},
    ],
}


def build_compliance_pack(
    db: Session, *, standard: str = "soc2", limit_findings: int = 100
) -> dict[str, Any]:
    std = (standard or "soc2").strip().lower()
    if std not in _STANDARD_CONTROLS:
        std = "soc2"

    findings = list(
        db.execute(
            select(Finding)
            .where(Finding.deleted_at.is_(None))
            .order_by(Finding.discovered_at.desc())
            .limit(max(1, min(limit_findings, 500)))
        ).scalars()
    )
    total_scans = int(db.scalar(select(func.count()).select_from(Scan)) or 0)
    authorized_scans = int(
        db.scalar(
            select(func.count())
            .select_from(Scan)
            .where(Scan.authorization_statement.is_not(None))
        )
        or 0
    )
    audit_count = int(db.scalar(select(func.count()).select_from(AuditLog)) or 0)

    verified_l2 = [f for f in findings if f.verification == "verified"]
    attested_l2 = [f for f in verified_l2 if f.attestation_sig]
    closed_or_fixed = [f for f in findings if f.status in ("fixed", "closed")]

    finding_records: list[dict[str, Any]] = []
    for f in findings[:50]:
        vp = purple_export.build_virtual_patch_bundle(f)
        finding_records.append(
            {
                "id": f.id,
                "title": f.title,
                "severity": f.severity,
                "category": f.category,
                "target": f.target,
                "verification": f.verification,
                "status": f.status,
                "attested": bool(f.attestation_sig),
                "seenCount": int(getattr(f, "seen_count", 1) or 1),
                "virtualPatchClass": vp["patternClass"],
            }
        )

    pack: dict[str, Any] = {
        "standard": std,
        "standardName": "SOC 2 Type II" if std == "soc2" else "网络安全等级保护 2.0 (MLPS 2.0)",
        "generatedAt": now_utc().isoformat(),
        "controls": _STANDARD_CONTROLS[std],
        "metrics": {
            "totalScans": total_scans,
            "authorizedScans": authorized_scans,
            "authorizationCoverage": round(authorized_scans / total_scans, 4) if total_scans else 1.0,
            "totalFindings": len(findings),
            "verifiedL2Count": len(verified_l2),
            "cryptographicallyAttestedCount": len(attested_l2),
            "remediatedCount": len(closed_or_fixed),
            "auditLogEntries": audit_count,
        },
        "findings": finding_records,
    }
    canonical = json.dumps(pack, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    pack["bundleSha256"] = hashlib.sha256(canonical).hexdigest()
    return pack
