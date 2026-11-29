from __future__ import annotations

from app.models.diagnostics import DiagnosticFinding, DiagnosticTestResult, SeverityLevel
from app.models.telemetry import NetworkTelemetry

_SEVERITY_RANK: dict[SeverityLevel, int] = {
    "critical": 0,
    "high": 1,
    "medium": 2,
    "low": 3,
    "info": 4,
}


def _find_test(tests: list[DiagnosticTestResult], name: str) -> DiagnosticTestResult | None:
    return next((t for t in tests if t.test_name == name), None)


def _as_float(value: object) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def evaluate_diagnostics(
    telemetry: NetworkTelemetry,
    tests: list[DiagnosticTestResult],
) -> list[DiagnosticFinding]:
    """Evaluate normalized telemetry + probes with deterministic, evidence-based rules."""
    findings: list[DiagnosticFinding] = []

    # 1. Platform / adapter / disconnected states
    if telemetry.collection_status == "unsupported_platform":
        findings.append(
            DiagnosticFinding(
                id="unsupported_platform",
                title="Local Telemetry Requires Windows Host",
                severity="info",
                category="environment",
                confirmed_observations=[
                    f"Detected host OS platform '{telemetry.platform}', which does not support netsh/ipconfig.",
                ],
                supporting_measurements={"platform": telemetry.platform},
                probable_root_cause=(
                    "The local agent is running on a non-Windows environment where Windows WLAN commands do not exist."
                ),
                possible_explanations=[
                    "Run the local diagnostic agent on a Windows 10/11 laptop for live Wi-Fi adapter inspection.",
                    "Use Simulation Mode in the dashboard to test diagnostic workflows on this host.",
                ],
                confidence="high",
                recommended_actions=[
                    "Start the local agent on a Windows laptop to collect real Wi-Fi telemetry.",
                    "Alternatively, run one of the labelled deterministic simulation scenarios.",
                ],
                verification_procedure="Confirm GET /api/v1/network/current reports platform='Windows' and collection_status='connected'.",
            )
        )
        return findings

    if telemetry.collection_status == "no_adapter":
        findings.append(
            DiagnosticFinding(
                id="no_wifi_adapter",
                title="No Wireless Adapter Detected",
                severity="critical",
                category="hardware",
                confirmed_observations=[
                    "Windows reported no wireless interfaces via `netsh wlan show interfaces`.",
                ],
                supporting_measurements={"collection_status": telemetry.collection_status},
                probable_root_cause=(
                    "Hypothesis: The Wi-Fi adapter is disabled in BIOS/Device Manager, missing drivers, or absent on this machine."
                ),
                possible_explanations=[
                    "Wireless network adapter disabled in Windows Device Manager or physical hardware switch.",
                    "Corrupted or uninstalled WLAN adapter driver.",
                    "Host is a desktop/VM connected only via Ethernet without a WLAN NIC.",
                ],
                confidence="high",
                recommended_actions=[
                    "Open Windows Device Manager -> Network adapters and verify a Wi-Fi device is present and enabled.",
                    "Ensure Airplane mode and any physical Wi-Fi toggle key are off.",
                    "Reinstall or update the wireless adapter driver from the laptop vendor if missing.",
                ],
                verification_procedure="Re-run diagnostics and confirm the wireless adapter appears under Interfaces.",
            )
        )
        return findings

    if telemetry.collection_status == "service_unavailable":
        findings.append(
            DiagnosticFinding(
                id="wlansvc_stopped",
                title="Windows WLAN AutoConfig Service Unavailable",
                severity="critical",
                category="system_service",
                confirmed_observations=[
                    "Windows reported that the Wireless AutoConfig Service (wlansvc) is not running.",
                ],
                supporting_measurements={"collection_status": telemetry.collection_status},
                probable_root_cause=(
                    "Hypothesis: The Windows WLAN AutoConfig service (`wlansvc`) is stopped or disabled."
                ),
                possible_explanations=[
                    "The `wlansvc` Windows service stopped unexpectedly or was disabled manually.",
                    "Group Policy or endpoint security software restricted wireless management.",
                ],
                confidence="high",
                recommended_actions=[
                    "Open Windows Services (`services.msc`), locate 'WLAN AutoConfig', and set Startup type to Automatic.",
                    "Start the service and wait a few seconds for Wi-Fi adapters to initialize.",
                ],
                verification_procedure="Run diagnostics again and verify collection_status changes from service_unavailable to connected.",
            )
        )
        return findings

    if telemetry.collection_status == "error":
        findings.append(
            DiagnosticFinding(
                id="telemetry_collection_error",
                title="Wireless Telemetry Collection Failed",
                severity="high",
                category="collector",
                confirmed_observations=[telemetry.status_message],
                supporting_measurements={"warnings": telemetry.warnings},
                probable_root_cause=(
                    "Hypothesis: A Windows networking command failed or timed out while querying adapter state."
                ),
                possible_explanations=[
                    "Temporary Windows networking subsystem stall or command timeout.",
                    "Restricted environment permissions blocking netsh execution.",
                ],
                confidence="medium",
                recommended_actions=[
                    "Check Windows Wi-Fi status in System Settings and retry the diagnostic run.",
                    "Run `netsh wlan show interfaces` manually in PowerShell to inspect OS errors.",
                ],
                verification_procedure="Confirm subsequent diagnostic runs return valid telemetry without warnings.",
            )
        )
        return findings

    if telemetry.collection_status == "disconnected":
        findings.append(
            DiagnosticFinding(
                id="wifi_disconnected",
                title="Wi-Fi Adapter Disconnected",
                severity="high",
                category="link",
                confirmed_observations=[
                    f"Wireless adapter '{telemetry.adapter_name or 'Wi-Fi'}' reported state '{telemetry.adapter_status or 'disconnected'}'.",
                    "Active connectivity, DNS, latency, and packet loss probes could not run over Wi-Fi.",
                ],
                supporting_measurements={
                    "adapter_name": telemetry.adapter_name,
                    "adapter_status": telemetry.adapter_status,
                    "interface_status": telemetry.interface_status,
                },
                probable_root_cause=(
                    "Hypothesis: The laptop is not associated with any Wi-Fi access point (AP)."
                ),
                possible_explanations=[
                    "Wi-Fi was toggled off or disconnected manually.",
                    "Target SSID is out of range, powered off, or credentials/authentication failed.",
                    "Roamed out of coverage or adapter failed DHCP/association.",
                ],
                confidence="high",
                recommended_actions=[
                    "Connect to a known Wi-Fi SSID from the Windows Quick Settings network menu.",
                    "Verify the router/access point is powered on and broadcasting.",
                    "If association fails repeatedly, forget and re-join the Wi-Fi profile.",
                ],
                verification_procedure="Verify the Wi-Fi indicator shows Connected with an assigned IPv4 address, then re-run diagnostics.",
            )
        )
        return findings

    # Connected state: inspect all probe results and RF telemetry
    gw_test = _find_test(tests, "gateway_reachability")
    inet_test = _find_test(tests, "internet_connectivity")
    dns_test = _find_test(tests, "dns_resolution")
    lat_test = _find_test(tests, "ping_latency")
    loss_test = _find_test(tests, "packet_loss")
    jitter_test = _find_test(tests, "jitter_estimation")

    # 2. Gateway reachability failure
    if gw_test is not None and gw_test.status == "fail":
        findings.append(
            DiagnosticFinding(
                id="gateway_unreachable",
                title="Default Gateway Unreachable",
                severity="critical",
                category="local_network",
                confirmed_observations=[
                    f"Default gateway '{telemetry.default_gateway or 'none'}' failed reachability probes.",
                    *( [gw_test.error] if gw_test.error else [] ),
                ],
                supporting_measurements={
                    "default_gateway": telemetry.default_gateway,
                    "local_ip_address": telemetry.local_ip_address,
                    "gateway_details": gw_test.details,
                },
                probable_root_cause=(
                    "Hypothesis: Local LAN communication between the laptop and the router/AP is failing "
                    "at L2/L3 (prior to reaching the wider internet)."
                ),
                possible_explanations=[
                    "Missing or invalid DHCP IP/gateway lease (e.g., APIPA 169.254.x.x or stale lease).",
                    "Router/AP is overloaded, frozen, or enforcing client isolation/ICMP drop on LAN gateway.",
                    "Severe wireless link degradation causing frames to fail before reaching the gateway.",
                ],
                confidence="high",
                recommended_actions=[
                    "Verify local IP and gateway addresses are valid private subnet addresses (not 169.254.x.x).",
                    "Disconnect and reconnect Wi-Fi or renew DHCP lease (`ipconfig /release` then `ipconfig /renew`).",
                    "Reboot the wireless router/access point if other devices also cannot reach the gateway.",
                ],
                verification_procedure="Confirm gateway_reachability passes with 0% packet loss.",
            )
        )

    # 3. Internet connectivity failure (with gateway reachable)
    if inet_test is not None and inet_test.status == "fail":
        gw_ok = gw_test is not None and gw_test.status in {"pass", "warn"}
        obs = [
            "External internet reachability probes (ICMP and TCP/443 fallback) failed.",
        ]
        if gw_ok:
            obs.append(
                f"Local default gateway ({telemetry.default_gateway}) remained reachable, isolating the failure upstream of the local Wi-Fi hop."
            )
        findings.append(
            DiagnosticFinding(
                id="internet_unreachable",
                title="Internet Connectivity Unavailable",
                severity="critical",
                category="wan_connectivity",
                confirmed_observations=obs,
                supporting_measurements={
                    "gateway_status": gw_test.status if gw_test else "unavailable",
                    "internet_details": inet_test.details,
                    "error": inet_test.error,
                },
                probable_root_cause=(
                    "Hypothesis: Upstream WAN/ISP transit or router uplink is down even though local Wi-Fi association exists."
                    if gw_ok
                    else "Hypothesis: Neither the local gateway nor external internet endpoints could be reached."
                ),
                possible_explanations=[
                    "ISP service outage, disconnected modem/ONT fiber/coax link, or router WAN failure.",
                    "Captive portal login required (common on hotel, campus, or airport Wi-Fi).",
                    "Strict firewall or VPN kill-switch blocking outbound traffic.",
                ],
                confidence="high",
                recommended_actions=[
                    "Check router/modem WAN status lights and test whether other devices on the same SSID have internet access.",
                    "Open a standard HTTP page if on a public hotspot to check for a captive portal sign-in page.",
                    "Temporarily disconnect any VPN client to verify whether a VPN tunnel or kill-switch is blocking traffic.",
                ],
                verification_procedure="Verify internet_connectivity status changes to 'pass' and external RTT is measurable.",
            )
        )
    elif (
        inet_test is not None
        and inet_test.status == "warn"
        and inet_test.measurement_source == "tcp_socket_probe"
    ):
        findings.append(
            DiagnosticFinding(
                id="icmp_filtered",
                title="ICMP Ping Blocked While TCP/443 Internet Works",
                severity="info",
                category="wan_connectivity",
                confirmed_observations=[
                    "ICMP echo requests timed out, while TCP port 443 socket connection succeeded.",
                ],
                supporting_measurements=inet_test.details,
                probable_root_cause=(
                    "Hypothesis: The network firewall, hotspot, or ISP filters outbound ICMP echo traffic."
                ),
                possible_explanations=[
                    "Corporate, campus, or mobile hotspot firewall dropping ICMP echo packets.",
                ],
                confidence="high",
                recommended_actions=[
                    "No urgent action required for normal HTTPS browsing; note that ICMP-based latency/loss probes cannot measure this path.",
                ],
                verification_procedure="Re-test on a non-ICMP-filtered network if full latency/jitter telemetry is required.",
            )
        )

    # 4. DNS resolution failure or high DNS latency
    if dns_test is not None and dns_test.status == "fail":
        ip_works = inet_test is not None and inet_test.measured_value is True
        obs = [f"DNS resolution failed: {dns_test.error or 'query returned no result'}."]
        if ip_works:
            obs.append(
                "Direct IP connectivity succeeded while DNS resolution failed, isolating the issue to name resolution."
            )
        findings.append(
            DiagnosticFinding(
                id="dns_resolution_failure",
                title="DNS Resolution Failure",
                severity="high",
                category="dns",
                confirmed_observations=obs,
                supporting_measurements={
                    "dns_servers": telemetry.dns_servers,
                    "dns_details": dns_test.details,
                    "internet_reachable": ip_works,
                },
                probable_root_cause=(
                    "Hypothesis: Configured DNS server(s) are unreachable, timing out, or failing upstream recursive lookups."
                ),
                possible_explanations=[
                    "Router DNS forwarder is unresponsive or overloaded.",
                    "ISP DNS server outage or misconfigured static DNS entry on the Windows adapter.",
                    "VPN or local security software intercepting UDP/TCP port 53.",
                ],
                confidence="high" if ip_works else "medium",
                recommended_actions=[
                    "Flush the local DNS cache (`ipconfig /flushdns`).",
                    "Test switching the Wi-Fi adapter IPv4 DNS temporarily to a reliable resolver (e.g., 1.1.1.1 or 8.8.8.8).",
                    "If using a router as DNS relay, reboot the router or inspect its WAN DNS settings.",
                ],
                verification_procedure="Confirm dns_resolution succeeds with status 'pass' under 120 ms.",
            )
        )
    elif dns_test is not None and dns_test.status == "warn":
        dns_ms = _as_float(dns_test.measured_value)
        findings.append(
            DiagnosticFinding(
                id="slow_dns_resolution",
                title="Slow DNS Resolution",
                severity="medium",
                category="dns",
                confirmed_observations=[
                    f"DNS lookup completed in {dns_ms} ms (exceeds 120 ms threshold).",
                ],
                supporting_measurements={
                    "dns_latency_ms": dns_ms,
                    "dns_servers": telemetry.dns_servers,
                    "dns_details": dns_test.details,
                },
                probable_root_cause=(
                    "Hypothesis: The configured DNS resolver is responding slowly due to upstream latency, cache misses, or local router forwarder delay."
                ),
                possible_explanations=[
                    "ISP/router DNS forwarder experiencing high latency or packet drops.",
                    "General WAN latency affecting UDP port 53 queries.",
                ],
                confidence="medium",
                recommended_actions=[
                    "Compare lookup speed against a public DNS resolver such as 1.1.1.1 or 8.8.8.8.",
                    "Clear stale resolver state with `ipconfig /flushdns`.",
                ],
                verification_procedure="Re-run diagnostics and confirm DNS resolution drops below 120 ms.",
            )
        )

    # 5. Weak wireless signal (explicitly avoids asserting interference as confirmed!)
    if telemetry.signal_percent is not None and telemetry.signal_percent < 50:
        sig = telemetry.signal_percent
        is_critical_weak = sig < 30
        obs = [f"Reported Windows Wi-Fi signal quality is {sig}% ({telemetry.frequency_band or 'band unspecified'})."]
        if telemetry.rssi_dbm is not None:
            obs.append(f"Reported RSSI is {telemetry.rssi_dbm} dBm.")
        findings.append(
            DiagnosticFinding(
                id="weak_wifi_signal",
                title="Weak Wireless Signal Strength",
                severity="high" if is_critical_weak else "medium",
                category="rf_signal",
                confirmed_observations=obs,
                supporting_measurements={
                    "signal_percent": sig,
                    "rssi_dbm": telemetry.rssi_dbm,
                    "frequency_band": telemetry.frequency_band,
                    "channel": telemetry.channel,
                    "receive_rate_mbps": telemetry.receive_rate_mbps,
                    "transmit_rate_mbps": telemetry.transmit_rate_mbps,
                },
                probable_root_cause=(
                    "Hypothesis: High path attenuation or distance between the laptop and access point is reducing received signal level."
                ),
                possible_explanations=[
                    "Physical distance or structural obstructions (concrete/brick walls, metal enclosures, closed doors).",
                    "Suboptimal AP placement (e.g., inside a cabinet or low to the floor).",
                    "5 GHz / 6 GHz band attenuation across rooms (higher frequency has shorter range than 2.4 GHz).",
                    "Low AP transmit power or laptop antenna orientation (Note: RF interference cannot be confirmed from signal percentage alone without spectrum/channel utilization data).",
                ],
                confidence="high" if is_critical_weak else "medium",
                recommended_actions=[
                    "Move closer to the access point or reduce physical obstructions along the line of sight.",
                    "Reposition the router to an elevated, central, open location.",
                    "Consider an Ethernet backhaul mesh node or wired connection if signal remains consistently below 45%.",
                ],
                verification_procedure="Move closer to the AP and re-run diagnostics to confirm signal_percent rises above 60%.",
            )
        )

    # 6. Packet loss
    loss_pct = _as_float(loss_test.measured_value) if loss_test else None
    if loss_test is not None and loss_test.status in {"warn", "fail"} and loss_pct is not None and loss_pct < 100.0:
        sample_sent = loss_test.details.get("sent", 5)
        findings.append(
            DiagnosticFinding(
                id="packet_loss",
                title="Packet Loss Detected",
                severity="high" if loss_pct >= 5.0 else "medium",
                category="reliability",
                confirmed_observations=[
                    f"Measured {loss_pct}% packet loss across {sample_sent} ICMP probes to {loss_test.details.get('target', 'external target')}.",
                ],
                supporting_measurements={
                    "packet_loss_percent": loss_pct,
                    "sent": sample_sent,
                    "received": loss_test.details.get("received"),
                    "gateway_loss": gw_test.details.get("packet_loss_percent") if gw_test else None,
                },
                probable_root_cause=(
                    "Hypothesis: Frames or packets are being dropped either across the wireless link or due to upstream congestion."
                ),
                possible_explanations=[
                    "RF retransmissions exceeding retry limits due to weak signal or airtime contention.",
                    "Channel congestion / co-channel overlap (common on 2.4 GHz channels).",
                    "Upstream ISP congestion or transient ICMP rate limiting.",
                ],
                confidence="medium" if sample_sent <= 5 else "high",
                recommended_actions=[
                    "Inspect whether gateway ping also shows packet loss to distinguish Wi-Fi hop loss from ISP loss.",
                    "Switch from a crowded 2.4 GHz channel to 5 GHz (when in range) or choose a non-overlapping channel (1, 6, or 11 on 2.4 GHz).",
                    "Pause heavy background uploads/downloads and re-test.",
                ],
                verification_procedure="Re-run diagnostics with 5–10 probes and confirm packet_loss returns to 0%.",
            )
        )

    # 7. High latency
    avg_rtt = _as_float(lat_test.measured_value) if lat_test else None
    if lat_test is not None and lat_test.status in {"warn", "fail"} and avg_rtt is not None:
        gw_rtt = _as_float(gw_test.details.get("avg_rtt_ms")) if gw_test else None
        local_delay = gw_rtt is not None and gw_rtt > 25.0
        obs = [f"Average external ping latency is {avg_rtt} ms (min {lat_test.details.get('min_rtt_ms')} ms, max {lat_test.details.get('max_rtt_ms')} ms)."]
        if gw_rtt is not None:
            obs.append(f"Average local gateway latency is {gw_rtt} ms.")
        findings.append(
            DiagnosticFinding(
                id="high_latency",
                title="Elevated Network Latency",
                severity="high" if avg_rtt > 180.0 else "medium",
                category="latency",
                confirmed_observations=obs,
                supporting_measurements={
                    "avg_rtt_ms": avg_rtt,
                    "min_rtt_ms": lat_test.details.get("min_rtt_ms"),
                    "max_rtt_ms": lat_test.details.get("max_rtt_ms"),
                    "gateway_avg_rtt_ms": gw_rtt,
                },
                probable_root_cause=(
                    "Hypothesis: Queuing delay or wireless contention on the local Wi-Fi hop is inflating RTT."
                    if local_delay
                    else "Hypothesis: Latency originates mainly beyond the local router (WAN congestion, routing distance, or bufferbloat)."
                ),
                possible_explanations=[
                    "Bufferbloat or link saturation from active uploads, cloud backups, or streaming.",
                    "High Wi-Fi MAC layer contention/retransmissions on congested channels.",
                    "Mobile/cellular hotspot or distant ISP routing path.",
                ],
                confidence="medium",
                recommended_actions=[
                    "Pause large uploads/downloads or cloud sync jobs and re-test latency.",
                    "Compare gateway RTT vs external RTT to verify whether delay occurs before or after your router.",
                    "Enable SQM/QoS on the router if bufferbloat occurs under load.",
                ],
                verification_procedure="Re-run diagnostics under idle traffic and confirm average latency drops below 80 ms.",
            )
        )

    # 8. High jitter
    jitter_ms = _as_float(jitter_test.measured_value) if jitter_test else None
    if jitter_test is not None and jitter_test.status in {"warn", "fail"} and jitter_ms is not None:
        findings.append(
            DiagnosticFinding(
                id="high_jitter",
                title="High Latency Variation (Jitter)",
                severity="high" if jitter_ms > 50.0 else "medium",
                category="stability",
                confirmed_observations=[
                    f"Measured mean inter-packet RTT variation (jitter) of {jitter_ms} ms across {jitter_test.details.get('sample_count')} samples.",
                ],
                supporting_measurements={
                    "jitter_ms": jitter_ms,
                    "rtts_ms": lat_test.details.get("rtts_ms") if lat_test else [],
                    "frequency_band": telemetry.frequency_band,
                },
                probable_root_cause=(
                    "Hypothesis: Variable queuing delay or intermittent wireless airtime contention is causing inconsistent packet delivery times."
                ),
                possible_explanations=[
                    "Shared Wi-Fi airtime bursts (neighboring networks, competing clients, or background traffic spikes).",
                    "2.4 GHz interference/contention (e.g., Bluetooth, neighboring APs on overlapping channels).",
                    "Power-saving/roaming scans on the Wi-Fi adapter or cellular tethering jitter.",
                ],
                confidence="medium",
                recommended_actions=[
                    "Use the 5 GHz or 6 GHz band if supported by your router and within good coverage.",
                    "Avoid heavy concurrent uploads during video calls or real-time gaming.",
                    "Use wired Ethernet for latency-sensitive calls if high wireless jitter persists.",
                ],
                verification_procedure="Re-run diagnostics and confirm jitter drops below 20 ms.",
            )
        )

    # 9. Composite potential network instability
    instability_triggers = [
        name
        for name, cond in (
            ("elevated jitter", jitter_test is not None and jitter_test.status in {"warn", "fail"}),
            ("packet loss", loss_test is not None and loss_test.status in {"warn", "fail"} and (loss_pct or 0.0) < 100.0),
            ("elevated latency", lat_test is not None and lat_test.status in {"warn", "fail"}),
            ("gateway instability", gw_test is not None and gw_test.status == "warn"),
        )
        if cond
    ]
    if len(instability_triggers) >= 2:
        findings.append(
            DiagnosticFinding(
                id="network_instability",
                title="Potential Network Instability Pattern",
                severity="high" if len(instability_triggers) >= 3 else "medium",
                category="stability",
                confirmed_observations=[
                    f"Multiple dynamic stability metrics degraded concurrently: {', '.join(instability_triggers)}.",
                ],
                supporting_measurements={
                    "triggers": instability_triggers,
                    "frequency_band": telemetry.frequency_band,
                    "channel": telemetry.channel,
                    "signal_percent": telemetry.signal_percent,
                },
                probable_root_cause=(
                    "Hypothesis: Combined jitter, latency, or loss points to transient link/airtime instability or upstream congestion rather than an isolated single-metric glitch."
                ),
                possible_explanations=[
                    "Wireless channel contention or bursty traffic causing simultaneous queuing spikes and frame drops.",
                    "Unstable hotspot/ISP backhaul or router buffer saturation.",
                ],
                confidence="medium",
                recommended_actions=[
                    "Run 2–3 diagnostic snapshots 30 seconds apart and inspect the Performance History trend chart.",
                    "Test closer to the router on 5 GHz (or temporarily via Ethernet) to isolate Wi-Fi vs WAN instability.",
                ],
                verification_procedure="Observe 3 consecutive runs in Performance History with <20 ms jitter and 0% packet loss.",
            )
        )

    # 10. Healthy baseline info finding when no issues triggered
    if not findings:
        findings.append(
            DiagnosticFinding(
                id="healthy_connection",
                title="Wireless Link and Connectivity Healthy",
                severity="info",
                category="summary",
                confirmed_observations=[
                    f"Connected to '{telemetry.ssid or 'active network'}' with all evaluated reachability, DNS, latency, loss, and jitter checks passing.",
                ],
                supporting_measurements={
                    "signal_percent": telemetry.signal_percent,
                    "avg_rtt_ms": avg_rtt,
                    "packet_loss_percent": loss_pct,
                    "jitter_ms": jitter_ms,
                    "dns_latency_ms": _as_float(dns_test.measured_value) if dns_test else None,
                },
                probable_root_cause="All evaluated local wireless and internet reachability checks met healthy thresholds at the time of measurement.",
                possible_explanations=[],
                confidence="high",
                recommended_actions=[
                    "Save this snapshot in local browser history as a baseline for future anomaly comparisons.",
                ],
                verification_procedure="No remediation needed; re-run anytime symptoms appear.",
            )
        )

    findings.sort(key=lambda f: _SEVERITY_RANK[f.severity])
    return findings
