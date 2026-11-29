from __future__ import annotations

import io
import struct
import time
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.api.packet_routes import get_capture_manager, get_pcap_analyzer, get_tshark_detector
from app.core.config import LocalAgentSettings
from app.main import create_app
from app.models.packet import (
    PacketCaptureStartRequest,
    PacketCorrelationContext,
    PacketInterfacesResponse,
    TSharkStatusInfo,
)
from app.models.telemetry import NetworkTelemetry, WifiInterfaceSummary
from app.packet.capture_service import (
    CaptureBusyError,
    CaptureValidationError,
    PacketCaptureManager,
)
from app.packet.packet_rules import evaluate_packet_findings
from app.packet.pcap_analyzer import (
    InvalidCaptureFileError,
    PcapAnalyzer,
    parse_tshark_fields_output,
    validate_pcap_file,
)
from app.packet.tshark_detector import (
    TSharkCommandOutput,
    TSharkDetector,
    parse_tshark_interfaces,
    parse_tshark_version,
    resolve_tshark_executable,
)

SAMPLE_TSHARK_VERSION = """TShark (Wireshark) 4.6.10 (v4.6.10-0-geac916f07299).

Runtime info:
  +Npcap 1.89, libpcap 1.10.7 (64-bit time_t)
"""

SAMPLE_TSHARK_INTERFACES = r"""
1. \Device\NPF_{1BC47379-260D-49ED-8BAB-8EA9B147C15A} (Local Area Connection* 1)
2. \Device\NPF_{E6780940-3EBE-4798-A3A4-6355518AC85F} (Bluetooth Network Connection)
3. \Device\NPF_{C69F625E-0FC1-44DE-8633-9B837075DFA3} (Ethernet)
4. \Device\NPF_Loopback (Adapter for loopback traffic capture)
5. \Device\NPF_{56AB0037-0AD8-4E40-A014-CC41D9CDE594} (Wi-Fi)
6. etwdump (Event Tracing for Windows (ETW) reader)
"""


def _tsv(*cols: str) -> str:
    return "\t".join(cols)


def _build_minimal_valid_pcap_bytes() -> bytes:
    """Build a valid 24-byte PCAP global header + one 60-byte Ethernet/IPv4/UDP packet."""
    global_hdr = struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1)
    eth = b"\xff" * 6 + b"\x00\x11\x22\x33\x44\x55" + b"\x08\x00"
    ip = (
        b"\x45\x00\x00\x1c\x00\x01\x00\x00\x40\x11\x00\x00"
        + b"\xc0\xa8\x01\x0a"
        + b"\x01\x01\x01\x01"
    )
    udp = struct.pack("!HHHH", 5353, 53, 8, 0)
    pkt_data = eth + ip + udp
    pkt_hdr = struct.pack("<IIII", 1700000000, 0, len(pkt_data), len(pkt_data))
    return global_hdr + pkt_hdr + pkt_data


class _FakeCollector:
    def __init__(self, connected: bool = True) -> None:
        self._connected = connected

    def collect(self) -> NetworkTelemetry:
        return NetworkTelemetry(
            collected_at=datetime.now(UTC),
            platform="Windows",
            collection_status="connected" if self._connected else "disconnected",
            status_message="Connected" if self._connected else "Disconnected",
            adapter_name="Wi-Fi",
            adapter_description="MediaTek MT7921 Wi-Fi 6",
            ssid="Lab-5G" if self._connected else None,
            frequency_band="5 GHz" if self._connected else None,
            channel=36 if self._connected else None,
            signal_percent=81 if self._connected else None,
            interfaces=[
                WifiInterfaceSummary(
                    name="Wi-Fi",
                    description="MediaTek MT7921 Wi-Fi 6",
                    guid="56ab0037-0ad8-4e40-a014-cc41d9cde594",
                    state="connected" if self._connected else "disconnected",
                )
            ],
        )


def test_tshark_executable_detection_paths():
    win_default = resolve_tshark_executable(
        None,
        path_exists=lambda p: p == r"C:\Program Files\Wireshark\tshark.exe",
        which_fn=lambda _n: None,
    )
    assert win_default == r"C:\Program Files\Wireshark\tshark.exe"

    win_x86 = resolve_tshark_executable(
        None,
        path_exists=lambda p: p == r"C:\Program Files (x86)\Wireshark\tshark.exe",
        which_fn=lambda _n: None,
    )
    assert win_x86 == r"C:\Program Files (x86)\Wireshark\tshark.exe"

    custom = resolve_tshark_executable(
        r"D:\Tools\Wireshark\tshark.exe",
        path_exists=lambda p: p == r"D:\Tools\Wireshark\tshark.exe",
        which_fn=lambda _n: None,
    )
    assert custom == r"D:\Tools\Wireshark\tshark.exe"

    # Rejects arbitrary non-tshark executable names even if configured
    rejected = resolve_tshark_executable(
        r"C:\Windows\System32\cmd.exe",
        path_exists=lambda _p: True,
        which_fn=lambda _n: None,
    )
    assert rejected is None


