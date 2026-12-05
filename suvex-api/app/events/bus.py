"""Suvex 2.1 异步实时事件总线（ActivityEventBus）。

解决 v1 同步轮询 SSE 的两个架构瓶颈：
1. 同步生成器在 Starlette 线程池中每连接占 1 条线程且每秒空轮询 DB；
2. 1 秒轮询粒度导致事件到达延迟高。

本总线采用「事务提交后唤醒 + AsyncIO 队列扇出 + DB 游标权威重放」设计：
- 写侧可在任意同步/异步线程通过 `publish(scan_id)` 通知（由 SQLAlchemy
  `after_commit` 钩子触发，保证 DB 事务已提交可见）；
- 读侧通过 `async with activity_bus.subscribe(scan_id=...) as queue:` 零线程
  等待实时推送，平均延迟 <50ms；
- 即使存在跨进程写库场景，SSE 仍保留低频兜底检查与 `Last-Event-ID` 断点补发。
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone

_log = logging.getLogger(__name__)
PG_NOTIFY_CHANNEL = "suvex_activity_events"


@dataclass(slots=True)
class _Subscriber:
    sub_id: int
    scan_id: str | None
    loop: asyncio.AbstractEventLoop
    queue: asyncio.Queue[str]


class ActivityEventBus:
    """线程安全的异步事件通知总线（支持单进程内存 + PostgreSQL LISTEN/NOTIFY 跨 Worker 扇出）。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._next_id = 1
        self._subs: dict[int, _Subscriber] = {}
        self._total_published = 0
        self._last_published_at: float | None = None
        # P1-1：PostgreSQL LISTEN/NOTIFY 跨进程桥接状态（零 Redis 依赖）。
        self._origin_id = f"{os.getpid()}-{os.urandom(3).hex()}"
        self._pg_dsn: str | None = None
        self._pg_stop = threading.Event()
        self._pg_thread: threading.Thread | None = None
        self._pg_connected = False
        self._pg_notified = 0
        self._pg_received = 0

    @staticmethod
    def _to_psycopg_dsn(database_url: str) -> str | None:
        url = (database_url or "").strip()
        if not url.startswith("postgresql"):
            return None
        return url.replace("postgresql+psycopg://", "postgresql://", 1)

    def start_pg_listener(self, database_url: str) -> bool:
        """在 PostgreSQL 环境下启动后台 LISTEN 线程以支持 `--workers > 1` 跨进程实时推送。"""
        dsn = self._to_psycopg_dsn(database_url)
        if not dsn:
            return False
        with self._lock:
            if self._pg_thread is not None and self._pg_thread.is_alive():
                return True
            self._pg_dsn = dsn
            self._pg_stop.clear()
            t = threading.Thread(
                target=self._pg_listen_loop,
                args=(dsn,),
                name="activity-bus-pg-listen",
                daemon=True,
            )
            self._pg_thread = t
            t.start()
        return True

    def stop_pg_listener(self) -> None:
        """优雅停止 PG LISTEN 线程。"""
        self._pg_stop.set()
        with self._lock:
            t = self._pg_thread
            self._pg_thread = None
            self._pg_connected = False
        if t is not None and t.is_alive():
            t.join(timeout=2.0)

    def _pg_listen_loop(self, dsn: str) -> None:
        try:
            import psycopg
        except ImportError:
            return
        while not self._pg_stop.is_set():
            conn = None
            try:
                conn = psycopg.connect(dsn, autocommit=True, connect_timeout=5)
                conn.execute(f"LISTEN {PG_NOTIFY_CHANNEL}")
                with self._lock:
                    self._pg_connected = True
                while not self._pg_stop.is_set():
                    for notify in conn.notifies(timeout=1.5):
                        if self._pg_stop.is_set():
                            break
                        payload = notify.payload or ""
                        origin, sep, scan_id = payload.partition(":")
                        if not sep or not scan_id or origin == self._origin_id:
                            continue
                        with self._lock:
                            self._pg_received += 1
                        self._fanout_local(scan_id)
            except Exception:  # noqa: BLE001
                with self._lock:
                    self._pg_connected = False
                if not self._pg_stop.is_set():
                    _log.debug("ActivityEventBus PG LISTEN 断开，3 秒后重试", exc_info=True)
                    self._pg_stop.wait(3.0)
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:  # noqa: BLE001
                        pass
        with self._lock:
            self._pg_connected = False

    def _notify_pg_peers(self, scan_id: str) -> None:
        dsn = self._pg_dsn
        if not dsn or not self._pg_connected:
            return
        try:
            import psycopg

            payload = f"{self._origin_id}:{scan_id}"[:240]
            with psycopg.connect(dsn, autocommit=True, connect_timeout=2) as conn:
                conn.execute("SELECT pg_notify(%s, %s)", (PG_NOTIFY_CHANNEL, payload))
            with self._lock:
                self._pg_notified += 1
        except Exception:  # noqa: BLE001
            _log.debug("ActivityEventBus PG NOTIFY 发送失败（本地已投递）", exc_info=True)

    @asynccontextmanager
    async def subscribe(
        self, *, scan_id: str | None = None
    ) -> AsyncIterator[asyncio.Queue[str]]:
        """注册异步订阅者，退出上下文时自动清理。"""
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=64)
        with self._lock:
            sub_id = self._next_id
            self._next_id += 1
            self._subs[sub_id] = _Subscriber(
                sub_id=sub_id,
                scan_id=scan_id,
                loop=loop,
                queue=queue,
            )
        try:
            yield queue
        finally:
            with self._lock:
                self._subs.pop(sub_id, None)

    def _fanout_local(self, scan_id: str) -> int:
        with self._lock:
            targets = [
                sub
                for sub in self._subs.values()
                if sub.scan_id is None or sub.scan_id == scan_id
            ]

        woken = 0
        for sub in targets:
            if sub.loop.is_closed():
                continue
            try:
                sub.loop.call_soon_threadsafe(self._enqueue_nowait, sub.queue, scan_id)
                woken += 1
            except RuntimeError:
                continue
        return woken

    def publish(self, scan_id: str) -> int:
        """从任意线程广播某条扫描产生了新事件，并跨 PG Worker 扇出；返回本地唤醒订阅数。"""
        with self._lock:
            self._total_published += 1
            self._last_published_at = time.time()
            has_pg = self._pg_connected
        woken = self._fanout_local(scan_id)
        if has_pg:
            self._notify_pg_peers(scan_id)
        return woken

    @staticmethod
    def _enqueue_nowait(queue: asyncio.Queue[str], scan_id: str) -> None:
        """队列满时丢弃冗余唤醒信号（消费者醒来后会从 DB 拉取全部增量）。"""
        try:
            queue.put_nowait(scan_id)
        except asyncio.QueueFull:
            pass

    def stats(self) -> dict[str, object]:
        with self._lock:
            active = len(self._subs)
            published = self._total_published
            last_ts = self._last_published_at
            pg_connected = self._pg_connected
            pg_notified = self._pg_notified
            pg_received = self._pg_received
        return {
            "mode": "pg-listen-notify" if pg_connected else "async-event-bus",
            "pgBridgeConnected": pg_connected,
            "pgNotified": pg_notified,
            "pgReceived": pg_received,
            "activeSubscribers": active,
            "totalPublished": published,
            "lastPublishedAt": (
                datetime.fromtimestamp(last_ts, tz=timezone.utc).isoformat()
                if last_ts is not None
                else None
            ),
        }


activity_bus = ActivityEventBus()
