export type MeasurementSource =
  | "netsh_wlan"
  | "ipconfig_all"
  | "psutil"
  | "simulation_fixture"
  | "unavailable";

export type TelemetryCollectionStatus =
  | "connected"
  | "disconnected"
  | "no_adapter"
  | "service_unavailable"
  | "unsupported_platform"
  | "error";

export type ProbeStatus = "pass" | "warn" | "fail" | "unavailable";
export type SeverityLevel = "critical" | "high" | "medium" | "low" | "info";
export type ConfidenceLevel = "high" | "medium" | "low";
export type HealthGrade = "Excellent" | "Good" | "Fair" | "Poor" | "Critical";

export type SimulationScenario =
  | "healthy"
  | "weak_signal"
  | "high_latency"
  | "packet_loss"
  | "high_jitter"
  | "dns_failure"
  | "gateway_failure";

export interface WifiInterfaceSummary {
  name: string;
  description: string | null;
  guid: string | null;
  mac_address: string | null;
  interface_type: string | null;
  state: string | null;
  is_up: boolean | null;
  ssid: string | null;
  bssid: string | null;
  signal_percent: number | null;
  rssi_dbm: number | null;
  frequency_band: string | null;
  channel: number | null;
  radio_type: string | null;
  authentication: string | null;
  cipher: string | null;
  receive_rate_mbps: number | null;
  transmit_rate_mbps: number | null;
  mtu: number | null;
  local_ipv4: string | null;
  subnet_mask: string | null;
  ipv6_addresses: string[];
  default_gateway_ipv4: string | null;
  default_gateways: string[];
  dns_servers: string[];
  dhcp_enabled: boolean | null;
  dhcp_server: string | null;
}

export interface SystemInterfaceBrief {
  name: string;
  is_up: boolean;
  mtu: number | null;
  link_speed_mbps: number | null;
  ipv4_addresses: string[];
  mac_address: string | null;
}

export interface NetworkTelemetry {
  collected_at: string;
  platform: string;
  collection_status: TelemetryCollectionStatus;
  status_message: string;
  is_simulated: boolean;
  adapter_name: string | null;
  adapter_description: string | null;
  adapter_status: string | null;
  interface_status: string | null;
  mac_address: string | null;
  ssid: string | null;
  bssid: string | null;
  signal_percent: number | null;
  rssi_dbm: number | null;
  frequency_band: string | null;
  channel: number | null;
  radio_type: string | null;
  authentication: string | null;
  cipher: string | null;
  receive_rate_mbps: number | null;
  transmit_rate_mbps: number | null;
  local_ip_address: string | null;
  subnet_mask: string | null;
  ipv6_addresses: string[];
  default_gateway: string | null;
  default_gateways: string[];
  dns_servers: string[];
  mtu: number | null;
  field_sources: Record<string, MeasurementSource>;
  warnings: string[];
  interfaces: WifiInterfaceSummary[];
}

export interface InterfaceInventoryResponse {
  collected_at: string;
  platform: string;
  status: TelemetryCollectionStatus;
  status_message: string;
  wifi_interfaces: WifiInterfaceSummary[];
  system_interfaces: SystemInterfaceBrief[];
  warnings: string[];
}

export interface DiagnosticTestResult {
  test_name: string;
  measured_value: number | string | boolean | null;
  unit: string | null;
  status: ProbeStatus;
  timestamp: string;
  measurement_source: string;
  details: Record<string, unknown>;
  error: string | null;
}

export interface DiagnosticFinding {
  id: string;
  title: string;
  severity: SeverityLevel;
  category: string;
  confirmed_observations: string[];
  supporting_measurements: Record<string, unknown>;
  probable_root_cause: string;
  possible_explanations: string[];
  confidence: ConfidenceLevel;
  recommended_actions: string[];
  verification_procedure: string;
}

