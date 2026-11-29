from __future__ import annotations

import pytest

from app.collectors.ipconfig_parser import parse_ipconfig_all
from app.collectors.netsh_parser import normalize_mac_address, parse_netsh_wlan_interfaces
from app.collectors.windows_collector import WindowsTelemetryCollector
from app.core.subprocess_runner import (
    CommandExecutionResult,
    build_allowlisted_command,
    decode_windows_bytes,
    validate_probe_target,
)
from app.models.telemetry import SystemInterfaceBrief

NETSH_CONNECTED_WITH_RSSI = """
There is 1 interface on the system:

    Name                   : Wi-Fi
    Description            : MediaTek MT7921 Wi-Fi 6 802.11ax PCIe Adapter
    GUID                   : 56ab0037-0ad8-4e40-a014-cc41d9cde594
    Physical address       : 20:0b:74:90:41:79
    Interface type         : Primary
    State                  : connected
    SSID                   : Tarun’s iPhone
    AP BSSID               : 22:8c:33:80:39:d2
    Band                   : 2.4 GHz
    Channel                : 6
    Network type           : Infrastructure
    Radio type             : 802.11ax
    Authentication         : WPA2-Personal
    Cipher                 : CCMP
    Receive rate (Mbps)    : 286.8
    Transmit rate (Mbps)   : 286.8
    Signal                 : 82%
    Rssi                   : -43
    Profile                : Tarun’s iPhone
"""

NETSH_CONNECTED_NO_RSSI = """
There is 1 interface on the system:

    Name                   : Wi-Fi
    Description            : Intel(R) Wi-Fi 6E AX211 160MHz
    Physical address       : aa:bb:cc:dd:ee:ff
    State                  : connected
    SSID                   : Office:Corp-5G
    BSSID                  : 11:22:33:44:55:66
    Radio type             : 802.11ac
    Channel                : 36
    Signal                 : 64%
"""

NETSH_DISCONNECTED = """
There is 1 interface on the system:

    Name                   : Wi-Fi
    Description            : MediaTek MT7921 Wi-Fi 6 802.11ax PCIe Adapter
    GUID                   : 56ab0037-0ad8-4e40-a014-cc41d9cde594
    Physical address       : 20:0b:74:90:41:79
    Interface type         : Primary
    State                  : disconnected
    Radio status           : Hardware On
                             Software On
"""

IPCONFIG_MULTI_ADAPTER = """
Windows IP Configuration

   Host Name . . . . . . . . . . . . : TEST-LAPTOP

Wireless LAN adapter Local Area Connection* 1:

   Media State . . . . . . . . . . . : Media disconnected
   Description . . . . . . . . . . . : Microsoft Wi-Fi Direct Virtual Adapter
   Physical Address. . . . . . . . . : 22-0B-74-90-41-29

Wireless LAN adapter Wi-Fi:

   Connection-specific DNS Suffix  . :
   Description . . . . . . . . . . . : MediaTek MT7921 Wi-Fi 6 802.11ax PCIe Adapter
   Physical Address. . . . . . . . . : 20-0B-74-90-41-79
   DHCP Enabled. . . . . . . . . . . : Yes
   IPv6 Address. . . . . . . . . . . : 2409:40f0:4102:fbb7:a6af:b152:8c1a:7c8f(Preferred)
   Link-local IPv6 Address . . . . . : fe80::9a54:86bf:d615:1074%12(Preferred)
   IPv4 Address. . . . . . . . . . . : 172.20.10.5(Preferred)
   Subnet Mask . . . . . . . . . . . : 255.255.255.240
   Default Gateway . . . . . . . . . : fe80::90cd:e8ff:fee1:2564%12
                                       172.20.10.1
   DHCP Server . . . . . . . . . . . : 172.20.10.1
   DNS Servers . . . . . . . . . . . : fe80::90cd:e8ff:fee1:2564%12
                                       172.20.10.1
                                       fe80::90cd:e8ff:fee1:2564%12

Ethernet adapter Ethernet:

   Media State . . . . . . . . . . . : Media disconnected
   Description . . . . . . . . . . . : Realtek Gaming GbE Family Controller
   Physical Address. . . . . . . . . : D0-AD-08-B8-E2-93
"""


