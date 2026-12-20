"""SSRF protection (FR-010, NFR-S-03). Used by the scraper before every request and redirect."""
import ipaddress
import socket
from urllib.parse import urlparse


class UnsafeURL(ValueError):
    """Raised when a URL must not be fetched."""


def _is_public(ip: ipaddress._BaseAddress) -> bool:
    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def assert_public_http_url(url: str) -> str:
    """Return the hostname if the URL is http(s) and every address it resolves to is public."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise UnsafeURL("Only http and https links are allowed.")
    host = parsed.hostname
    if not host:
        raise UnsafeURL("The link has no host name.")
    try:  # a literal IP address
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is not None:
        if not _is_public(literal):
            raise UnsafeURL("This address is not allowed.")
        return host
    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
    except socket.gaierror as exc:
        raise UnsafeURL("The host name could not be resolved.") from exc
    if not infos:
        raise UnsafeURL("The host name could not be resolved.")
    for info in infos:
        if not _is_public(ipaddress.ip_address(info[4][0])):
            raise UnsafeURL("This address is not allowed.")
    return host
