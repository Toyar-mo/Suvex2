"""Wave 2：统一透明 Egress Proxy（SNI / Host / IPv4 + IPv6 实时 Scope 代理）。

解决纯 `iptables DOCKER-USER` IPv4 规则的 3 大盲区：
1. IPv6 出站规则缺失；
2. CDN IP 漂移导致按 IP 白名单放行滞后或误杀；
3. 容器内 Browser 跳转 / Python / curl 绕过单点应用层检查。

零外部依赖：纯 Python `asyncio` 实现 HTTP 代理与 HTTPS `CONNECT` 隧道，
在建立任何上游 TCP 连接前同时校验：
- Host / SNI 是否在当前会话授权 Scope 内；
- DNS 解析出的**全部** IPv4 与 IPv6 地址是否命中私网/环回/云元数据地址（SSRF 防护）。
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import socket
from collections.abc import Callable
from urllib.parse import urlsplit

logger = logging.getLogger("suvex.egress_proxy")

_BLOCKED_NETWORKS = (
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("fe80::/10"),
)


def _is_private_or_meta_ip(ip_str: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip_str.strip("[]"))
    except ValueError:
        return True
    if addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_multicast or addr.is_reserved:
        return True
    return any(addr in net for net in _BLOCKED_NETWORKS)


def check_egress_target(
    host: str,
    port: int,
    *,
    allowed_hosts: set[str] | frozenset[str] | None = None,
    allow_private: bool = False,
    resolver: Callable[[str, int], list[str]] | None = None,
) -> tuple[bool, str]:
    """确定性 Egress 校验：域名 Scope + IPv4/IPv6 DNS 解析私网拦截。"""
    clean_host = (host or "").strip().strip("[]").lower().rstrip(".")
    if not clean_host or port <= 0 or port > 65535:
        return False, f"非法目标地址: {host}:{port}"

    if allowed_hosts:
        matched = False
        for rule in allowed_hosts:
            r = (rule or "").strip().lower().rstrip(".")
            if not r:
                continue
            if r.startswith("*."):
                suffix = r[1:]
                if clean_host == r[2:] or clean_host.endswith(suffix):
                    matched = True
                    break
            elif clean_host == r:
                matched = True
                break
        if not matched:
            return False, f"Egress Proxy 拦截：目标主机 `{clean_host}` 不在授权 Scope 白名单内。"

    if not allow_private:
        # 若直接是 IP 字面量，先检查
        try:
            ipaddress.ip_address(clean_host)
            ips = [clean_host]
        except ValueError:
            if resolver is not None:
                try:
                    ips = resolver(clean_host, port)
                except OSError as exc:
                    return False, f"Egress Proxy DNS 解析失败 ({clean_host}): {exc}"
            else:
                try:
                    infos = socket.getaddrinfo(clean_host, port, type=socket.SOCK_STREAM)
                    ips = list({info[4][0] for info in infos if info and info[4]})
                except OSError as exc:
                    return False, f"Egress Proxy DNS 解析失败 ({clean_host}): {exc}"
        if not ips:
            return False, f"Egress Proxy DNS 未返回地址: {clean_host}"
        for ip_str in ips:
            if _is_private_or_meta_ip(ip_str):
                return (
                    False,
                    f"Egress Proxy 拦截：`{clean_host}` 解析到私网/回环/元数据地址 `{ip_str}`（IPv4/IPv6 SSRF 防护）。",
                )

    return True, "ok"


async def _pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while True:
            chunk = await reader.read(16384)
            if not chunk:
                break
            writer.write(chunk)
            await writer.drain()
    except Exception:  # noqa: BLE001
        pass
    finally:
        try:
            writer.close()
        except Exception:  # noqa: BLE001
            pass


class EgressProxyServer:
    """轻量透明 Egress HTTP/CONNECT 代理服务（单进程内可按需启停）。"""

    def __init__(
        self,
        *,
        host: str = "127.0.0.1",
        port: int = 18082,
        allowed_hosts: set[str] | None = None,
        allow_private: bool = False,
    ) -> None:
        self.host = host
        self.port = port
        self.allowed_hosts: set[str] = set(allowed_hosts or ())
        self.allow_private = allow_private
        self._server: asyncio.AbstractServer | None = None

    async def start(self) -> None:
        if self._server is not None:
            return
        self._server = await asyncio.start_server(self._handle_client, self.host, self.port)
        logger.info("Egress Proxy 已监听 %s:%d", self.host, self.port)

    async def stop(self) -> None:
        if self._server is None:
            return
        self._server.close()
        await self._server.wait_closed()
        self._server = None
        logger.info("Egress Proxy 已停止")

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        piped = False
        try:
            try:
                head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=10.0)
            except Exception:  # noqa: BLE001
                return

            first_line = head.split(b"\r\n", 1)[0].decode("latin-1", errors="ignore")
            parts = first_line.split()
            if len(parts) < 3:
                writer.write(b"HTTP/1.1 400 Bad Request\r\n\r\n")
                await writer.drain()
                return

            method, target = parts[0].upper(), parts[1]
            try:
                if method == "CONNECT":
                    if target.startswith("["):
                        bracket_end = target.find("]")
                        if bracket_end < 0:
                            raise ValueError("unclosed IPv6 bracket")
                        host = target[1:bracket_end].strip()
                        rest = target[bracket_end + 1 :]
                        if rest.startswith(":"):
                            port = int(rest[1:])
                        elif rest == "":
                            port = 443
                        else:
                            raise ValueError("invalid CONNECT target")
                    elif ":" in target:
                        host_part, port_str = target.rsplit(":", 1)
                        host = host_part.strip()
                        port = int(port_str)
                    else:
                        host = target.strip()
                        port = 443
                else:
                    parsed = urlsplit(target)
                    host = (parsed.hostname or "").strip()
                    port = parsed.port or (443 if parsed.scheme == "https" else 80)
                if not host or not (1 <= port <= 65535):
                    raise ValueError("invalid host or port")
            except ValueError:
                writer.write(b"HTTP/1.1 400 Bad Request\r\n\r\n")
                await writer.drain()
                return

            def _check_and_resolve() -> tuple[bool, str, list[str]]:
                resolved: list[str] = []

                def _capture_resolver(h: str, p: int) -> list[str]:
                    infos = socket.getaddrinfo(h, p, type=socket.SOCK_STREAM)
                    ips = list({info[4][0] for info in infos if info and info[4]})
                    resolved.extend(ips)
                    return ips

                ok_inner, reason_inner = check_egress_target(
                    host,
                    port,
                    allowed_hosts=self.allowed_hosts or None,
                    allow_private=self.allow_private,
                    resolver=_capture_resolver,
                )
                if ok_inner and not resolved:
                    try:
                        ipaddress.ip_address(host.strip("[]"))
                        resolved.append(host.strip("[]"))
                    except ValueError:
                        pass
                return ok_inner, reason_inner, resolved

            ok, reason, validated_ips = await asyncio.to_thread(_check_and_resolve)
            if not ok:
                body = reason.encode("utf-8")
                writer.write(
                    b"HTTP/1.1 403 Forbidden\r\nContent-Type: text/plain; charset=utf-8\r\n"
                    + f"Content-Length: {len(body)}\r\n\r\n".encode("ascii")
                    + body
                )
                await writer.drain()
                return

            connect_targets = validated_ips or [host]
            up_reader = up_writer = None
            last_exc: Exception | None = None
            for target_ip in connect_targets:
                try:
                    up_reader, up_writer = await asyncio.wait_for(
                        asyncio.open_connection(target_ip, port), timeout=10.0
                    )
                    break
                except Exception as exc:  # noqa: BLE001
                    last_exc = exc
            if up_reader is None or up_writer is None:
                body = f"Upstream connect failed: {last_exc}".encode("utf-8")
                writer.write(
                    b"HTTP/1.1 502 Bad Gateway\r\nContent-Type: text/plain\r\n"
                    + f"Content-Length: {len(body)}\r\n\r\n".encode("ascii")
                    + body
                )
                await writer.drain()
                return

            if method == "CONNECT":
                writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                await writer.drain()
            else:
                up_writer.write(head)
                await up_writer.drain()

            piped = True
            await asyncio.gather(
                _pipe(reader, up_writer),
                _pipe(up_reader, writer),
                return_exceptions=True,
            )
        finally:
            if not piped:
                try:
                    writer.close()
                except Exception:  # noqa: BLE001
                    pass
