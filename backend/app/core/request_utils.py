"""Request metadata helpers that honor only explicitly trusted reverse proxies."""

import ipaddress
from fastapi import Request

from app.core.config import settings


def get_client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "127.0.0.1"
    try:
        peer_ip = ipaddress.ip_address(peer)
    except ValueError:
        return "127.0.0.1"

    trusted_networks = []
    for raw_network in (settings.TRUSTED_PROXY_IPS or "").split(","):
        try:
            trusted_networks.append(ipaddress.ip_network(raw_network.strip(), strict=False))
        except ValueError:
            continue
    if not any(peer_ip in network for network in trusted_networks):
        return str(peer_ip)

    forwarded = request.headers.get("x-forwarded-for", "")
    if not forwarded:
        return str(peer_ip)
    chain = [part.strip() for part in forwarded.split(",") if part.strip()]
    for candidate in reversed(chain):
        try:
            candidate_ip = ipaddress.ip_address(candidate)
        except ValueError:
            continue
        if not any(candidate_ip in network for network in trusted_networks):
            return str(candidate_ip)
    return str(peer_ip)
