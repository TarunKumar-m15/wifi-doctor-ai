from __future__ import annotations

import ipaddress
import platform
from collections.abc import Callable
from datetime import UTC, datetime

from app.collectors.ipconfig_parser import ParsedIpconfigAdapter, parse_ipconfig_all
from app.collectors.netsh_parser import parse_netsh_wlan_interfaces
from app.collectors.psutil_collector import collect_psutil_interfaces
from app.core.subprocess_runner import CommandExecutionResult, run_allowlisted_command
from app.models.telemetry import (
    InterfaceInventoryResponse,
    MeasurementSource,
    NetworkTelemetry,
    SystemInterfaceBrief,
    WifiInterfaceSummary,
)

CommandRunner = Callable[[str, float], CommandExecutionResult]
PsutilReader = Callable[[], dict[str, SystemInterfaceBrief]]


def _default_command_runner(command_id: str, timeout_seconds: float) -> CommandExecutionResult:
    return run_allowlisted_command(command_id, timeout_seconds=timeout_seconds)  # type: ignore[arg-type]


def _pick_primary_ipv4(addresses: list[str]) -> str | None:
    for addr in addresses:
        candidate = addr.split("%", 1)[0]
        try:
            if ipaddress.ip_address(candidate).version == 4:
                return addr
        except ValueError:
            continue
    return None


def _match_ipconfig_adapter(
    iface_name: str,
    description: str | None,
    mac_address: str | None,
    ipconfig_adapters: list[ParsedIpconfigAdapter],
) -> ParsedIpconfigAdapter | None:
    """Match a netsh wireless interface to its ipconfig /all block accurately."""
    if mac_address:
        for block in ipconfig_adapters:
            if block.mac_address and block.mac_address == mac_address:
                return block

    lowered_name = iface_name.strip().lower()
    for block in ipconfig_adapters:
        if block.adapter_name.strip().lower() == lowered_name:
            return block

    if description:
        lowered_desc = description.strip().lower()
        for block in ipconfig_adapters:
            if block.description and block.description.strip().lower() == lowered_desc:
                return block

    return None


def _match_psutil_interface(
    iface_name: str,
    mac_address: str | None,
    psutil_map: dict[str, SystemInterfaceBrief],
) -> SystemInterfaceBrief | None:
    if iface_name in psutil_map:
        return psutil_map[iface_name]
    lowered = iface_name.strip().lower()
    for key, brief in psutil_map.items():
        if key.strip().lower() == lowered:
            return brief
    if mac_address:
        for brief in psutil_map.values():
            if brief.mac_address and brief.mac_address == mac_address:
                return brief
    return None


