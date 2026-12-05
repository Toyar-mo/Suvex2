"""Wave 2：沙箱容器温池（Warm Pool）+ PostgreSQL `sandbox_instances` 账本原子认领。

维护 0..4 个预热待命容器（`status='warm'`），新会话启动时原子认领温池容器（`<500ms`），
后台补充新温池实例；服务关闭时全部干净销毁，杜绝容器泄漏。
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.chat.models import SandboxInstance
from app.core.ids import new_id
from app.core.timeutil import now_utc

logger = logging.getLogger("suvex.sandbox.warm_pool")


class SandboxWarmPool:
    """线程安全沙箱温池管理器（支持注入 `spawn_fn`/`destroy_fn` 便于无 Docker 单测）。"""

    def __init__(
        self,
        *,
        target_size: int = 0,
        spawn_fn: Callable[[str], str] | None = None,
        destroy_fn: Callable[[str], None] | None = None,
    ) -> None:
        self.target_size = max(0, min(int(target_size), 4))
        self._spawn_fn = spawn_fn
        self._destroy_fn = destroy_fn
        self._lock = threading.Lock()

    def replenish(self, db: Session, *, image: str = "suvex-sandbox:latest") -> list[str]:
        """将温池补足至 `target_size`，落库 `status='warm'` 账本行。"""
        if self.target_size <= 0 or self._spawn_fn is None:
            return []
        created: list[str] = []
        with self._lock:
            warm_rows = list(
                db.execute(
                    select(SandboxInstance).where(SandboxInstance.status == "warm")
                ).scalars()
            )
            need = max(0, self.target_size - len(warm_rows))
            for _ in range(need):
                cname = f"suvex-warm-{new_id('sbx')[-8:].lower()}"
                try:
                    actual_name = self._spawn_fn(cname)
                except Exception:  # noqa: BLE001
                    logger.warning("温池容器预热失败 %s", cname, exc_info=True)
                    break
                now = now_utc()
                row = SandboxInstance(
                    container_name=str(actual_name)[:96],
                    kind="warm",
                    session_id=f"warm:{actual_name}"[:64],
                    image=image,
                    status="warm",
                    created_at=now,
                    last_used_at=now,
                )
                db.add(row)
                db.commit()
                created.append(actual_name)
        return created

    def claim(self, db: Session, *, session_id: str) -> SandboxInstance | None:
        """原子认领一个温池容器绑定到 `session_id`（PG 下用 `SKIP LOCKED` 防多 Worker 争抢）。"""
        with self._lock:
            stmt = (
                select(SandboxInstance)
                .where(SandboxInstance.status == "warm")
                .order_by(SandboxInstance.created_at.asc())
                .limit(1)
            )
            if db.bind is not None and db.bind.dialect.name == "postgresql":
                stmt = stmt.with_for_update(skip_locked=True)
            row = db.execute(stmt).scalar_one_or_none()
            if row is None:
                return None
            row.kind = "chat"
            row.session_id = session_id
            row.status = "running"
            row.last_used_at = now_utc()
            db.commit()
            db.refresh(row)
            return row

    def drain(self, db: Session) -> int:
        """停机时回收所有 `status='warm'` 待命容器。"""
        count = 0
        with self._lock:
            rows = list(
                db.execute(
                    select(SandboxInstance).where(SandboxInstance.status == "warm")
                ).scalars()
            )
            for row in rows:
                if self._destroy_fn is not None:
                    try:
                        self._destroy_fn(row.container_name)
                    except Exception:  # noqa: BLE001
                        pass
                row.status = "reaped"
                row.reaped_at = now_utc()
                row.reap_reason = "warm_pool_drain"
                count += 1
            if count:
                db.commit()
        return count


def warm_pool_stats(db: Session) -> dict[str, Any]:
    warm_n = len(
        list(db.execute(select(SandboxInstance).where(SandboxInstance.status == "warm")).scalars())
    )
    running_n = len(
        list(db.execute(select(SandboxInstance).where(SandboxInstance.status == "running")).scalars())
    )
    return {"warmReady": warm_n, "running": running_n}