def _make_runner(netsh_stdout: str, ipconfig_stdout: str, *, netsh_error: str | None = None):
    def _runner(command_id: str, _timeout: float) -> CommandExecutionResult:
        if command_id == "netsh_interfaces":
            return CommandExecutionResult(
                command_id="netsh_interfaces",
                returncode=1 if netsh_error else 0,
                stdout=netsh_stdout,
                stderr="",
                error=netsh_error,
            )
        return CommandExecutionResult(
            command_id="ipconfig_all",
            returncode=0,
            stdout=ipconfig_stdout,
            stderr="",
        )

    return _runner


def test_parse_netsh_connected_with_explicit_rssi_and_unicode_ssid():
    parsed = parse_netsh_wlan_interfaces(NETSH_CONNECTED_WITH_RSSI)
    assert parsed.status == "ok"
    assert len(parsed.interfaces) == 1
    iface = parsed.interfaces[0]
    assert iface.name == "Wi-Fi"
    assert iface.ssid == "Tarun’s iPhone"
    assert iface.bssid == "22:8C:33:80:39:D2"
    assert iface.mac_address == "20:0B:74:90:41:79"
    assert iface.frequency_band == "2.4 GHz"
    assert iface.channel == 6
    assert iface.radio_type == "802.11ax"
    assert iface.signal_percent == 82
    assert iface.rssi_dbm == -43
    assert iface.receive_rate_mbps == 286.8


def test_parse_netsh_never_fabricates_rssi_from_signal_percent():
    parsed = parse_netsh_wlan_interfaces(NETSH_CONNECTED_NO_RSSI)
    assert parsed.status == "ok"
    iface = parsed.interfaces[0]
    assert iface.ssid == "Office:Corp-5G"
    assert iface.signal_percent == 64
    assert iface.rssi_dbm is None
    assert iface.frequency_band is None  # Never guessed from channel alone.


def test_parse_ipconfig_handles_virtual_adapters_and_multiline_ipv6_ipv4():
    adapters = parse_ipconfig_all(IPCONFIG_MULTI_ADAPTER)
    assert len(adapters) == 3
    wifi = adapters[1]
    assert wifi.adapter_name == "Wi-Fi"
    assert wifi.mac_address == "20:0B:74:90:41:79"
    assert wifi.ipv4_addresses == ["172.20.10.5"]
    assert wifi.subnet_masks == ["255.255.255.240"]
    assert wifi.default_gateways == ["fe80::90cd:e8ff:fee1:2564%12", "172.20.10.1"]
    assert wifi.dns_servers == ["fe80::90cd:e8ff:fee1:2564%12", "172.20.10.1"]
    assert adapters[0].media_disconnected is True


def test_collector_correlates_netsh_ipconfig_and_psutil():
    psutil_data = {
        "Wi-Fi": SystemInterfaceBrief(
            name="Wi-Fi",
            is_up=True,
            mtu=1500,
            link_speed_mbps=None,
            ipv4_addresses=["172.20.10.5"],
            mac_address="20:0B:74:90:41:79",
        )
    }
    collector = WindowsTelemetryCollector(
        command_runner=_make_runner(NETSH_CONNECTED_WITH_RSSI, IPCONFIG_MULTI_ADAPTER),
        psutil_reader=lambda: psutil_data,
        platform_name="Windows",
    )
    telemetry = collector.collect()
    assert telemetry.collection_status == "connected"
    assert telemetry.ssid == "Tarun’s iPhone"
    assert telemetry.local_ip_address == "172.20.10.5"
    assert telemetry.default_gateway == "172.20.10.1"
    assert telemetry.dns_servers == ["fe80::90cd:e8ff:fee1:2564%12", "172.20.10.1"]
    assert telemetry.interface_status == "up"
    assert telemetry.mtu == 1500
    assert telemetry.field_sources["ssid"] == "netsh_wlan"
    assert telemetry.field_sources["local_ip_address"] == "ipconfig_all"
    assert telemetry.field_sources["interface_status"] == "psutil"


