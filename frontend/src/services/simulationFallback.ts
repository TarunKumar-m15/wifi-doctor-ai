import type {
  DiagnosticFinding,
  DiagnosticSession,
  DiagnosticTestResult,
  HealthScoreResult,
  NetworkTelemetry,
  SimulationScenario,
} from "../types/diagnostics";

/**
 * Browser-side deterministic simulation fixtures used ONLY when the Windows local
 * diagnostic agent is offline (e.g., public Vercel visitors without local agent running).
 * Real laptop diagnostics always execute via the Python local agent.
 */
export function runBrowserSimulationFixture(scenario: SimulationScenario): DiagnosticSession {
  const now = new Date().toISOString();
  const sessionId = `sim-browser-${scenario}-${Math.random().toString(16).slice(2, 8)}`;

  const configs: Record<
    SimulationScenario,
    {
      ssid: string;
      signal: number;
      band: string;
      channel: number;
      radio: string;
      gwOk: boolean;
      inetOk: boolean;
      dnsOk: boolean;
      dnsMs: number | null;
      rttMs: number | null;
      lossPct: number;
      jitterMs: number | null;
      score: number;
      grade: HealthScoreResult["grade"];
      finding: DiagnosticFinding;
    }
  > = {
    healthy: {
      ssid: "Lab-WiFi6-5G (Simulated Demo)",
      signal: 88,
      band: "5 GHz",
      channel: 36,
      radio: "802.11ax",
      gwOk: true,
      inetOk: true,
      dnsOk: true,
      dnsMs: 19.2,
      rttMs: 24.6,
      lossPct: 0,
      jitterMs: 2.5,
      score: 100,
      grade: "Excellent",
      finding: {
        id: "healthy_connection",
        title: "Wireless Link and Connectivity Healthy",
        severity: "info",
        category: "summary",
        confirmed_observations: [
          "Simulated fixture shows 88% signal, 24.6 ms RTT, 0% packet loss, and 19.2 ms DNS resolution.",
        ],
        supporting_measurements: { signal_percent: 88, avg_rtt_ms: 24.6, packet_loss_percent: 0 },
        probable_root_cause: "All evaluated wireless and internet checks met healthy thresholds.",
        possible_explanations: [],
        confidence: "high",
        recommended_actions: ["Baseline healthy state — no action required."],
        verification_procedure: "Re-run anytime symptoms occur.",
      },
    },
    weak_signal: {
      ssid: "FarRoom-5G (Simulated Demo)",
      signal: 27,
      band: "5 GHz",
      channel: 149,
      radio: "802.11ac",
      gwOk: true,
      inetOk: true,
      dnsOk: true,
      dnsMs: 42.0,
      rttMs: 48.5,
      lossPct: 0,
      jitterMs: 11.0,
      score: 85,
      grade: "Excellent",
      finding: {
        id: "weak_wifi_signal",
        title: "Weak Wireless Signal Strength",
        severity: "high",
        category: "rf_signal",
        confirmed_observations: ["Simulated Wi-Fi signal quality is 27% on 5 GHz Channel 149."],
        supporting_measurements: { signal_percent: 27, frequency_band: "5 GHz", channel: 149 },
        probable_root_cause:
          "Hypothesis: Distance or physical attenuation between client and AP is lowering received signal.",
        possible_explanations: [
          "Structural walls or distance from AP attenuating 5 GHz signal.",
          "RF interference cannot be confirmed from signal percentage alone without spectrum data.",
        ],
        confidence: "high",
        recommended_actions: [
          "Move closer to the access point or reduce wall/furniture obstructions.",
          "Consider 2.4 GHz or a wired-backhaul mesh node in distant rooms.",
        ],
        verification_procedure: "Confirm signal rises above 60% after repositioning.",
      },
    },
    high_latency: {
      ssid: "CongestedWAN-WiFi (Simulated Demo)",
      signal: 76,
      band: "5 GHz",
      channel: 44,
      radio: "802.11ax",
      gwOk: true,
      inetOk: true,
      dnsOk: true,
      dnsMs: 65.0,
      rttMs: 235.0,
      lossPct: 0,
      jitterMs: 16.5,
      score: 82,
      grade: "Good",
      finding: {
        id: "high_latency",
        title: "Elevated Network Latency",
        severity: "high",
        category: "latency",
        confirmed_observations: [
          "Simulated external average ping latency is 235 ms while local gateway RTT is 4.2 ms.",
        ],
        supporting_measurements: { avg_rtt_ms: 235, gateway_avg_rtt_ms: 4.2 },
        probable_root_cause:
          "Hypothesis: Latency originates beyond the local router (WAN congestion or bufferbloat).",
        possible_explanations: [
          "Active uploads/backups saturating WAN link.",
          "Upstream ISP routing delay or cellular tethering.",
        ],
        confidence: "medium",
        recommended_actions: [
          "Pause heavy background uploads and re-test latency.",
          "Enable router SQM/QoS if bufferbloat occurs under load.",
        ],
        verification_procedure: "Confirm external ping drops below 80 ms when idle.",
      },
    },
    packet_loss: {
      ssid: "Noisy24G-AP (Simulated Demo)",
      signal: 58,
      band: "2.4 GHz",
      channel: 6,
      radio: "802.11n",
      gwOk: true,
      inetOk: true,
      dnsOk: true,
      dnsMs: 54.0,
      rttMs: 68.0,
      lossPct: 20,
      jitterMs: 28.0,
      score: 60,
      grade: "Fair",
      finding: {
        id: "packet_loss",
        title: "Packet Loss Detected",
        severity: "high",
        category: "reliability",
        confirmed_observations: ["Simulated 20% packet loss across 5 ICMP probes (4/5 received)."],
        supporting_measurements: { packet_loss_percent: 20, jitter_ms: 28.0 },
        probable_root_cause:
          "Hypothesis: Wireless frame retries or upstream congestion are dropping packets.",
        possible_explanations: [
          "2.4 GHz channel contention or co-channel overlap.",
          "Upstream ISP drop or bursty link congestion.",
        ],
        confidence: "medium",
        recommended_actions: [
          "Switch to 5 GHz where available or use non-overlapping 2.4 GHz channels (1, 6, 11).",
        ],
        verification_procedure: "Verify 0% loss across 5-10 probes.",
      },
    },
    high_jitter: {
      ssid: "SharedAirtime-24G (Simulated Demo)",
      signal: 70,
      band: "2.4 GHz",
      channel: 11,
      radio: "802.11n",
      gwOk: true,
      inetOk: true,
      dnsOk: true,
      dnsMs: 48.0,
      rttMs: 94.0,
      lossPct: 0,
      jitterMs: 64.5,
      score: 79,
      grade: "Good",
      finding: {
        id: "high_jitter",
        title: "High Latency Variation (Jitter)",
        severity: "high",
        category: "stability",
        confirmed_observations: ["Simulated sequential RTT jitter is 64.5 ms."],
        supporting_measurements: { jitter_ms: 64.5, avg_rtt_ms: 94.0 },
        probable_root_cause:
          "Hypothesis: Intermittent wireless airtime contention or queuing bursts are destabilizing packet timing.",
        possible_explanations: [
          "Competing Wi-Fi traffic on shared 2.4 GHz airtime.",
          "Background roaming scans or power-saving bursts.",
        ],
        confidence: "medium",
        recommended_actions: [
          "Move real-time calls to 5 GHz or wired Ethernet.",
        ],
        verification_procedure: "Confirm jitter drops below 20 ms.",
      },
    },
    dns_failure: {
      ssid: "BrokenDNS-Corp (Simulated Demo)",
      signal: 84,
      band: "5 GHz",
      channel: 48,
      radio: "802.11ax",
      gwOk: true,
      inetOk: true,
      dnsOk: false,
      dnsMs: null,
      rttMs: 26.0,
      lossPct: 0,
      jitterMs: 2.1,
      score: 45,
      grade: "Poor",
      finding: {
        id: "dns_resolution_failure",
        title: "DNS Resolution Failure",
        severity: "high",
        category: "dns",
        confirmed_observations: [
          "Simulated DNS resolution timed out while direct IP connectivity succeeded.",
        ],
        supporting_measurements: { internet_reachable: true, dns_servers: ["192.168.50.1"] },
        probable_root_cause:
          "Hypothesis: Configured DNS server is unreachable or failing recursive lookups.",
        possible_explanations: [
          "Router DNS forwarder stall or upstream DNS outage.",
        ],
        confidence: "high",
        recommended_actions: [
          "Flush DNS (`ipconfig /flushdns`) and test switching DNS to 1.1.1.1 or 8.8.8.8.",
        ],
        verification_procedure: "Confirm DNS resolution passes below 120 ms.",
      },
    },
    gateway_failure: {
      ssid: "StaleLease-WiFi (Simulated Demo)",
      signal: 66,
      band: "5 GHz",
      channel: 36,
      radio: "802.11ac",
      gwOk: false,
      inetOk: false,
      dnsOk: false,
      dnsMs: null,
      rttMs: null,
      lossPct: 100,
      jitterMs: null,
      score: 0,
      grade: "Critical",
      finding: {
        id: "gateway_unreachable",
        title: "Default Gateway Unreachable",
        severity: "critical",
        category: "local_network",
        confirmed_observations: [
          "Simulated default gateway 192.168.50.1 timed out across 100% of probes.",
        ],
        supporting_measurements: { default_gateway: "192.168.50.1" },
        probable_root_cause:
          "Hypothesis: Local L2/L3 communication to the router/AP is failing.",
        possible_explanations: [
          "Stale DHCP lease or frozen wireless router.",
        ],
        confidence: "high",
        recommended_actions: [
          "Renew DHCP lease (`ipconfig /release` then `ipconfig /renew`) or reboot router.",
        ],
        verification_procedure: "Confirm gateway reachability returns 0% loss.",
      },
    },
  };

  const c = configs[scenario];
  const telemetry: NetworkTelemetry = {
    collected_at: now,
    platform: "Browser Simulation Demo",
    collection_status: "connected",
    status_message: `SIMULATION MODE (Browser Demo Fixture): '${scenario}' — local agent offline.`,
    is_simulated: true,
    adapter_name: "Wi-Fi (Simulated)",
    adapter_description: "Browser Deterministic Demo Fixture",
    adapter_status: "connected",
    interface_status: "up",
    mac_address: "02:00:00:00:00:01",
    ssid: c.ssid,
    bssid: "02:00:00:00:00:FF",
    signal_percent: c.signal,
    rssi_dbm: null,
    frequency_band: c.band,
    channel: c.channel,
    radio_type: c.radio,
    authentication: "WPA2-Personal",
    cipher: "CCMP",
    receive_rate_mbps: 433.3,
    transmit_rate_mbps: 433.3,
    local_ip_address: "192.168.50.101",
    subnet_mask: "255.255.255.0",
    ipv6_addresses: [],
    default_gateway: "192.168.50.1",
    default_gateways: ["192.168.50.1"],
    dns_servers: ["192.168.50.1"],
    mtu: 1500,
    field_sources: {
      ssid: "simulation_fixture",
      signal_percent: "simulation_fixture",
      frequency_band: "simulation_fixture",
      channel: "simulation_fixture",
      local_ip_address: "simulation_fixture",
      default_gateway: "simulation_fixture",
      dns_servers: "simulation_fixture",
    },
    warnings: [
      "Simulated browser fixture active because the local Windows diagnostic agent is not connected.",
    ],
    interfaces: [],
  };

  const tests: DiagnosticTestResult[] = [
    {
      test_name: "gateway_reachability",
      measured_value: c.gwOk,
      unit: "bool",
      status: c.gwOk ? "pass" : "fail",
      timestamp: now,
      measurement_source: "simulation_fixture",
      details: { gateway: "192.168.50.1", avg_rtt_ms: c.gwOk ? 4.2 : null },
      error: c.gwOk ? null : "Simulated gateway unreachable.",
    },
    {
      test_name: "internet_connectivity",
      measured_value: c.inetOk,
      unit: "bool",
      status: c.inetOk ? (c.lossPct > 0 ? "warn" : "pass") : "fail",
      timestamp: now,
      measurement_source: "simulation_fixture",
      details: { target: "1.1.1.1" },
      error: c.inetOk ? null : "Simulated internet unreachable.",
    },
    {
      test_name: "dns_resolution",
      measured_value: c.dnsMs,
      unit: "ms",
      status: c.dnsOk ? "pass" : "fail",
      timestamp: now,
      measurement_source: "simulation_fixture",
      details: { domain: "example.com" },
      error: c.dnsOk ? null : "Simulated DNS timeout.",
    },
    {
      test_name: "ping_latency",
      measured_value: c.rttMs,
      unit: "ms",
      status:
        c.rttMs === null
          ? "unavailable"
          : c.rttMs > 180
            ? "fail"
            : c.rttMs > 80
              ? "warn"
              : "pass",
      timestamp: now,
      measurement_source: "simulation_fixture",
      details: { target: "1.1.1.1", avg_rtt_ms: c.rttMs },
      error: c.rttMs === null ? "No ICMP replies in outage." : null,
    },
    {
      test_name: "packet_loss",
      measured_value: c.lossPct,
      unit: "%",
      status: c.lossPct >= 5 ? "fail" : c.lossPct > 0 ? "warn" : "pass",
      timestamp: now,
      measurement_source: "simulation_fixture",
      details: { sent: 5, received: Math.round((5 * (100 - c.lossPct)) / 100) },
      error: c.lossPct === 100 ? "Simulated 100% loss." : null,
    },
    {
      test_name: "jitter_estimation",
      measured_value: c.jitterMs,
      unit: "ms",
      status:
        c.jitterMs === null
          ? "unavailable"
          : c.jitterMs > 50
            ? "fail"
            : c.jitterMs > 20
              ? "warn"
              : "pass",
      timestamp: now,
      measurement_source: "simulation_fixture",
      details: { method: "simulation_fixture" },
      error: c.jitterMs === null ? "Insufficient replies." : null,
    },
    {
      test_name: "throughput",
      measured_value: null,
      unit: "Mbps",
      status: "unavailable",
      timestamp: now,
      measurement_source: "unavailable",
      details: { iperf3_configured: false },
      error: "Throughput unavailable in simulation fixture.",
    },
  ];

  const health_score: HealthScoreResult = {
    score: c.score,
    grade: c.grade,
    certified: false,
    certification_note:
      "Application-defined diagnostic composite score (0-100); not an IEEE-certified measurement.",
    is_partial: false,
    measured_weight_coverage_percent: 100,
    applied_cap: scenario === "gateway_failure" ? 15 : scenario === "dns_failure" ? 45 : null,
    cap_reason:
      scenario === "gateway_failure"
        ? "Score capped because default gateway is unreachable."
        : scenario === "dns_failure"
          ? "Score capped at 45 because DNS resolution failed."
          : null,
    components: [
      {
        component: "connectivity",
        label: "Gateway & Internet Connectivity",
        weight: 25,
        earned_points: c.gwOk && c.inetOk ? 25 : 0,
        max_points: 25,
        raw_value: `gw=${c.gwOk}, internet=${c.inetOk}`,
        unit: null,
        status: c.gwOk && c.inetOk ? "pass" : "fail",
        included_in_denominator: true,
        explanation: "Simulated connectivity fixture.",
      },
      {
        component: "packet_loss",
        label: "Packet Loss",
        weight: 25,
        earned_points: c.lossPct === 0 ? 25 : c.lossPct === 20 ? 0 : 0,
        max_points: 25,
        raw_value: c.lossPct,
        unit: "%",
        status: c.lossPct === 0 ? "pass" : "fail",
        included_in_denominator: true,
        explanation: `Simulated ${c.lossPct}% loss.`,
      },
      {
        component: "ping_latency",
        label: "Ping Latency (Avg RTT)",
        weight: 15,
        earned_points: c.rttMs !== null && c.rttMs <= 35 ? 15 : c.rttMs !== null && c.rttMs <= 100 ? 10 : 3,
        max_points: 15,
        raw_value: c.rttMs,
        unit: "ms",
        status: c.rttMs === null ? "fail" : c.rttMs > 180 ? "fail" : "pass",
        included_in_denominator: true,
        explanation: "Simulated latency fixture.",
      },
      {
        component: "jitter_estimation",
        label: "Jitter (RTT Variation)",
        weight: 15,
        earned_points: c.jitterMs !== null && c.jitterMs <= 5 ? 15 : c.jitterMs !== null && c.jitterMs <= 20 ? 12 : 2,
        max_points: 15,
        raw_value: c.jitterMs,
        unit: "ms",
        status: c.jitterMs === null ? "fail" : c.jitterMs > 50 ? "fail" : "pass",
        included_in_denominator: true,
        explanation: "Simulated jitter fixture.",
      },
      {
        component: "dns_resolution",
        label: "DNS Resolution",
        weight: 10,
        earned_points: c.dnsOk ? 10 : 0,
        max_points: 10,
        raw_value: c.dnsMs,
        unit: "ms",
        status: c.dnsOk ? "pass" : "fail",
        included_in_denominator: true,
        explanation: "Simulated DNS fixture.",
      },
      {
        component: "signal_quality",
        label: "Wi-Fi Signal Quality",
        weight: 10,
        earned_points: c.signal >= 75 ? 10 : c.signal >= 50 ? 7 : 2,
        max_points: 10,
        raw_value: c.signal,
        unit: "%",
        status: c.signal >= 50 ? "pass" : "fail",
        included_in_denominator: true,
        explanation: `Simulated ${c.signal}% signal.`,
      },
    ],
    explanation: `Simulated scenario '${scenario}' scored ${c.score}/100 (${c.grade}).`,
  };

  return {
    session_id: sessionId,
    created_at: now,
    is_simulated: true,
    simulation_scenario: scenario,
    telemetry,
    tests,
    findings: [c.finding],
    health_score,
  };
}
