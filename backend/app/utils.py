"""Filesystem, network, and time utilities for AlphaBooth."""

from __future__ import annotations

import os
import shutil
import socket
from datetime import datetime, timezone
from pathlib import Path


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def atomic_write_bytes(target_path: Path, data: bytes) -> None:
    """Write bytes atomically using a same-directory temporary file and os.replace."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_suffix(f"{target_path.suffix}.tmp")
    with open(tmp_path, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp_path, target_path)


def get_disk_free_gb(path: Path) -> float:
    """Return free disk space in gigabytes for the partition containing path."""
    target = path if path.exists() else path.parent
    target.mkdir(parents=True, exist_ok=True)
    usage = shutil.disk_usage(target)
    return round(usage.free / (1024 ** 3), 2)


def get_lan_ipv4_addresses() -> list[str]:
    """Discover non-loopback IPv4 addresses for LAN sharing (iPad / phones)."""
    addresses: list[str] = []

    # Best-effort primary outbound interface detection without external traffic.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("10.255.255.255", 1))
            primary_ip = sock.getsockname()[0]
            if primary_ip and not primary_ip.startswith("127."):
                addresses.append(primary_ip)
    except OSError:
        pass

    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = str(info[4][0])
            if ip and not ip.startswith("127.") and ip not in addresses:
                addresses.append(ip)
    except OSError:
        pass

    if not addresses:
        addresses.append("127.0.0.1")
    return addresses