def test_tshark_version_and_interface_enumeration_and_missing_npcap_and_permissions():
    ver, npcap_ver = parse_tshark_version(SAMPLE_TSHARK_VERSION)
    assert ver == "4.6.10"
    assert npcap_ver == "1.89"

    # Non-index-5 placement still identifies Wi-Fi dynamically via GUID
    reordered = (
        r"1. \Device\NPF_{56AB0037-0AD8-4E40-A014-CC41D9CDE594} (Wi-Fi)" "\n"
        r"2. \Device\NPF_{C69F625E-0FC1-44DE-8633-9B837075DFA3} (Ethernet)" "\n"
        r"3. \Device\NPF_{E6780940-3EBE-4798-A3A4-6355518AC85F} (Bluetooth Network Connection)" "\n"
        r"4. \Device\NPF_Loopback (Adapter for loopback traffic capture)" "\n"
        "5. etwdump (Event Tracing for Windows (ETW) reader)"
    )
    ifaces = parse_tshark_interfaces(
        reordered,
        active_wifi_guid="56ab0037-0ad8-4e40-a014-cc41d9cde594",
        active_wifi_name="Wi-Fi",
        active_wifi_description="MediaTek MT7921 Wi-Fi 6",
    )
    by_cat = {i.category: i for i in ifaces}
    assert by_cat["wifi"].is_active_wifi is True
    assert by_cat["wifi"].index == 1
    assert by_cat["ethernet"].is_capturable is True
    assert by_cat["bluetooth"].is_capturable is True
    assert by_cat["loopback"].is_capturable is True
    assert by_cat["other"].is_capturable is False  # etwdump

    # Missing Npcap simulation
    def missing_npcap_runner(args: list[str], _t: float) -> TSharkCommandOutput:
        if "-v" in args:
            return TSharkCommandOutput(0, SAMPLE_TSHARK_VERSION, "")
        return TSharkCommandOutput(1, "", "tshark: Npcap is not installed or no interfaces found")

    det_npcap = TSharkDetector(
        configured_path=r"C:\Program Files\Wireshark\tshark.exe",
        path_exists=lambda _p: True,
        runner=missing_npcap_runner,
        telemetry_collector=_FakeCollector(),  # type: ignore[arg-type]
        platform_name="Windows",
    )
    res_npcap = det_npcap.list_interfaces()
    assert res_npcap.tshark.installed is True
    assert res_npcap.tshark.npcap_available is False

    # Permission error simulation
    def perm_runner(args: list[str], _t: float) -> TSharkCommandOutput:
        if "-v" in args:
            return TSharkCommandOutput(0, SAMPLE_TSHARK_VERSION, "")
        return TSharkCommandOutput(1, "", "Capture permission denied: Access is denied")

    det_perm = TSharkDetector(
        configured_path=r"C:\Program Files\Wireshark\tshark.exe",
        path_exists=lambda _p: True,
        runner=perm_runner,
        telemetry_collector=_FakeCollector(),  # type: ignore[arg-type]
        platform_name="Windows",
    )
    res_perm = det_perm.list_interfaces()
    assert res_perm.tshark.permission_issue is True