def test_collector_handles_disconnected_wifi():
    collector = WindowsTelemetryCollector(
        command_runner=_make_runner(NETSH_DISCONNECTED, ""),
        psutil_reader=lambda: {
            "Wi-Fi": SystemInterfaceBrief(name="Wi-Fi", is_up=False, mtu=1500)
        },
        platform_name="Windows",
    )
    telemetry = collector.collect()
    assert telemetry.collection_status == "disconnected"
    assert telemetry.adapter_name == "Wi-Fi"
    assert telemetry.adapter_status == "disconnected"
    assert telemetry.interface_status == "down"
    assert telemetry.ssid is None
    assert telemetry.signal_percent is None
    assert telemetry.rssi_dbm is None
    assert telemetry.local_ip_address is None


def test_collector_handles_no_adapter():
    collector = WindowsTelemetryCollector(
        command_runner=_make_runner("There is no wireless interface on the system.\n", ""),
        psutil_reader=dict,
        platform_name="Windows",
    )
    telemetry = collector.collect()
    assert telemetry.collection_status == "no_adapter"
    assert telemetry.ssid is None
    assert telemetry.interfaces == []


def test_collector_handles_wlansvc_stopped():
    collector = WindowsTelemetryCollector(
        command_runner=_make_runner(
            "The Wireless AutoConfig Service (wlansvc) is not running.\n", ""
        ),
        psutil_reader=dict,
        platform_name="Windows",
    )
    telemetry = collector.collect()
    assert telemetry.collection_status == "service_unavailable"


def test_collector_handles_unsupported_platform():
    collector = WindowsTelemetryCollector(
        command_runner=_make_runner("", ""),
        psutil_reader=dict,
        platform_name="Linux",
    )
    telemetry = collector.collect()
    assert telemetry.collection_status == "unsupported_platform"
    assert telemetry.is_simulated is False
    assert telemetry.ssid is None


def test_collector_handles_command_timeout_error():
    collector = WindowsTelemetryCollector(
        command_runner=_make_runner("", "", netsh_error="Command 'netsh_interfaces' timed out."),
        psutil_reader=dict,
        platform_name="Windows",
    )
    telemetry = collector.collect()
    assert telemetry.collection_status == "error"
    assert "timed out" in telemetry.status_message


def test_collector_uses_psutil_ipv4_fallback_when_ipconfig_absent():
    collector = WindowsTelemetryCollector(
        command_runner=_make_runner(NETSH_CONNECTED_NO_RSSI, ""),
        psutil_reader=lambda: {
            "Wi-Fi": SystemInterfaceBrief(
                name="Wi-Fi",
                is_up=True,
                mtu=1500,
                ipv4_addresses=["192.168.1.44"],
                mac_address="AA:BB:CC:DD:EE:FF",
            )
        },
        platform_name="Windows",
    )
    telemetry = collector.collect()
    assert telemetry.local_ip_address == "192.168.1.44"
    assert telemetry.field_sources["local_ip_address"] == "psutil"


def test_security_and_decoding_helpers():
    assert normalize_mac_address("20-0b-74-90-41-79") == "20:0B:74:90:41:79"
    assert normalize_mac_address("invalid") is None
    assert validate_probe_target("1.1.1.1") == "1.1.1.1"
    assert validate_probe_target("cloudflare.com") == "cloudflare.com"
    with pytest.raises(ValueError):
        validate_probe_target("1.1.1.1 && calc.exe")
    with pytest.raises(ValueError):
        validate_probe_target("")
    with pytest.raises(ValueError):
        build_allowlisted_command("arbitrary_cmd")  # type: ignore[arg-type]

    assert decode_windows_bytes("Tarun’s iPhone".encode()) == "Tarun’s iPhone"
    assert isinstance(decode_windows_bytes(b"\xff\xfeinvalid"), str)
