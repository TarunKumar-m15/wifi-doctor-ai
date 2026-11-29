from __future__ import annotations

import socket

import psutil

from app.collectors.netsh_parser import normalize_mac_address
from app.models.telemetry import SystemInterfaceBrief


def collect_psutil_interfaces() -> dict[str, SystemInterfaceBrief]:
    """Read interface status, MTU, and addresses safely via psutil."""
    try:
        stats_map = psutil.net_if_stats()
        addrs_map = psutil.net_if_addrs()
    except (OSError, RuntimeError):
        return {}

    interfaces: dict[str, SystemInterfaceBrief] = {}
    af_link = getattr(psutil, "AF_LINK", None)

    for iface_name, stats in stats_map.items():
        ipv4_list: list[str] = []
        mac_address: str | None = None

        for addr in addrs_map.get(iface_name, []):
            if addr.family == socket.AF_INET and addr.address:
                if addr.address not in ipv4_list:
                    ipv4_list.append(addr.address)
            elif af_link is not None and addr.family == af_link and addr.address:
                mac_address = normalize_mac_address(addr.address)

        interfaces[iface_name] = SystemInterfaceBrief(
            name=iface_name,
            is_up=bool(stats.isup),
            mtu=stats.mtu if stats.mtu and stats.mtu > 0 else None,
            link_speed_mbps=stats.speed if stats.speed and stats.speed > 0 else None,
            ipv4_addresses=ipv4_list,
            mac_address=mac_address,
        )

    return interfaces