def test_parse_tshark_fields_ipv4_ipv6_tcp_dns_icmp_protocols():
    # 25 TCP packets (2 retransmissions, 1 fast retx, 2 dup acks, 1 ooo, 6 resets),
    # plus QUIC, TLS, HTTP, ARP, DHCP, DNS (avg 75ms + 150ms), ICMP & ICMPv6
    lines: list[str] = []
    # 20 normal TCP/TLS IPv4 packets + 2 retransmissions + 3 resets
    for idx in range(25):
        retx = "1" if idx in (2, 3) else ""
        fast = "1" if idx == 3 else ""
        dup = "1" if idx in (4, 5) else ""
        ooo = "1" if idx == 6 else ""
        rst = "1" if idx >= 19 else ""  # 6 resets (24%)
        syn = "1" if idx == 0 else "0"
        ack = "1" if idx != 0 else "0"
        fin = "1" if idx == 18 else "0"
        stack = "eth:ethertype:ip:tcp:tls" if idx % 2 == 0 else "eth:ethertype:ip:tcp:http"
        lines.append(
            "\t".join(
                [
                    f"{1700000000.0 + idx * 0.1:.3f}",
                    "512",
                    stack,
                    "192.168.1.10",
                    "93.184.216.34",
                    "",
                    "",
                    retx,
                    fast,
                    dup,
                    ooo,
                    rst,
                    syn,
                    ack,
                    fin,
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                ]
            )
        )

    # QUIC IPv6, ARP, DHCP
    lines.append(
        _tsv(
            "1700000003.0", "1200", "eth:ethertype:ipv6:udp:quic",
            "", "", "2001:db8::1", "2606:4700::1111",
            "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "",
        )
    )
    lines.append(
        _tsv(
            "1700000003.2", "42", "eth:ethertype:arp",
            "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "",
        )
    )
    lines.append(
        _tsv(
            "1700000003.4", "342", "eth:ethertype:ip:udp:bootp:dhcp",
            "0.0.0.0", "255.255.255.255", "", "",
            "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "",
        )
    )

    # DNS: 3 queries (0x1001, 0x1002, 0x1003), 2 responses (0x1001=0.080s NOERROR, 0x1002=0.220s SERVFAIL) -> 1 unanswered
    lines.append(
        _tsv(
            "1700000004.0", "72", "eth:ethertype:ip:udp:dns",
            "192.168.1.10", "1.1.1.1", "", "",
            "", "", "", "", "", "", "", "",
            "0", "", "1", "", "0x1001", "", "", "",
        )
    )
    lines.append(
        _tsv(
            "1700000004.08", "96", "eth:ethertype:ip:udp:dns",
            "1.1.1.1", "192.168.1.10", "", "",
            "", "", "", "", "", "", "", "",
            "1", "0.080", "1", "0", "0x1001", "", "", "",
        )
    )
    lines.append(
        _tsv(
            "1700000004.2", "72", "eth:ethertype:ip:udp:dns",
            "192.168.1.10", "1.1.1.1", "", "",
            "", "", "", "", "", "", "", "",
            "0", "", "28", "", "0x1002", "", "", "",
        )
    )
    lines.append(
        _tsv(
            "1700000004.42", "96", "eth:ethertype:ip:udp:dns",
            "1.1.1.1", "192.168.1.10", "", "",
            "", "", "", "", "", "", "", "",
            "1", "0.220", "28", "2", "0x1002", "", "", "",
        )
    )
    lines.append(
        _tsv(
            "1700000004.5", "72", "eth:ethertype:ip:udp:dns",
            "192.168.1.10", "1.1.1.1", "", "",
            "", "", "", "", "", "", "", "",
            "0", "", "1", "", "0x1003", "", "", "",
        )
    )

    # ICMPv4 (3 req, 2 rep with 24.5ms & 35.5ms) + ICMPv6 (1 req, 1 rep)
    for req_t in ("1700000005.0", "1700000005.1", "1700000005.2"):
        lines.append(
            _tsv(
                req_t, "74", "eth:ethertype:ip:icmp",
                "192.168.1.10", "1.1.1.1", "", "",
                "", "", "", "", "", "", "", "", "", "", "", "", "", "8", "", "",
            )
        )
    for rep_t, rtt in (("1700000005.025", "24.5"), ("1700000005.136", "35.5")):
        lines.append(
            _tsv(
                rep_t, "74", "eth:ethertype:ip:icmp",
                "1.1.1.1", "192.168.1.10", "", "",
                "", "", "", "", "", "", "", "", "", "", "", "", "", "0", rtt, "",
            )
        )
    lines.append(
        _tsv(
            "1700000006.0", "86", "eth:ethertype:ipv6:icmpv6",
            "", "", "2001:db8::1", "2606:4700::1111",
            "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "128",
        )
    )
    lines.append(
        _tsv(
            "1700000006.02", "86", "eth:ethertype:ipv6:icmpv6",
            "", "", "2606:4700::1111", "2001:db8::1",
            "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "129",
        )
    )

    proto, tcp, dns, traffic, icmp = parse_tshark_fields_output("\n".join(lines))
    assert proto.tcp_packets == 25
    assert proto.quic_packets == 1
    assert proto.arp_packets == 1
    assert proto.dhcp_packets == 1
    assert proto.tls_packets == 13
    assert proto.http_packets == 12
    assert proto.dns_packets == 5
    assert proto.icmp_packets == 5
    assert proto.icmpv6_packets == 2

    assert tcp.retransmissions == 2
    assert tcp.fast_retransmissions == 1
    assert tcp.duplicate_acks == 2
    assert tcp.out_of_order == 1
    assert tcp.resets == 6
    assert tcp.retransmission_ratio_percent == 8.0

    assert dns.queries == 3
    assert dns.responses == 2
    assert dns.unanswered_queries == 1
    assert dns.avg_response_time_ms == 150.0
    assert dns.query_types == {"A": 3, "AAAA": 2}
    assert dns.response_codes == {"NOERROR": 1, "SERVFAIL": 1}

    assert traffic.ipv4_packets > 0
    assert traffic.ipv6_packets == 3
    assert icmp.echo_requests == 3
    assert icmp.echo_replies == 2
    assert icmp.icmpv6_echo_requests == 1
    assert icmp.icmpv6_echo_replies == 1
    assert icmp.avg_rtt_ms == 30.0

    # Evaluate rule engine
    findings = evaluate_packet_findings(
        protocols=proto,
        tcp=tcp,
        dns=dns,
        traffic=traffic,
        icmp=icmp,
        correlation=PacketCorrelationContext(
            wifi_connected=True, ssid="Lab-5G", frequency_band="5 GHz", signal_percent=81
        ),
    )
    ids = {f.id for f in findings}
    assert "high_tcp_retransmissions" in ids
    assert "dns_performance_issue" in ids
    assert "repeated_tcp_resets" in ids
    assert "icmp_connectivity_degradation" in ids
    retx_f = next(f for f in findings if f.id == "high_tcp_retransmissions")
    assert "do not prove wi-fi rf interference" in retx_f.limitations.lower()
    rst_f = next(f for f in findings if f.id == "repeated_tcp_resets")
    assert "normal application or server closure" in rst_f.limitations.lower()


