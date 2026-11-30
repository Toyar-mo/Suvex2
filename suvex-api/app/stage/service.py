"""受管暂存服务（v1.83）。"""

from __future__ import annotations

import secrets
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.ids import new_id
from app.core.timeutil import now_utc
from app.stage.models import ManagedStage, StageOobHit

MAX_TTL_MINUTES = 120
DEFAULT_TTL_MINUTES = 15


def _validate_name(name: str) -> str:
    value = (name or "").strip()
    if not value:
        raise ApiError.validation("name 不能为空")
    if "/" in value or "\\" in value or ".." in value:
        raise ApiError.validation("name 只能是文件名，不能包含路径")
    return value[:255]


def create_text(
    db: Session,
    *,
    name: str,
    content: str,
    ttl_minutes: int = DEFAULT_TTL_MINUTES,
    content_type: str = "text/plain",
    created_by: str = "",
) -> ManagedStage:
    ttl = max(1, min(int(ttl_minutes or DEFAULT_TTL_MINUTES), MAX_TTL_MINUTES))
    row = ManagedStage(
        id=new_id("stage"),
        token=secrets.token_urlsafe(24),
        name=_validate_name(name),
        content=content,
        content_type=(content_type or "text/plain")[:120],
        size=len(content.encode("utf-8")),
        created_by=created_by,
        expires_at=now_utc() + timedelta(minutes=ttl),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def list_active(db: Session, *, created_by: str, limit: int = 100) -> list[ManagedStage]:
    return list(
        db.execute(
            select(ManagedStage)
            .where(
                ManagedStage.created_by == created_by,
                ManagedStage.expires_at > now_utc(),
            )
            .order_by(ManagedStage.created_at.desc())
            .limit(limit)
        ).scalars()
    )


def resolve(db: Session, *, token: str, name: str) -> ManagedStage | None:
    row = db.execute(
        select(ManagedStage).where(
            ManagedStage.token == token, ManagedStage.name == name
        )
    ).scalar_one_or_none()
    if row is None or row.expires_at <= now_utc():
        return None
    if row.downloaded_at is None:
        row.downloaded_at = now_utc()
        db.commit()
    return row


def purge_expired(db: Session) -> int:
    result = db.execute(delete(ManagedStage).where(ManagedStage.expires_at <= now_utc()))
    db.commit()
    return int(result.rowcount or 0)


def delete_row(db: Session, stage_id: str) -> bool:
    row = db.get(ManagedStage, stage_id)
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True


# ── P1-2：OOB 回调接收器（盘活 managed_stage 作为带外实证通道）────────────────


def create_oob_token(
    db: Session,
    *,
    label: str = "oob",
    ttl_minutes: int = 30,
    created_by: str = "",
) -> ManagedStage:
    """签发一个带硬 TTL 的 OOB 回调令牌。"""
    safe_label = (label or "oob").strip().replace("/", "_")[:120] or "oob"
    return create_text(
        db,
        name=f"__oob__{safe_label}",
        content="oob-probe",
        ttl_minutes=ttl_minutes,
        content_type="text/plain",
        created_by=created_by,
    )


def record_oob_hit(
    db: Session,
    *,
    token: str,
    method: str,
    source_ip: str,
    path: str,
    headers: dict[str, str],
    body_preview: str = "",
) -> StageOobHit | None:
    """记录一次真实 OOB 回调；令牌不存在或已过期则返回 None。"""
    stage = db.execute(
        select(ManagedStage).where(ManagedStage.token == token)
    ).scalar_one_or_none()
    if stage is None or stage.expires_at <= now_utc():
        return None
    safe_headers = {
        str(k)[:64]: str(v)[:256]
        for k, v in list((headers or {}).items())[:24]
        if str(k).lower() not in ("authorization", "cookie")
    }
    hit = StageOobHit(
        id=new_id("oob"),
        token=token[:64],
        method=(method or "GET")[:16].upper(),
        source_ip=(source_ip or "")[:64],
        path=(path or "")[:512],
        headers_json=safe_headers,
        body_preview=(body_preview or "")[:2000],
        received_at=now_utc(),
    )
    db.add(hit)
    if stage.downloaded_at is None:
        stage.downloaded_at = hit.received_at
    db.commit()
    db.refresh(hit)
    return hit


def list_oob_hits(db: Session, *, token: str, limit: int = 50) -> list[StageOobHit]:
    return list(
        db.execute(
            select(StageOobHit)
            .where(StageOobHit.token == token)
            .order_by(StageOobHit.received_at.desc())
            .limit(max(1, min(limit, 200)))
        ).scalars()
    )
