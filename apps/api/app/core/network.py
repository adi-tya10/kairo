"""
KAIRO Network & Client Resolution Utilities.
Ensures secure client IP extraction for rate limiting and audit logging
without allowing untrusted clients to spoof their IP via X-Forwarded-For.
"""

import ipaddress
from urllib.parse import urlparse

from fastapi import HTTPException, Request, status


def get_client_ip(request: Request, trusted_proxies: list[str] | str | None = None) -> str:
    """
    Extracts the true client IP address safely.

    Security Rules:
    1. If request.client is None, return 'unknown'.
    2. If request.client.host is NOT in trusted_proxies, DO NOT trust X-Forwarded-For.
       Return request.client.host directly to prevent spoofing.
    3. If request.client.host IS in trusted_proxies:
       Parse X-Forwarded-For (comma-separated client IPs from left to right).
       Walk right-to-left stripping trusted proxies to identify the first untrusted IP.
       If all are trusted or format is invalid, return the leftmost valid IP.
    """
    if not request.client or not request.client.host:
        return "unknown"

    direct_ip = request.client.host.strip()
    if isinstance(trusted_proxies, str):
        proxy_list = [p.strip() for p in trusted_proxies.split(",") if p.strip()]
    elif trusted_proxies is not None:
        proxy_list = list(trusted_proxies)
    else:
        proxy_list = ["127.0.0.1", "::1"]
    trusted = set(proxy_list)

    # If the connecting client is not a trusted reverse proxy, use direct IP
    if direct_ip not in trusted:
        return direct_ip

    # Connecting client is a trusted proxy, inspect X-Forwarded-For
    xff = request.headers.get("x-forwarded-for")
    if not xff:
        return direct_ip

    hops = [ip.strip() for ip in xff.split(",") if ip.strip()]
    if not hops:
        return direct_ip

    # Walk from right to left, stripping any intermediate trusted proxies
    for hop in reversed(hops):
        if hop not in trusted:
            return hop

    # If all hops are in trusted set, return the original client (leftmost)
    return hops[0]


def validate_webhook_url(url: str) -> None:
    """
    Validates outbound webhook URLs against SSRF attacks.
    Requires HTTPS, blocks internal/private hosts, and restricts destinations to verified Slack webhook hosts.
    """
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Webhook URL must be a valid HTTPS URL.",
        )

    host = parsed.hostname.lower()
    if host in {"localhost", "127.0.0.1", "::1", "0.0.0.0", "metadata.google.internal"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Webhook URL cannot target internal or localhost hosts.",
        )

    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Webhook URL cannot target private or link-local IP ranges.",
            )
    except ValueError:
        # Hostname is a domain name, not an IP literal
        pass

    allowed_hosts = {"hooks.slack.com", "hooks.gov.slack.com"}
    if host not in allowed_hosts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Webhook URL host must be an authorized Slack webhook domain (hooks.slack.com).",
        )
