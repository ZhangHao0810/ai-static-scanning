"""URL 安全治理辅助模块 (Phase 1.5)。

职责：
- 校验 URL 合法性
- 校验 scheme（仅允许 http/https）
- 拦截本地、回环、私网、保留地址（字面 IP）
- 对域名做 DNS 解析后再次检查解析结果，防止 SSRF 绕过
- 返回归一化后的安全 URL

错误映射：
  URL 格式错误               -> INVALID_URL
  scheme 不支持              -> UNSUPPORTED_URL_SCHEME
  直接命中本地/私网目标       -> PRIVATE_NETWORK_BLOCKED
  DNS 解析结果命中私网目标    -> SSRF_BLOCKED
"""

from __future__ import annotations

import ipaddress
import os
import socket
from urllib.parse import urlparse


class URLSecurityError(Exception):
    """URL 安全校验失败，携带结构化错误码。"""

    def __init__(self, error_code: str, message: str) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.message = message


def _is_blocked_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """判断 IP 是否属于禁止访问的地址空间（本地/私网/保留/多播/未指定）。"""
    return (
        ip.is_loopback
        or ip.is_private
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def _is_benchmark_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """判断是否命中 RFC 2544 benchmark 网段（198.18.0.0/15）。"""
    if ip.version != 4:
        return False
    return ip in ipaddress.ip_network("198.18.0.0/15")


def _allow_benchmark_dns() -> bool:
    """仅在显式开启时，允许域名解析到 benchmark 网段的代理地址。"""
    return os.getenv("URL_SECURITY_ALLOW_BENCHMARK_DNS", "false").lower() in (
        "true",
        "1",
        "yes",
    )


def check_url(url: str) -> str:
    """校验 URL 安全性，返回归一化后的安全 URL。

    按顺序执行以下检查：
    1. URL 结构解析（scheme、hostname 必须存在）
    2. scheme 必须为 http 或 https
    3. 若 hostname 是字面 IP，检查是否为私网/保留地址
    4. 若 hostname 是字面 IP 为 "localhost"，拦截
    5. 对域名执行 DNS 解析，检查所有解析结果

    Args:
        url: 待检查的 URL 字符串

    Returns:
        通过安全检查后的原始 URL（未修改）

    Raises:
        URLSecurityError: 任何安全检查失败时
    """
    # ── 1. URL 结构解析 ──
    try:
        parsed = urlparse(url)
        scheme = (parsed.scheme or "").lower()
        hostname = parsed.hostname  # 已做小写处理
    except Exception:
        raise URLSecurityError("INVALID_URL", f"Malformed URL: {url!r}")

    if not scheme:
        raise URLSecurityError("INVALID_URL", f"Malformed URL: {url!r}")

    # ── 2. scheme 校验（先于 hostname 检查，确保 file:// 等返回 UNSUPPORTED_URL_SCHEME） ──
    if scheme not in ("http", "https"):
        raise URLSecurityError(
            "UNSUPPORTED_URL_SCHEME",
            f"Unsupported URL scheme: {scheme!r}. Only 'http' and 'https' are allowed.",
        )

    # ── 3. hostname 存在性校验（scheme 检查之后） ──
    if not hostname:
        raise URLSecurityError("INVALID_URL", f"Malformed URL: {url!r}")

    # ── 5. 字面 IP 校验 ──
    try:
        ip_obj = ipaddress.ip_address(hostname)
        if _is_blocked_ip(ip_obj):
            raise URLSecurityError(
                "PRIVATE_NETWORK_BLOCKED",
                f"Access to private/reserved network address is blocked: {hostname}",
            )
        # 字面 IP 通过安全检查，无需 DNS 解析
        return url
    except ValueError:
        pass  # hostname 不是字面 IP，继续走域名检查

    # ── 6. "localhost" 显式拦截 ──
    if hostname == "localhost" or hostname.endswith(".localhost"):
        raise URLSecurityError(
            "PRIVATE_NETWORK_BLOCKED",
            f"Access to localhost is blocked: {hostname}",
        )

    # ── 7. DNS 解析后检查 ──
    try:
        addrinfos = socket.getaddrinfo(hostname, None)
    except socket.gaierror:
        # DNS 解析失败：fail-closed，不允许继续放行
        raise URLSecurityError(
            "INVALID_URL",
            f"Hostname {hostname!r} could not be resolved; URL is unreachable or invalid.",
        )

    resolved_ips: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = []
    for addrinfo in addrinfos:
        # addrinfo 结构: (family, type, proto, canonname, sockaddr)
        # sockaddr: (address, port) for IPv4, (address, port, flow, scope) for IPv6
        raw_addr = addrinfo[4][0]
        try:
            ip_obj = ipaddress.ip_address(raw_addr)
        except ValueError:
            continue
        resolved_ips.append(ip_obj)

    # 某些带安全代理/透明代理的运行环境会将公网域名统一解析到
    # 198.18.0.0/15（benchmark 网段）上的代理入口。默认仍保持阻断；
    # 仅在显式开启开关时，允许这类“域名 -> benchmark 代理地址”的解析结果。
    if resolved_ips and _allow_benchmark_dns() and all(_is_benchmark_ip(ip) for ip in resolved_ips):
        return url

    for ip_obj in resolved_ips:
        if _is_blocked_ip(ip_obj):
            raise URLSecurityError(
                "SSRF_BLOCKED",
                f"Domain {hostname!r} resolves to a private/reserved address ({ip_obj}), access blocked to prevent SSRF.",
            )

    return url
