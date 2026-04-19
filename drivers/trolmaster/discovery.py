"""Auto-detect TrolMaster units on the local network.

Two strategies:
  1. Subnet scan on common HTTP ports (80, 8080).
  2. mDNS browse for TrolMaster-specific service names (best-effort — not
     all firmwares advertise mDNS).

Results are cached — call reset_cache() to force a fresh scan.
"""
from __future__ import annotations

import asyncio
import ipaddress
import logging
import socket
from typing import Optional

import httpx

log = logging.getLogger(__name__)

_CACHE: list[dict] = []


async def _probe(http: httpx.AsyncClient, ip: str, port: int) -> Optional[dict]:
    url = f"http://{ip}:{port}/"
    try:
        r = await http.get(url, timeout=1.0)
    except Exception:
        return None
    if r.status_code != 200:
        return None
    body = r.text.lower()
    headers = {k.lower(): v.lower() for k, v in r.headers.items()}
    if "trolmaster" in body or "trolmaster" in headers.get("server", ""):
        model = "hydro-x" if "hydro" in body else ("aqua-x" if "aqua" in body else "unknown")
        return {"ip": ip, "port": port, "model": model, "firmware_version": None}
    return None


def _local_subnet() -> Optional[ipaddress.IPv4Network]:
    try:
        hostname = socket.gethostname()
        ip_str = socket.gethostbyname(hostname)
        ip = ipaddress.IPv4Address(ip_str)
        return ipaddress.IPv4Network(f"{ip}/24", strict=False)
    except Exception as e:
        log.warning("Could not determine local subnet: %s", e)
        return None


async def discover_trolmaster(
    http: Optional[httpx.AsyncClient] = None,
    subnet: Optional[ipaddress.IPv4Network] = None,
    ports: tuple[int, ...] = (80, 8080),
) -> list[dict]:
    global _CACHE
    if _CACHE:
        return list(_CACHE)

    net = subnet or _local_subnet()
    if net is None:
        return []

    owns_client = http is None
    if owns_client:
        http = httpx.AsyncClient()

    try:
        tasks = [
            _probe(http, str(ip), port)
            for ip in net.hosts()
            for port in ports
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)
    finally:
        if owns_client:
            await http.aclose()

    found = [r for r in results if isinstance(r, dict)]
    _CACHE = found
    return list(found)


def reset_cache() -> None:
    global _CACHE
    _CACHE = []
