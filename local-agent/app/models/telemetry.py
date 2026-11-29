from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

MeasurementSource = Literal[
    "netsh_wlan",
    "ipconfig_all",
    "psutil",
    "simulation_fixture",
    "unavailable",
]

TelemetryCollectionStatus = Literal[
    "connected",
    "disconnected",
    "no_adapter",
    "service_unavailable",
    "unsupported_platform",
    "error",
]


class WifiInterfaceSummary(BaseModel):
    """Normalized details for a single wireless adapter."""

    name: str
    description: str | None = None
    guid: str | None = None
    mac_address: str | None = None
    interface_type: str | None = None
    state: str | None = None
    is_up: bool | None = None
    ssid: str | None = None
    bssid: str | None = None
    signal_percent: int | None = Field(default=None, ge=0, le=100)
    # Populated ONLY when explicitly emitted by Windows (never computed from signal_percent).
    rssi_dbm: int | None = Field(default=None, ge=-120, le=0)
    frequency_band: str | None = None
    channel: int | None = Field(default=None, ge=1, le=233)
    radio_type: str | None = None
    authentication: str | None = None
    cipher: str | None = None
    receive_rate_mbps: float | None = Field(default=None, ge=0.0)
    transmit_rate_mbps: float | None = Field(default=None, ge=0.0)
    mtu: int | None = Field(default=None, gt=0)
    local_ipv4: str | None = None
    subnet_mask: str | None = None
    ipv6_addresses: list[str] = Field(default_factory=list)
    default_gateway_ipv4: str | None = None
    default_gateways: list[str] = Field(default_factory=list)
    dns_servers: list[str] = Field(default_factory=list)
    dhcp_enabled: bool | None = None
    dhcp_server: str | None = None


class SystemInterfaceBrief(BaseModel):
    """Lightweight summary of any OS network interface via psutil."""

    name: str
    is_up: bool
    mtu: int | None = None
    link_speed_mbps: int | None = None
    ipv4_addresses: list[str] = Field(default_factory=list)
    mac_address: str | None = None


class NetworkTelemetry(BaseModel):
    """Normalized telemetry snapshot for the active/primary wireless adapter."""

    collected_at: datetime
    platform: str
    collection_status: TelemetryCollectionStatus
    status_message: str
    is_simulated: bool = False
    adapter_name: str | None = None
    adapter_description: str | None = None
    adapter_status: str | None = None
    interface_status: str | None = None
    mac_address: str | None = None
    ssid: str | None = None
    bssid: str | None = None
    signal_percent: int | None = Field(default=None, ge=0, le=100)
    # Explicitly sourced RSSI only; never derived from percentage.
    rssi_dbm: int | None = Field(default=None, ge=-120, le=0)
    frequency_band: str | None = None
    channel: int | None = Field(default=None, ge=1, le=233)
    radio_type: str | None = None
    authentication: str | None = None
    cipher: str | None = None
    receive_rate_mbps: float | None = Field(default=None, ge=0.0)
    transmit_rate_mbps: float | None = Field(default=None, ge=0.0)
    local_ip_address: str | None = None
    subnet_mask: str | None = None
    ipv6_addresses: list[str] = Field(default_factory=list)
    default_gateway: str | None = None
    default_gateways: list[str] = Field(default_factory=list)
    dns_servers: list[str] = Field(default_factory=list)
    mtu: int | None = Field(default=None, gt=0)
    field_sources: dict[str, MeasurementSource] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    interfaces: list[WifiInterfaceSummary] = Field(default_factory=list)


class InterfaceInventoryResponse(BaseModel):
    """Inventory of wireless adapters and general OS network interfaces."""

    collected_at: datetime
    platform: str
    status: TelemetryCollectionStatus
    status_message: str
    wifi_interfaces: list[WifiInterfaceSummary] = Field(default_factory=list)
    system_interfaces: list[SystemInterfaceBrief] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
