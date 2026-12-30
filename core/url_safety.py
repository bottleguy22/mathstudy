"""Validate provider base URLs to prevent SSRF through arbitrary endpoints."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlsplit

_LOCAL_KINDS = {"ollama", "lmstudio", "local_openai"}
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class UnsafeBaseUrl(ValueError):
    pass


def _is_blocked(ip: ipaddress._BaseAddress, allow_local_network: bool) -> bool:
    if ip.is_unspecified or ip.is_multicast or ip.is_link_local or ip.is_reserved:
        return True
    if ip.is_loopback or ip.is_private:
        return not allow_local_network
    return not ip.is_global


def validate_base_url(base_url: str, *, provider_kind: str = "") -> str:
    """Return ``base_url`` if it is safe to request, else raise ``UnsafeBaseUrl``.

    Loopback and private networks are allowed only for providers that are local
    by design (Ollama, LM Studio, local OpenAI-compatible servers). Cloud
    providers must resolve exclusively to public addresses.
    """

    raw = (base_url or "").strip()
    if not raw:
        return raw

    try:
        parsed = urlsplit(raw)
        port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
    except ValueError as exc:
        raise UnsafeBaseUrl("base_url inválido.") from exc

    if parsed.scheme.lower() not in {"http", "https"}:
        raise UnsafeBaseUrl("base_url deve usar http:// ou https://.")
    if parsed.username or parsed.password:
        raise UnsafeBaseUrl("base_url não pode conter usuário/senha.")

    host = (parsed.hostname or "").rstrip(".").lower()
    if not host:
        raise UnsafeBaseUrl("base_url precisa de um host válido.")

    allow_local_network = provider_kind.strip().lower() in _LOCAL_KINDS

    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise UnsafeBaseUrl(f"Não foi possível resolver o host da base_url: {host}") from exc

    for info in infos:
        try:
            ip = ipaddress.ip_address(str(info[4][0]).split("%", 1)[0])
        except ValueError:
            continue
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        if _is_blocked(ip, allow_local_network):
            raise UnsafeBaseUrl("base_url aponta para um endereço interno, local ou não público.")

    return raw