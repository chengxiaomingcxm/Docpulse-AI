"""出站 URL 安全校验器（SSRF 防护）。

用于在公开云端 Demo / 多租户场景下，防止通过用户可控的 URL（如 Webhook target_url、
BYOK 自定义 Base URL）探测宿主机回环服务、内网地址或云厂商实例元数据端点
（AWS/GCP/Azure 169.254.169.254、阿里云 100.100.100.200 等）。

若企业客户在完全隔离的内网私有化部署中需要对接本地 Ollama / 内网 ERP，
可在 backend/.env 中显式设置 ALLOW_PRIVATE_NETWORK_URLS=true 放行内网地址。
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

from app.config import settings

# 运营商级 NAT（包含阿里云元数据 100.100.100.200）
_CGNAT_NET = ipaddress.ip_network("100.64.0.0/10")

_BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "ip6-localhost",
    "ip6-loopback",
    "metadata",
    "metadata.google.internal",
    "metadata.goog",
    "instance-data",
}

_BLOCKED_HOST_SUFFIXES = (
    ".localhost",
    ".local",
    ".internal",
    ".localdomain",
    ".home.arpa",
)


def _is_forbidden_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """判断单个 IP 是否属于禁止访问的非公网地址（兼容 IPv4-mapped IPv6）。"""
    # 若为 IPv4-mapped IPv6（如 ::ffff:127.0.0.1 / ::ffff:169.254.169.254），先解包为 IPv4 检查
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        ip_obj = ip_obj.ipv4_mapped

    if (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    ):
        return True

    if isinstance(ip_obj, ipaddress.IPv4Address) and ip_obj in _CGNAT_NET:
        return True

    return False


def validate_outbound_url(
    url: str,
    *,
    field_name: str = "URL",
    allow_private: bool | None = None,
    resolve_dns: bool = True,
) -> str:
    """校验出站 URL 安全性，拦截非 http(s) 协议与内网/回环/云元数据地址。

    校验不通过时抛出 ValueError（调用方可转换为 HTTP 400）。
    """
    cleaned = (url or "").strip()
    if not cleaned:
        raise ValueError(f"{field_name} cannot be empty")

    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"{field_name} must use http:// or https:// protocol")
    if not parsed.hostname:
        raise ValueError(f"{field_name} must include a valid hostname")
    if parsed.username or parsed.password:
        raise ValueError(f"{field_name} must not contain embedded credentials")

    allow_priv = (
        settings.allow_private_network_urls if allow_private is None else allow_private
    )
    if allow_priv:
        return cleaned

    hostname = parsed.hostname.strip().lower().rstrip(".")

    # 1. 拦截已知本地/内网/云元数据主机名
    if hostname in _BLOCKED_HOSTNAMES or any(
        hostname.endswith(sfx) for sfx in _BLOCKED_HOST_SUFFIXES
    ):
        raise ValueError(
            f"SSRF blocked: {field_name} targets a restricted local/internal hostname ({hostname})"
        )

    # 2. 若主机名本身是 IP 字面量（IPv4 或 IPv6），直接校验网段
    try:
        literal_ip = ipaddress.ip_address(hostname)
    except ValueError:
        literal_ip = None

    if literal_ip is not None:
        if _is_forbidden_ip(literal_ip):
            raise ValueError(
                f"SSRF blocked: {field_name} targets a private, loopback, or metadata IP ({literal_ip})"
            )
        return cleaned

    # 3. 域名 DNS 解析校验（防止域名解析到 127.0.0.1 / 169.254.169.254 / 内网 IP）
    if resolve_dns:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        try:
            addr_infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise ValueError(
                f"SSRF blocked: could not resolve hostname ({hostname})"
            ) from exc

        if not addr_infos:
            raise ValueError(f"SSRF blocked: hostname resolved to no IP addresses ({hostname})")

        for info in addr_infos:
            sockaddr = info[4]
            ip_str = str(sockaddr[0]).split("%")[0]
            try:
                resolved_ip = ipaddress.ip_address(ip_str)
            except ValueError:
                continue
            if _is_forbidden_ip(resolved_ip):
                raise ValueError(
                    f"SSRF blocked: {field_name} resolves to a private, loopback, or metadata IP ({resolved_ip})"
                )

    return cleaned
