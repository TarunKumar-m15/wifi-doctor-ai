from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

NetshStatus = Literal["ok", "no_adapter", "service_unavailable", "empty"]

_MAC_HEX_RE = re.compile(r"^[0-9a-fA-F]{12}$")


def normalize_mac_address(raw: str | None) -> str | None:
    """Normalize MAC addresses (e.g. 20-0b-74-90-41-79 -> 20:0B:74:90:41:79)."""
    if not raw:
        return None
    hex_only = re.sub(r"[^0-9a-fA-F]", "", raw)
    if not _MAC_HEX_RE.match(hex_only):
        return None
    pairs = [hex_only[i : i + 2].upper() for i in range(0, 12, 2)]
    return ":".join(pairs)


def _safe_int(raw: str | None, *, minimum: int | None = None, maximum: int | None = None) -> int | None:
    if raw is None:
        return None
    cleaned = raw.strip().rstrip("%").strip()
    if not cleaned:
        return None
    try:
        value = int(cleaned)
    except ValueError:
        return None
    if minimum is not None and value < minimum:
        return None
    if maximum is not None and value > maximum:
        return None
    return value


def _safe_float(raw: str | None, *, minimum: float | None = None) -> float | None:
    if raw is None:
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    try:
        value = float(cleaned)
    except ValueError:
        return None
    if minimum is not None and value < minimum:
        return None
    return value


@dataclass(slots=True)
class ParsedNetshInterface:
    """Parsed fields from one interface block of `netsh wlan show interfaces`."""

    name: str
    description: str | None = None
    guid: str | None = None
    mac_address: str | None = None
    interface_type: str | None = None
    state: str | None = None
    ssid: str | None = None
    bssid: str | None = None
    frequency_band: str | None = None
    channel: int | None = None
    radio_type: str | None = None
    authentication: str | None = None
    cipher: str | None = None
    receive_rate_mbps: float | None = None
    transmit_rate_mbps: float | None = None
    signal_percent: int | None = None
    # Strictly populated only if Windows emits an explicit `Rssi` line.
    rssi_dbm: int | None = None


@dataclass(slots=True)
class NetshParseResult:
    """Result of parsing `netsh wlan show interfaces` stdout."""

    status: NetshStatus
    interfaces: list[ParsedNetshInterface] = field(default_factory=list)
    notice: str | None = None


def _finalize_interface_block(fields: dict[str, str]) -> ParsedNetshInterface | None:
    name = fields.get("name", "").strip()
    if not name:
        return None

    state_raw = fields.get("state")
    state = state_raw.strip().lower() if state_raw and state_raw.strip() else None

    bssid_raw = fields.get("ap bssid") or fields.get("bssid")
    ssid_raw = fields.get("ssid")
    ssid = ssid_raw.strip() if ssid_raw and ssid_raw.strip() else None

    return ParsedNetshInterface(
        name=name,
        description=fields.get("description") or None,
        guid=fields.get("guid") or None,
        mac_address=normalize_mac_address(fields.get("physical address")),
        interface_type=fields.get("interface type") or None,
        state=state,
        ssid=ssid,
        bssid=normalize_mac_address(bssid_raw),
        frequency_band=fields.get("band") or None,
        channel=_safe_int(fields.get("channel"), minimum=1, maximum=233),
        radio_type=fields.get("radio type") or None,
        authentication=fields.get("authentication") or None,
        cipher=fields.get("cipher") or None,
        receive_rate_mbps=_safe_float(fields.get("receive rate (mbps)"), minimum=0.0),
        transmit_rate_mbps=_safe_float(fields.get("transmit rate (mbps)"), minimum=0.0),
        signal_percent=_safe_int(fields.get("signal"), minimum=0, maximum=100),
        rssi_dbm=_safe_int(fields.get("rssi"), minimum=-120, maximum=0),
    )


def parse_netsh_wlan_interfaces(output: str) -> NetshParseResult:
    """Safely parse `netsh wlan show interfaces` output without fabricating missing fields."""
    if not output or not output.strip():
        return NetshParseResult(status="empty", notice="No output returned by netsh.")

    lowered = output.lower()
    if "there is no wireless interface on the system" in lowered:
        return NetshParseResult(
            status="no_adapter",
            notice="Windows reported no wireless interface on this system.",
        )
    if "wlansvc" in lowered or (
        "wireless autoconfig service" in lowered and "not running" in lowered
    ):
        return NetshParseResult(
            status="service_unavailable",
            notice="Windows Wireless AutoConfig Service (wlansvc) is not running.",
        )

    interfaces: list[ParsedNetshInterface] = []
    current_fields: dict[str, str] = {}

    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line:
            if current_fields:
                parsed = _finalize_interface_block(current_fields)
                if parsed is not None:
                    interfaces.append(parsed)
                current_fields = {}
            continue

        if ":" not in line:
            continue

        raw_key, raw_val = line.split(":", 1)
        key = " ".join(raw_key.strip().lower().split())
        val = raw_val.strip()

        # Skip header summary lines like "There is 1 interface on the system:"
        if key.startswith(("there is ", "there are ")):
            continue

        # Start a new block if Windows omits blank lines between adapters.
        if key == "name" and "name" in current_fields:
            parsed = _finalize_interface_block(current_fields)
            if parsed is not None:
                interfaces.append(parsed)
            current_fields = {}

        if val:
            current_fields[key] = val

    if current_fields:
        parsed = _finalize_interface_block(current_fields)
        if parsed is not None:
            interfaces.append(parsed)

    if not interfaces:
        return NetshParseResult(
            status="empty",
            notice="No wireless interface blocks could be parsed from netsh output.",
        )

    return NetshParseResult(status="ok", interfaces=interfaces)
