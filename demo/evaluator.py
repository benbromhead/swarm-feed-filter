"""Evaluation metrics comparing routing approaches across the 48-message board."""

from __future__ import annotations

from typing import Any

from demo.models import (
    AgentDecision,
    BoardMessage,
    GoldLabel,
    RunTelemetry,
    SwarmAgent,
    format_board_source_text,
)


def evaluate_approach(
    approach_id: str,
    label: str,
    mode_tag: str,
    messages: list[BoardMessage],
    agents: list[SwarmAgent],
    decisions: list[AgentDecision],
    gold_labels: dict[str, GoldLabel],
    telemetry: RunTelemetry | None = None,
) -> dict[str, Any]:
    """Compute per-agent and aggregate routing quality and noise-reduction metrics."""
    msg_by_id = {m.id: m for m in messages}
    msg_chars = {m.id: len(format_board_source_text(m)) for m in messages}
    total_board_chars = sum(msg_chars.values())
    decision_by_agent = {d.agent_id: d for d in decisions}

    total_relevant = 0
    total_caught = 0
    total_delivered = 0
    total_irrelevant_pairs = 0
    total_irrelevant_dropped = 0
    quiet_total = 0
    quiet_undisturbed = 0
    decoy_traps_hit = 0
    total_chars_injected = 0
    total_quote_chars_injected = 0
    total_spans = 0
    valid_spans = 0
    error_count = 0

    per_agent: list[dict[str, Any]] = []

    for agent in agents:
        gold = gold_labels[agent.agent_id]
        decision = decision_by_agent[agent.agent_id]

        expected_set = set(gold.relevant_message_ids)
        decoy_set = set(gold.decoy_message_ids)
        delivered_ids = list(decision.delivered_message_ids)
        delivered_set = set(delivered_ids)

        matched_relevant = [mid for mid in gold.relevant_message_ids if mid in delivered_set]
        missed_relevant = [mid for mid in gold.relevant_message_ids if mid not in delivered_set]
        false_positives = [mid for mid in delivered_ids if mid not in expected_set]
        decoys_hit = [mid for mid in delivered_ids if mid in decoy_set]

        irrelevant_count = len(messages) - len(expected_set)
        irrelevant_delivered = len(false_positives)
        irrelevant_dropped = irrelevant_count - irrelevant_delivered

        chars_injected = sum(msg_chars[mid] for mid in delivered_ids if mid in msg_chars)
        agent_valid_spans = [s for s in decision.spans if s.valid]
        quote_chars_injected = (
            sum(len(s.text) for s in agent_valid_spans) if agent_valid_spans else chars_injected
        )
        agent_noise_dropped_pct = (
            round(100.0 * irrelevant_dropped / irrelevant_count, 1)
            if irrelevant_count > 0
            else 100.0
        )

        if gold.expect_quiet:
            quiet_total += 1
            is_undisturbed = (
                len(delivered_ids) == 0 and decision.outcome_status == "no_relevant_updates"
            )
            if is_undisturbed:
                quiet_undisturbed += 1
        else:
            is_undisturbed = None

        if decision.outcome_status == "error":
            error_count += 1

        total_relevant += len(expected_set)
        total_caught += len(matched_relevant)
        total_delivered += len(delivered_ids)
        total_irrelevant_pairs += irrelevant_count
        total_irrelevant_dropped += irrelevant_dropped
        decoy_traps_hit += len(decoys_hit)
        total_chars_injected += chars_injected
        total_quote_chars_injected += quote_chars_injected
        total_spans += len(decision.spans)
        valid_spans += len(agent_valid_spans)

        per_agent.append(
            {
                "agent_id": agent.agent_id,
                "display_name": agent.display_name,
                "team": agent.team,
                "owned_files": list(agent.owned_files),
                "expect_quiet": gold.expect_quiet,
                "outcome_status": decision.outcome_status,
                "raw_status": decision.raw_status,
                "delivered_message_ids": delivered_ids,
                "expected_message_ids": list(gold.relevant_message_ids),
                "decoy_message_ids": list(gold.decoy_message_ids),
                "matched_relevant_ids": matched_relevant,
                "missed_relevant_ids": missed_relevant,
                "false_positive_ids": false_positives,
                "decoys_hit_ids": decoys_hit,
                "quiet_undisturbed": is_undisturbed,
                "delivered_count": len(delivered_ids),
                "chars_injected": chars_injected,
                "quote_chars_injected": quote_chars_injected,
                "board_chars_total": total_board_chars,
                "noise_dropped_pct": agent_noise_dropped_pct,
                "confidence": decision.confidence,
                "uncertain": decision.uncertain,
                "error_message": decision.error_message,
                "spans": [s.to_dict() for s in decision.spans],
                "evidence_spans": [s.to_dict() for s in decision.evidence_spans],
                "matched_keywords": decision.matched_keywords,
                "message_scores": decision.message_scores,
                "delivered_previews": [
                    {
                        "id": mid,
                        "seq": msg_by_id[mid].seq,
                        "channel": msg_by_id[mid].channel,
                        "author": msg_by_id[mid].author,
                        "text": msg_by_id[mid].text,
                    }
                    for mid in delivered_ids
                    if mid in msg_by_id
                ],
            }
        )

    signal_caught_pct = (
        round(100.0 * total_caught / total_relevant, 1) if total_relevant > 0 else 100.0
    )
    precision_pct = (
        round(100.0 * total_caught / total_delivered, 1) if total_delivered > 0 else 100.0
    )
    noise_dropped_pct = (
        round(100.0 * total_irrelevant_dropped / total_irrelevant_pairs, 1)
        if total_irrelevant_pairs > 0
        else 100.0
    )
    avg_chars_per_agent = round(total_chars_injected / len(agents), 1) if agents else 0.0
    avg_quote_chars_per_agent = (
        round(total_quote_chars_injected / len(agents), 1) if agents else 0.0
    )
    valid_span_pct = round(100.0 * valid_spans / total_spans, 1) if total_spans > 0 else 100.0

    telem = telemetry or RunTelemetry()

    return {
        "approach_id": approach_id,
        "label": label,
        "mode_tag": mode_tag,
        "summary": {
            "signal_caught": total_caught,
            "signal_total": total_relevant,
            "signal_caught_pct": signal_caught_pct,
            "precision_pct": precision_pct,
            "noise_dropped_pct": noise_dropped_pct,
            "quiet_agents_undisturbed": quiet_undisturbed,
            "quiet_agents_total": quiet_total,
            "decoy_traps_hit": decoy_traps_hit,
            "total_messages_delivered": total_delivered,
            "total_board_slots": len(agents) * len(messages),
            "avg_chars_per_agent": avg_chars_per_agent,
            "total_chars_injected": total_chars_injected,
            "avg_quote_chars_per_agent": avg_quote_chars_per_agent,
            "total_quote_chars_injected": total_quote_chars_injected,
            "board_chars_total": total_board_chars,
            "chars_saved_pct": round(
                100.0 * (1.0 - (total_chars_injected / (len(agents) * total_board_chars))), 1
            )
            if agents and total_board_chars > 0
            else 0.0,
            "quote_chars_saved_pct": round(
                100.0 * (1.0 - (total_quote_chars_injected / (len(agents) * total_board_chars))),
                1,
            )
            if agents and total_board_chars > 0
            else 0.0,
            "verified_spans": valid_spans,
            "total_spans": total_spans,
            "valid_span_pct": valid_span_pct,
            "error_count": error_count,
        },
        "telemetry": telem.to_dict(),
        "per_agent": per_agent,
    }


