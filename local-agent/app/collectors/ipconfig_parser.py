from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass, field

from app.collectors.netsh_parser import normalize_mac_address

_ADAPTER_HEADER_RE = re.compile(r"^([A-Za-z][A-Za-z0-9\s/-]*?)\s+adapter\s+(.+?):\s*$")
_KEY_VALUE_RE = re.compile(r"^\s{1,6}([A-Za-z0-9][^:]*?)\s*(?:\.\s*)*:\s*(.*)$")
_STATUS_TAG_RE = re.compile(r"\([^)]*\)\s*$")


@dataclass(slots=True)
class ParsedIpconfigAdapter:
    """Normalized representation of an adapter block in `ipconfig /all`."""

    adapter_type: str
    adapter_name: str
    media_disconnected: bool = False
    description: str | None = None
    mac_address: str | None = None
    dhcp_enabled: bool | None = None
    dhcp_server: str | None = None
    ipv4_addresses: list[str] = field(default_factory=list)
    subnet_masks: list[str] = field(default_factory=list)
    ipv6_addresses: list[str] = field(default_factory=list)
    default_gateways: list[str] = field(default_factory=list)
    dns_servers: list[str] = field(default_factory=list)


def _clean_ip_value(raw: str) -> tuple[str | None, int | None]:
    """Strip status tags like `(Preferred)` and validate an IPv4/IPv6 token."""
    cleaned = _STATUS_TAG_RE.sub("", raw.strip()).strip()
    if not cleaned:
        return None, None
    addr_without_zone = cleaned.split("%", 1)[0]
    try:
        parsed = ipaddress.ip_address(addr_without_zone)
        return cleaned, parsed.version
    except ValueError:
        return None, None


def _append_unique(items: list[str], value: str) -> None:
    if value not in items:
        items.append(value)


def _apply_ipconfig_field(adapter: ParsedIpconfigAdapter, key: str, value: str) -> None:
    val = value.strip()
    if not val:
        return

    if key == "media state":
        if "disconnected" in val.lower():
            adapter.media_disconnected = True
    elif key == "description":
        adapter.description = val
    elif key == "physical address":
        adapter.mac_address = normalize_mac_address(val)
    elif key == "dhcp enabled":
        lowered = val.lower()
        if lowered == "yes":
            adapter.dhcp_enabled = True
        elif lowered == "no":
            adapter.dhcp_enabled = False
    elif key == "dhcp server":
        ip_val, _ = _clean_ip_value(val)
        if ip_val:
            adapter.dhcp_server = ip_val
    elif key in {"ipv4 address", "autoconfiguration ipv4 address"}:
        ip_val, version = _clean_ip_value(val)
        if ip_val and version == 4:
            _append_unique(adapter.ipv4_addresses, ip_val)
    elif key == "subnet mask":
        ip_val, version = _clean_ip_value(val)
        if ip_val and version == 4:
            _append_unique(adapter.subnet_masks, ip_val)
    elif key in {"ipv6 address", "temporary ipv6 address", "link-local ipv6 address"}:
        ip_val, version = _clean_ip_value(val)
        if ip_val and version == 6:
            _append_unique(adapter.ipv6_addresses, ip_val)
    elif key == "default gateway":
        ip_val, _ = _clean_ip_value(val)
        if ip_val:
            _append_unique(adapter.default_gateways, ip_val)
    elif key == "dns servers":
        ip_val, _ = _clean_ip_value(val)
        if ip_val:
            _append_unique(adapter.dns_servers, ip_val)


def parse_ipconfig_all(output: str) -> list[ParsedIpconfigAdapter]:
    """Safely parse `ipconfig /all` output including multi-line IPv6/IPv4 fields."""
    if not output or not output.strip():
        return []

    adapters: list[ParsedIpconfigAdapter] = []
    current_adapter: ParsedIpconfigAdapter | None = None
    last_key: str | None = None

    for raw_line in output.splitlines():
        if not raw_line.strip():
            continue

        # Adapter headers start at column 0 without leading indentation.
        if not raw_line[0].isspace():
            header_match = _ADAPTER_HEADER_RE.match(raw_line.strip())
            if header_match:
                current_adapter = ParsedIpconfigAdapter(
                    adapter_type=header_match.group(1).strip(),
                    adapter_name=header_match.group(2).strip(),
                )
                adapters.append(current_adapter)
                last_key = None
            else:
                last_key = None
            continue

        if current_adapter is None:
            continue

        # Deeply indented lines (>= 8 spaces) are continuation values (including IPv6 with colons).
        leading_spaces = len(raw_line) - len(raw_line.lstrip(" "))
        if leading_spaces >= 8 and last_key is not None:
            _apply_ipconfig_field(current_adapter, last_key, raw_line.strip())
            continue

        kv_match = _KEY_VALUE_RE.match(raw_line)
        if kv_match:
            normalized_key = " ".join(kv_match.group(1).rstrip(" .").strip().lower().split())
            last_key = normalized_key
            _apply_ipconfig_field(current_adapter, normalized_key, kv_match.group(2))
        else:
            last_key = None

    return adapters