def test_validate_pcap_magic_headers_and_rejects_invalid(tmp_path: Path):
    bad_file = tmp_path / "not_a_pcap.pcapng"
    bad_file.write_bytes(b"HELLO_WORLD_TEXT")
    with pytest.raises(InvalidCaptureFileError, match="magic header"):
        validate_pcap_file(bad_file, max_bytes=1024 * 1024)

    empty_file = tmp_path / "empty.pcapng"
    empty_file.write_bytes(b"")
    with pytest.raises(InvalidCaptureFileError, match="empty"):
        validate_pcap_file(empty_file, max_bytes=1024 * 1024)

    pcapng = tmp_path / "valid.pcapng"
    pcapng.write_bytes(b"\x0a\x0d\x0d\x0a" + b"\x00" * 64)
    assert validate_pcap_file(pcapng, max_bytes=1024 * 1024) == 68


def test_capture_manager_consent_and_start_stop_and_busy_guard(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("app.packet.capture_service.resolve_tshark_executable", lambda _p: "tshark.exe")
    monkeypatch.setattr("app.packet.capture_service._count_packets_fast", lambda _exe, _p: 42)
    monkeypatch.setattr("app.packet.capture_service._terminate_capture_tree", lambda proc: proc.terminate())

    fake_detector = MagicMock()
    fake_detector.list_interfaces.return_value = PacketInterfacesResponse(
        tshark=TSharkStatusInfo(installed=True, npcap_available=True, status_message="OK"),
        interfaces=parse_tshark_interfaces(SAMPLE_TSHARK_INTERFACES),
        recommended_interface=r"\Device\NPF_{56AB0037-0AD8-4E40-A014-CC41D9CDE594}",
    )

    cfg = LocalAgentSettings(packet_capture_dir=str(tmp_path))
    mgr = PacketCaptureManager(cfg, detector=fake_detector)

    # Consent required
    with pytest.raises(CaptureValidationError, match="consent"):
        mgr.start_capture(PacketCaptureStartRequest(interface_id="Wi-Fi", user_consent=False))

    # Invalid interface rejected
    with pytest.raises(CaptureValidationError, match="not a valid capturable interface"):
        mgr.start_capture(PacketCaptureStartRequest(interface_id="etwdump", user_consent=True))

    # Mock Popen process that stays alive until terminated
    class _FakeProc:
        def __init__(self, file_path: Path) -> None:
            self.pid = 99999
            self.returncode: int | None = None
            self.stderr = io.BytesIO(b"Capturing on 'Wi-Fi'\n12\r")
            self._file_path = file_path
            self._file_path.write_bytes(_build_minimal_valid_pcap_bytes())

        def poll(self):
            return self.returncode

        def terminate(self):
            self.returncode = 0

        def wait(self, timeout=None):
            self.returncode = 0
            return 0

    def _fake_popen(cmd, **_kwargs):
        out_idx = cmd.index("-w") + 1
        return _FakeProc(Path(cmd[out_idx]))

    monkeypatch.setattr("app.packet.capture_service.subprocess.Popen", _fake_popen)

    started = mgr.start_capture(
        PacketCaptureStartRequest(
            interface_id="Wi-Fi", duration_seconds=15, max_packets=500, user_consent=True
        )
    )
    assert started.state == "CAPTURING"
    assert started.capture_id is not None

    # Busy guard rejects second simultaneous capture
    with pytest.raises(CaptureBusyError):
        mgr.start_capture(PacketCaptureStartRequest(interface_id="Wi-Fi", user_consent=True))

    stopped = mgr.stop_capture()
    for _ in range(10):
        if stopped.state == "COMPLETED":
            break
        time.sleep(0.05)
        stopped = mgr.get_status()
    assert stopped.state == "COMPLETED"
    assert stopped.file_ready is True
    assert stopped.packet_count == 42
    mgr.cleanup_all()


def test_packet_api_endpoints_and_upload_validation(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("app.packet.pcap_analyzer.resolve_tshark_executable", lambda _p: "tshark.exe")
    settings = LocalAgentSettings(
        allowed_origins="http://localhost:5173",
        packet_capture_dir=str(tmp_path),
        packet_max_upload_mb=1,
    )
    app = create_app(settings)

    stub_detector = MagicMock()
    stub_detector.get_tshark_status.return_value = TSharkStatusInfo(
        installed=True, executable_path="tshark.exe", version="4.6.10", npcap_available=True, status_message="Ready"
    )
    stub_detector.list_interfaces.return_value = PacketInterfacesResponse(
        tshark=stub_detector.get_tshark_status.return_value,
        interfaces=parse_tshark_interfaces(SAMPLE_TSHARK_INTERFACES),
        recommended_interface=r"\Device\NPF_{56AB0037-0AD8-4E40-A014-CC41D9CDE594}",
    )

    from app.packet.pcap_analyzer import FieldRunOutput

    analyzer = PcapAnalyzer(
        field_runner=lambda _args, _t: FieldRunOutput(
            returncode=0,
            stdout="1700000000.0\t60\teth:ethertype:ip:udp:dns\t192.168.1.5\t1.1.1.1\t\t\t\t\t\t\t\t\t\t\t0\t\t1\t\t0x1\t\t\t\n",
            stderr="",
        ),
        telemetry_collector=_FakeCollector(),  # type: ignore[arg-type]
    )

    app.dependency_overrides[get_tshark_detector] = lambda: stub_detector
    app.dependency_overrides[get_capture_manager] = lambda: PacketCaptureManager(
        settings, detector=stub_detector
    )
    app.dependency_overrides[get_pcap_analyzer] = lambda: analyzer
    client = TestClient(app)

    assert client.get("/api/v1/packet/tshark/version").json()["version"] == "4.6.10"
    assert len(client.get("/api/v1/packet/interfaces").json()["interfaces"]) == 6
    assert client.get("/api/v1/packet/status").json()["state"] == "IDLE"

    # Reject capture without consent
    no_consent = client.post(
        "/api/v1/packet/capture/start",
        json={"interface_id": "Wi-Fi", "duration_seconds": 10, "max_packets": 500, "user_consent": False},
    )
    assert no_consent.status_code == 400

    # Reject bad capture_id path traversal attempt
    bad_res = client.get("/api/v1/packet/capture/result/../../etc/passwd")
    assert bad_res.status_code in (400, 404)
    missing_res = client.get("/api/v1/packet/capture/result/cap-nonexistent")
    assert missing_res.status_code == 404

    # Upload invalid extension -> 400
    bad_ext = client.post(
        "/api/v1/packet/analyze/upload",
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    # Upload invalid magic bytes -> 400
    bad_magic = client.post(
        "/api/v1/packet/analyze/upload",
        files={"file": ("fake.pcapng", b"NOT_PCAP", "application/octet-stream")},
    )
    assert bad_magic.status_code == 400

    # Upload valid PCAP -> 200
    ok_upload = client.post(
        "/api/v1/packet/analyze/upload",
        files={"file": ("sample.pcap", _build_minimal_valid_pcap_bytes(), "application/octet-stream")},
    )
    assert ok_upload.status_code == 200
    body = ok_upload.json()
    assert body["source_type"] == "uploaded_file"
    assert body["traffic"]["total_packets"] == 1
    assert body["correlation"]["ssid"] == "Lab-5G"
