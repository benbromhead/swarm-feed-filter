export type DataMode = 'live' | 'fixture';

export type ApproachKey =
  | 'mentions-only'
  | 'broadcast-all'
  | 'keyword-filter'
  | 'jev-classifier'
  | 'osp-gen1-batch';

export interface BoardMessage {
  id: string;
  seq: number;
  author: string;
  channel: string;
  timestamp: string;
  mentions: string[];
  text: string;
}

export interface SwarmAgent {
  agent_id: string;
  display_name: string;
  team: string;
  owned_files: string[];
  task: string;
  routing_question: string;
}

export interface GoldLabel {
  relevant_message_ids: string[];
  decoy_message_ids: string[];
  expect_quiet: boolean;
  rationale: string;
}

export interface VerifiedSpan {
  source_id: string;
  start: number;
  end: number;
  text: string;
  score: number | null;
  valid: boolean;
  error: string | null;
}

export interface AgentResultRow {
  agent_id: string;
  display_name: string;
  team: string;
  owned_files: string[];
  expect_quiet: boolean;
  outcome_status: 'routed' | 'no_relevant_updates' | 'error';
  raw_status: string;
  delivered_message_ids: string[];
  expected_message_ids: string[];
  decoy_message_ids: string[];
  matched_relevant_ids: string[];
  missed_relevant_ids: string[];
  false_positive_ids: string[];
  decoys_hit_ids: string[];
  quiet_undisturbed: boolean | null;
  delivered_count: number;
  chars_injected: number;
  quote_chars_injected?: number;
  board_chars_total: number;
  noise_dropped_pct: number;
  confidence: number | null;
  uncertain: boolean | null;
  error_message: string | null;
  spans: VerifiedSpan[];
  evidence_spans?: VerifiedSpan[];
  matched_keywords: Record<string, string[]>;
  message_scores?: Record<string, number>;
}

export interface ApproachSummary {
  signal_caught: number;
  signal_total: number;
  signal_caught_pct: number;
  precision_pct: number;
  noise_dropped_pct: number;
  quiet_agents_undisturbed: number;
  quiet_agents_total: number;
  decoy_traps_hit: number;
  total_messages_delivered: number;
  total_board_slots: number;
  avg_chars_per_agent: number;
  total_chars_injected: number;
  avg_quote_chars_per_agent?: number;
  total_quote_chars_injected?: number;
  board_chars_total: number;
  chars_saved_pct: number;
  quote_chars_saved_pct?: number;
  verified_spans: number;
  total_spans: number;
  valid_span_pct: number;
  error_count: number;
}

export interface PerCallLatencyStats {
  avg: number;
  median: number;
  p95: number;
  min: number;
  max: number;
  sum: number;
}

export interface RunTelemetry {
  api_calls: number;
  endpoint: string | null;
  model: string | null;
  provider?: string | null;
  lane: string | null;
  request_ids: string[];
  input_tokens: number | null;
  output_tokens?: number | null;
  amount_nano_usd: number | null;
  cost_usd: number | null;
  cost_source?: string | null;
  price_version: string | null;
  provider_latency_ms: number | null;
  end_to_end_ms: number | null;
  per_call_latency_ms?: PerCallLatencyStats | null;
  routing_threshold?: number | null;
  concurrency?: number | null;
  live_run: boolean;
}

export interface ApproachReport {
  approach_id: ApproachKey;
  label: string;
  mode_tag: string;
  summary: ApproachSummary;
  telemetry: RunTelemetry;
  per_agent: AgentResultRow[];
}

export interface BatchSavings {
  batch_api_calls: number;
  sequential_api_calls: number;
  batch_input_tokens: number | null;
  sequential_input_tokens: number | null;
  token_savings_multiplier: number | null;
  batch_cost_usd: number | null;
  sequential_cost_usd: number | null;
  cost_savings_multiplier: number | null;
  batch_provider_latency_ms: number | null;
  sequential_provider_latency_ms: number | null;
  batch_end_to_end_ms: number | null;
  sequential_end_to_end_ms: number | null;
  wall_time_speedup_multiplier: number | null;
}

export interface HeadToHeadSummary {
  osp_model: string | null;
  jev_model: string | null;
  osp_api_calls: number | null;
  jev_api_calls: number | null;
  calls_multiplier_jev_vs_osp: number | null;
  osp_input_tokens: number | null;
  jev_input_tokens: number | null;
  tokens_multiplier_jev_vs_osp: number | null;
  osp_cost_usd: number | null;
  jev_cost_usd: number | null;
  jev_cost_source: string | null;
  cost_multiplier_jev_vs_osp: number | null;
  osp_end_to_end_ms: number | null;
  jev_end_to_end_ms: number | null;
  jev_per_call_latency_ms: PerCallLatencyStats | null;
  jev_concurrency: number | null;
  wall_time_multiplier_jev_vs_osp: number | null;
  sequential_call_sum_vs_osp_wall_multiplier: number | null;
  osp_signal_caught_pct: number | null;
  jev_signal_caught_pct: number | null;
  osp_noise_dropped_pct: number | null;
  jev_noise_dropped_pct: number | null;
  osp_quiet_agents_undisturbed: number | null;
  jev_quiet_agents_undisturbed: number | null;
  osp_decoy_traps_hit: number | null;
  jev_decoy_traps_hit: number | null;
  osp_avg_chars_per_agent: number | null;
  osp_avg_quote_chars_per_agent: number | null;
  jev_avg_chars_per_agent: number | null;
  jev_routing_threshold: number | null;
}

export interface SwarmFeedReport {
  demo: string;
  schema_version: string;
  mode: DataMode;
  live_providers?: string | null;
  live_run: boolean;
  generated_at_utc: string;
  board: {
    board_id: string;
    version: string;
    license: string;
    description: string;
    message_count: number;
  };
  roster: {
    roster_id: string;
    version: string;
    license: string;
    agent_count: number;
  };
  approaches: ApproachReport[];
  sequential_comparison: ApproachReport | null;
  batch_savings: BatchSavings | null;
  head_to_head: HeadToHeadSummary | null;
}