export interface HealthScoreComponent {
  component: string;
  label: string;
  weight: number;
  earned_points: number;
  max_points: number;
  raw_value: number | string | boolean | null;
  unit: string | null;
  status: ProbeStatus;
  included_in_denominator: boolean;
  explanation: string;
}

export interface HealthScoreResult {
  score: number;
  grade: HealthGrade;
  certified: boolean;
  certification_note: string;
  is_partial: boolean;
  measured_weight_coverage_percent: number;
  applied_cap: number | null;
  cap_reason: string | null;
  components: HealthScoreComponent[];
  explanation: string;
}

export interface DiagnosticSession {
  session_id: string;
  created_at: string;
  is_simulated: boolean;
  simulation_scenario: SimulationScenario | null;
  telemetry: NetworkTelemetry;
  tests: DiagnosticTestResult[];
  findings: DiagnosticFinding[];
  health_score: HealthScoreResult;
}

export interface AgentHealthResponse {
  status: "ok";
  service: string;
  version: string;
  platform: string;
  is_windows: boolean;
  iperf3_configured: boolean;
  default_ping_count: number;
  uptime_seconds: number;
}

export interface CloudHealthResponse {
  status: "ok";
  service: string;
  version: string;
  ai_provider: string;
  groq_configured: boolean;
  rate_limit_general_per_min: number;
  rate_limit_ai_per_min: number;
}

export interface AIDiagnosisResponse {
  source: "groq" | "deterministic_fallback";
  model: string | null;
  fallback_reason: string | null;
  summary: string;
  confirmed_observations: string[];
  probable_hypotheses: string[];
  troubleshooting_steps: string[];
  verification_steps: string[];
  concept_note: string;
  disclaimer: string;
}

export interface AIExplainResponse {
  source: "groq" | "deterministic_fallback";
  model: string | null;
  fallback_reason: string | null;
  topic: string;
  explanation: string;
  grounded_context: string[];
  key_takeaways: string[];
  disclaimer: string;
}

export interface ReportGenerateResponse {
  generated_at: string;
  session_id: string;
  is_simulated: boolean;
  executive_summary: string;
  markdown_report: string;
  structured_report: Record<string, unknown>;
}

export interface AnomalyAlert {
  metric: string;
  label: string;
  current_value: number;
  unit: string;
  baseline_mean: number;
  baseline_stddev: number;
  sample_count: number;
  severity: "warn" | "high";
  summary: string;
}

export interface AppSettings {
  localAgentUrl: string;
  cloudApiUrl: string;
  pingCount: number;
  pingTarget: "1.1.1.1" | "8.8.8.8" | "9.9.9.9";
  dnsDomain: "example.com" | "cloudflare.com" | "google.com";
}

export type InterfaceCategory =
  | "wifi"
  | "ethernet"
  | "bluetooth"
  | "loopback"
  | "virtual"
  | "other";

export type CaptureState =
  | "IDLE"
  | "STARTING"
  | "CAPTURING"
  | "STOPPING"
  | "COMPLETED"
  | "FAILED";

export interface TSharkStatusInfo {
  installed: boolean;
  executable_path: string | null;
  version: string | null;
  npcap_available: boolean | null;
  npcap_version: string | null;
  permission_issue: boolean;
  monitor_mode_supported: boolean;
  monitor_mode_note: string;
  status_message: string;
  warnings: string[];
}

export interface CaptureInterfaceInfo {
  index: number;
  device_name: string;
  friendly_name: string;
  category: InterfaceCategory;
  is_active_wifi: boolean;
  is_capturable: boolean;
  matched_adapter_description: string | null;
}

export interface PacketInterfacesResponse {
  tshark: TSharkStatusInfo;
  interfaces: CaptureInterfaceInfo[];
  recommended_interface: string | null;
}

export interface PacketCaptureStatusResponse {
  capture_id: string | null;
  state: CaptureState;
  interface_id: string | null;
  interface_name: string | null;
  started_at: string | null;
  completed_at: string | null;
  duration_limit_seconds: number | null;
  max_packets: number | null;
  elapsed_seconds: number | null;
  packet_count: number;
  file_size_bytes: number;
  file_ready: boolean;
  error: string | null;
}