def compute_batch_savings(
    batch_result: dict[str, Any],
    sequential_result: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Compute exact batch vs sequential token, cost, HTTP call, and wall-time savings."""
    if not sequential_result:
        return None
    b = batch_result["telemetry"]
    s = sequential_result["telemetry"]

    token_ratio = (
        round(s["input_tokens"] / b["input_tokens"], 2)
        if b.get("input_tokens") and s.get("input_tokens")
        else None
    )
    cost_ratio = (
        round(s["cost_usd"] / b["cost_usd"], 2)
        if b.get("cost_usd") and s.get("cost_usd")
        else None
    )
    e2e_ratio = (
        round(s["end_to_end_ms"] / b["end_to_end_ms"], 2)
        if b.get("end_to_end_ms") and s.get("end_to_end_ms")
        else None
    )
    return {
        "batch_api_calls": b["api_calls"],
        "sequential_api_calls": s["api_calls"],
        "batch_input_tokens": b["input_tokens"],
        "sequential_input_tokens": s["input_tokens"],
        "token_savings_multiplier": token_ratio,
        "batch_cost_usd": b["cost_usd"],
        "sequential_cost_usd": s["cost_usd"],
        "cost_savings_multiplier": cost_ratio,
        "batch_provider_latency_ms": b["provider_latency_ms"],
        "sequential_provider_latency_ms": s["provider_latency_ms"],
        "batch_end_to_end_ms": b["end_to_end_ms"],
        "sequential_end_to_end_ms": s["end_to_end_ms"],
        "wall_time_speedup_multiplier": e2e_ratio,
    }


def compute_head_to_head(
    osp_batch_result: dict[str, Any] | None,
    jev_result: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Compute transparent head-to-head comparison metrics between osp-gen1 batch and Jev."""
    if not osp_batch_result or not jev_result:
        return None
    ot = osp_batch_result["telemetry"]
    jt = jev_result["telemetry"]
    os_ = osp_batch_result["summary"]
    js = jev_result["summary"]

    calls_ratio = (
        round(jt["api_calls"] / ot["api_calls"], 2)
        if ot.get("api_calls") and jt.get("api_calls")
        else None
    )
    tokens_ratio = (
        round(jt["input_tokens"] / ot["input_tokens"], 2)
        if ot.get("input_tokens") and jt.get("input_tokens")
        else None
    )
    cost_ratio = (
        round(jt["cost_usd"] / ot["cost_usd"], 2)
        if ot.get("cost_usd") and jt.get("cost_usd")
        else None
    )
    wall_ratio = (
        round(jt["end_to_end_ms"] / ot["end_to_end_ms"], 2)
        if ot.get("end_to_end_ms") and jt.get("end_to_end_ms")
        else None
    )
    jev_sum_ms = (jt.get("per_call_latency_ms") or {}).get("sum")
    seq_latency_ratio = (
        round(jev_sum_ms / ot["end_to_end_ms"], 2)
        if ot.get("end_to_end_ms") and jev_sum_ms
        else None
    )

    return {
        "osp_model": ot.get("model"),
        "jev_model": jt.get("model"),
        "osp_api_calls": ot.get("api_calls"),
        "jev_api_calls": jt.get("api_calls"),
        "calls_multiplier_jev_vs_osp": calls_ratio,
        "osp_input_tokens": ot.get("input_tokens"),
        "jev_input_tokens": jt.get("input_tokens"),
        "tokens_multiplier_jev_vs_osp": tokens_ratio,
        "osp_cost_usd": ot.get("cost_usd"),
        "jev_cost_usd": jt.get("cost_usd"),
        "jev_cost_source": jt.get("cost_source"),
        "cost_multiplier_jev_vs_osp": cost_ratio,
        "osp_end_to_end_ms": ot.get("end_to_end_ms"),
        "jev_end_to_end_ms": jt.get("end_to_end_ms"),
        "jev_per_call_latency_ms": jt.get("per_call_latency_ms"),
        "jev_concurrency": jt.get("concurrency"),
        "wall_time_multiplier_jev_vs_osp": wall_ratio,
        "sequential_call_sum_vs_osp_wall_multiplier": seq_latency_ratio,
        "osp_signal_caught_pct": os_.get("signal_caught_pct"),
        "jev_signal_caught_pct": js.get("signal_caught_pct"),
        "osp_noise_dropped_pct": os_.get("noise_dropped_pct"),
        "jev_noise_dropped_pct": js.get("noise_dropped_pct"),
        "osp_quiet_agents_undisturbed": os_.get("quiet_agents_undisturbed"),
        "jev_quiet_agents_undisturbed": js.get("quiet_agents_undisturbed"),
        "osp_decoy_traps_hit": os_.get("decoy_traps_hit"),
        "jev_decoy_traps_hit": js.get("decoy_traps_hit"),
        "osp_avg_chars_per_agent": os_.get("avg_chars_per_agent"),
        "osp_avg_quote_chars_per_agent": os_.get("avg_quote_chars_per_agent"),
        "jev_avg_chars_per_agent": js.get("avg_chars_per_agent"),
        "jev_routing_threshold": jt.get("routing_threshold"),
    }