class WindowsTelemetryCollector:
    """Collects and normalizes actual Windows Wi-Fi and IP network telemetry."""

    def __init__(
        self,
        *,
        command_timeout_seconds: float = 5.0,
        command_runner: CommandRunner | None = None,
        psutil_reader: PsutilReader | None = None,
        platform_name: str | None = None,
    ) -> None:
        self._timeout = command_timeout_seconds
        self._run_command = command_runner or _default_command_runner
        self._read_psutil = psutil_reader or collect_psutil_interfaces
        self._platform_name = platform_name or platform.system()

    def collect(self) -> NetworkTelemetry:
        now = datetime.now(UTC)
        psutil_map = self._read_psutil()

        if self._platform_name != "Windows":
            return NetworkTelemetry(
                collected_at=now,
                platform=self._platform_name,
                collection_status="unsupported_platform",
                status_message=(
                    f"Windows wireless telemetry collection is unavailable on '{self._platform_name}'. "
                    "Run the local agent on Windows or use simulation mode."
                ),
            )

        netsh_res = self._run_command("netsh_interfaces", self._timeout)
        ipconfig_res = self._run_command("ipconfig_all", self._timeout)
        warnings: list[str] = []

        if netsh_res.error:
            return NetworkTelemetry(
                collected_at=now,
                platform=self._platform_name,
                collection_status="error",
                status_message=netsh_res.error,
                warnings=[netsh_res.error],
            )

        parsed_netsh = parse_netsh_wlan_interfaces(netsh_res.stdout)
        if parsed_netsh.status == "no_adapter":
            return NetworkTelemetry(
                collected_at=now,
                platform=self._platform_name,
                collection_status="no_adapter",
                status_message=parsed_netsh.notice or "No wireless adapter detected.",
            )
        if parsed_netsh.status == "service_unavailable":
            return NetworkTelemetry(
                collected_at=now,
                platform=self._platform_name,
                collection_status="service_unavailable",
                status_message=parsed_netsh.notice or "WLAN AutoConfig service is not running.",
            )
        if parsed_netsh.status == "empty" or not parsed_netsh.interfaces:
            msg = parsed_netsh.notice or (
                netsh_res.stderr.strip() or "Failed to detect wireless interfaces from netsh."
            )
            return NetworkTelemetry(
                collected_at=now,
                platform=self._platform_name,
                collection_status="error",
                status_message=msg,
                warnings=[msg],
            )

        if ipconfig_res.error:
            warnings.append(ipconfig_res.error)
            ipconfig_adapters: list[ParsedIpconfigAdapter] = []
        else:
            ipconfig_adapters = parse_ipconfig_all(ipconfig_res.stdout)

        summaries: list[WifiInterfaceSummary] = []
        for parsed_wlan in parsed_netsh.interfaces:
            ip_block = _match_ipconfig_adapter(
                parsed_wlan.name,
                parsed_wlan.description,
                parsed_wlan.mac_address,
                ipconfig_adapters,
            )
            ps_brief = _match_psutil_interface(parsed_wlan.name, parsed_wlan.mac_address, psutil_map)

            local_ipv4 = ip_block.ipv4_addresses[0] if ip_block and ip_block.ipv4_addresses else None
            if local_ipv4 is None and ps_brief and ps_brief.ipv4_addresses:
                local_ipv4 = ps_brief.ipv4_addresses[0]

            default_gateways = list(ip_block.default_gateways) if ip_block else []
            primary_gateway = _pick_primary_ipv4(default_gateways) or (
                default_gateways[0] if default_gateways else None
            )

            summaries.append(
                WifiInterfaceSummary(
                    name=parsed_wlan.name,
                    description=parsed_wlan.description or (ip_block.description if ip_block else None),
                    guid=parsed_wlan.guid,
                    mac_address=parsed_wlan.mac_address or (ip_block.mac_address if ip_block else None),
                    interface_type=parsed_wlan.interface_type,
                    state=parsed_wlan.state,
                    is_up=ps_brief.is_up if ps_brief else None,
                    ssid=parsed_wlan.ssid,
                    bssid=parsed_wlan.bssid,
                    signal_percent=parsed_wlan.signal_percent,
                    rssi_dbm=parsed_wlan.rssi_dbm,
                    frequency_band=parsed_wlan.frequency_band,
                    channel=parsed_wlan.channel,
                    radio_type=parsed_wlan.radio_type,
                    authentication=parsed_wlan.authentication,
                    cipher=parsed_wlan.cipher,
                    receive_rate_mbps=parsed_wlan.receive_rate_mbps,
                    transmit_rate_mbps=parsed_wlan.transmit_rate_mbps,
                    mtu=ps_brief.mtu if ps_brief else None,
                    local_ipv4=local_ipv4,
                    subnet_mask=ip_block.subnet_masks[0] if ip_block and ip_block.subnet_masks else None,
                    ipv6_addresses=list(ip_block.ipv6_addresses) if ip_block else [],
                    default_gateway_ipv4=primary_gateway,
                    default_gateways=default_gateways,
                    dns_servers=list(ip_block.dns_servers) if ip_block else [],
                    dhcp_enabled=ip_block.dhcp_enabled if ip_block else None,
                    dhcp_server=ip_block.dhcp_server if ip_block else None,
                )
            )

        # Select primary connected interface if present, otherwise first detected wireless adapter.
        primary = next((item for item in summaries if item.state == "connected"), summaries[0])
        primary_ip_block = _match_ipconfig_adapter(
            primary.name,
            primary.description,
            primary.mac_address,
            ipconfig_adapters,
        )
        primary_psutil = _match_psutil_interface(primary.name, primary.mac_address, psutil_map)

        is_connected = primary.state == "connected"
        collection_status = "connected" if is_connected else "disconnected"
        if is_connected:
            status_message = (
                f"Connected to '{primary.ssid}' via {primary.name}"
                if primary.ssid
                else f"Wireless adapter '{primary.name}' is connected."
            )
        else:
            status_message = (
                f"Wireless adapter '{primary.name}' is {primary.state or 'disconnected'}."
            )

        field_sources: dict[str, MeasurementSource] = {}
        for field_name, val in (
            ("adapter_name", primary.name),
            ("adapter_description", primary.description),
            ("adapter_status", primary.state),
            ("mac_address", primary.mac_address),
            ("ssid", primary.ssid),
            ("bssid", primary.bssid),
            ("signal_percent", primary.signal_percent),
            ("rssi_dbm", primary.rssi_dbm),
            ("frequency_band", primary.frequency_band),
            ("channel", primary.channel),
            ("radio_type", primary.radio_type),
            ("authentication", primary.authentication),
            ("cipher", primary.cipher),
            ("receive_rate_mbps", primary.receive_rate_mbps),
            ("transmit_rate_mbps", primary.transmit_rate_mbps),
        ):
            if val is not None:
                field_sources[field_name] = "netsh_wlan"

        if primary.local_ipv4 is not None:
            if primary_ip_block and primary_ip_block.ipv4_addresses:
                field_sources["local_ip_address"] = "ipconfig_all"
            elif primary_psutil and primary_psutil.ipv4_addresses:
                field_sources["local_ip_address"] = "psutil"

        if primary.subnet_mask is not None:
            field_sources["subnet_mask"] = "ipconfig_all"
        if primary.ipv6_addresses:
            field_sources["ipv6_addresses"] = "ipconfig_all"
        if primary.default_gateway_ipv4 is not None or primary.default_gateways:
            field_sources["default_gateway"] = "ipconfig_all"
        if primary.dns_servers:
            field_sources["dns_servers"] = "ipconfig_all"
        if primary.is_up is not None:
            field_sources["interface_status"] = "psutil"
        if primary.mtu is not None:
            field_sources["mtu"] = "psutil"

        interface_status: str | None = None
        if primary.is_up is True:
            interface_status = "up"
        elif primary.is_up is False:
            interface_status = "down"

        return NetworkTelemetry(
            collected_at=now,
            platform=self._platform_name,
            collection_status=collection_status,
            status_message=status_message,
            is_simulated=False,
            adapter_name=primary.name,
            adapter_description=primary.description,
            adapter_status=primary.state,
            interface_status=interface_status,
            mac_address=primary.mac_address,
            ssid=primary.ssid,
            bssid=primary.bssid,
            signal_percent=primary.signal_percent,
            rssi_dbm=primary.rssi_dbm,
            frequency_band=primary.frequency_band,
            channel=primary.channel,
            radio_type=primary.radio_type,
            authentication=primary.authentication,
            cipher=primary.cipher,
            receive_rate_mbps=primary.receive_rate_mbps,
            transmit_rate_mbps=primary.transmit_rate_mbps,
            local_ip_address=primary.local_ipv4,
            subnet_mask=primary.subnet_mask,
            ipv6_addresses=primary.ipv6_addresses,
            default_gateway=primary.default_gateway_ipv4,
            default_gateways=primary.default_gateways,
            dns_servers=primary.dns_servers,
            mtu=primary.mtu,
            field_sources=field_sources,
            warnings=warnings,
            interfaces=summaries,
        )

    def collect_inventory(self) -> InterfaceInventoryResponse:
        """Return both wireless interfaces and general psutil system interfaces."""
        telemetry = self.collect()
        psutil_map = self._read_psutil()
        return InterfaceInventoryResponse(
            collected_at=telemetry.collected_at,
            platform=telemetry.platform,
            status=telemetry.collection_status,
            status_message=telemetry.status_message,
            wifi_interfaces=telemetry.interfaces,
            system_interfaces=list(psutil_map.values()),
            warnings=telemetry.warnings,
        )