export interface ProtocolStats {
  tcp_packets: number;
  udp_packets: number;
  quic_packets: number;
  dns_packets: number;
  icmp_packets: number;
  icmpv6_packets: number;
  tls_packets: number;
  http_packets: number;
  arp_packets: number;
  dhcp_packets: number;
  other_packets: number;
}

export interface TcpAnalysisStats {
  total_tcp_packets: number;
  retransmissions: number;
  fast_retransmissions: number;
  duplicate_acks: number;
  out_of_order: number;
  resets: number;
  syn_packets: number;
  syn_ack_packets: number;
  fin_packets: number;
  retransmission_ratio_percent: number | null;
  reset_ratio_percent: number | null;
}

export interface DnsAnalysisStats {
  total_dns_packets: number;
  queries: number;
  responses: number;
  unanswered_queries: number;
  avg_response_time_ms: number | null;
  min_response_time_ms: number | null;
  max_response_time_ms: number | null;
  p95_response_time_ms: number | null;
  query_types: Record<string, number>;
  response_codes: Record<string, number>;
  failed_responses: number;
}

export interface ProtocolCountItem {
  protocol: string;
  packets: number;
  share_percent: number;
}

export interface IpCounterItem {
  ip: string;
  packets: number;
  bytes: number;
}

export interface ConversationStat {
  source_ip: string;
  destination_ip: string;
  packets: number;
  bytes: number;
  protocols: string[];
}

export interface TrafficTimeBucket {
  second_offset: number;
  timestamp_label: string;
  packets: number;
  bytes: number;
}

export interface TrafficAnalysisStats {
  total_packets: number;
  total_bytes: number;
  average_packet_size_bytes: number;
  capture_duration_seconds: number;
  ipv4_packets: number;
  ipv6_packets: number;
  top_protocols: ProtocolCountItem[];
  top_conversations: ConversationStat[];
  top_source_ips: IpCounterItem[];
  top_destination_ips: IpCounterItem[];
  traffic_timeline: TrafficTimeBucket[];
}

export interface IcmpAnalysisStats {
  echo_requests: number;
  echo_replies: number;
  icmpv6_echo_requests: number;
  icmpv6_echo_replies: number;
  unanswered_echo_requests: number;
  response_rate_percent: number | null;
  avg_rtt_ms: number | null;
  min_rtt_ms: number | null;
  max_rtt_ms: number | null;
  rtt_samples: number;
}

export interface PacketFinding {
  id: string;
  title: string;
  severity: SeverityLevel;
  metric_value: string;
  evidence: string[];
  possible_causes: string[];
  recommended_action: string;
  confidence: ConfidenceLevel;
  limitations: string;
}

export interface PacketCorrelationContext {
  wifi_connected: boolean;
  ssid: string | null;
  adapter_name: string | null;
  frequency_band: string | null;
  channel: number | null;
  signal_percent: number | null;
  capture_layer_note: string;
  correlation_notes: string[];
}

export interface PacketAnalysisReport {
  analysis_id: string;
  analyzed_at: string;
  source_type: "live_capture" | "uploaded_file";
  capture_id: string | null;
  filename: string;
  file_size_bytes: number;
  tshark_version: string | null;
  protocols: ProtocolStats;
  tcp: TcpAnalysisStats;
  dns: DnsAnalysisStats;
  traffic: TrafficAnalysisStats;
  icmp: IcmpAnalysisStats;
  findings: PacketFinding[];
  correlation: PacketCorrelationContext;
  limitations: string[];
}

export interface AIPacketExplainResponse {
  source: "groq" | "deterministic_fallback";
  model: string | null;
  fallback_reason: string | null;
  what_happened: string;
  concerning_metrics: string[];
  possible_causes: string[];
  severity_assessment: string;
  next_steps: string[];
  disclaimer: string;
}
