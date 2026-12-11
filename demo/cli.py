"""CLI entrypoint for `python -m demo swarm-feed`."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from demo.baselines import run_broadcast_all, run_keyword_filter, run_mentions_only
from demo.evaluator import compute_batch_savings, compute_head_to_head, evaluate_approach
from demo.jev_client import (
    DEFAULT_JEV_CONCURRENCY,
    DEFAULT_JEV_THRESHOLD,
    JevAPIError,
    JevConfigError,
    evaluate_jev_scores_to_decisions,
    resolve_jev_credentials,
    run_jev_per_message,
)
from demo.lanius_client import (
    DEFAULT_API_BASE,
    DEFAULT_MODEL,
    LaniusAPIError,
    LaniusConfigError,
    require_api_key,
    run_lanius_batch,
    run_lanius_sequential,
)
from demo.loader import load_agents, load_board, load_fixture_replay, load_gold_labels
from demo.models import RunTelemetry
from demo.verifier import parse_lanius_result_to_decision


def _run_fixture_replay(
    messages: list[Any],
    agents: list[Any],
    replay_data: dict[str, Any],
    *,
    jev_threshold: float = DEFAULT_JEV_THRESHOLD,
) -> tuple[list[Any], RunTelemetry, list[Any], RunTelemetry, list[Any], RunTelemetry]:
    batch_raw = replay_data["batch_replay"]
    seq_raw = replay_data["sequential_replay"]
    jev_raw = replay_data["jev_replay"]

    batch_decisions = [
        parse_lanius_result_to_decision(agent.agent_id, raw_res, messages)
        for agent, raw_res in zip(agents, batch_raw["results"])
    ]
    batch_billing = batch_raw.get("billing") or {}
    batch_telem = RunTelemetry(
        api_calls=1,
        endpoint="/v1/extract_batch",
        model=str(batch_raw.get("model", DEFAULT_MODEL)),
        provider="Lanius",
        lane=str(batch_raw.get("lane", "short")),
        request_ids=(str(batch_raw.get("request_id", "fixture_batch_01")),),
        input_tokens=batch_billing.get("input_tokens"),
        amount_nano_usd=batch_billing.get("amount_nano_usd"),
        cost_usd=(batch_billing["amount_nano_usd"] / 1e9)
        if isinstance(batch_billing.get("amount_nano_usd"), (int, float))
        else None,
        cost_source="fixture_replay",
        price_version=batch_billing.get("price_version"),
        provider_latency_ms=batch_raw.get("diagnostics", {}).get("latency_ms"),
        end_to_end_ms=None,
        live_run=False,
    )

    seq_decisions = [
        parse_lanius_result_to_decision(agent.agent_id, raw_res, messages)
        for agent, raw_res in zip(agents, seq_raw["results"])
    ]
    seq_billing = seq_raw.get("billing") or {}
    seq_telem = RunTelemetry(
        api_calls=len(agents),
        endpoint="/v1/extract",
        model=str(seq_raw.get("model", DEFAULT_MODEL)),
        provider="Lanius",
        lane=str(seq_raw.get("lane", "short")),
        request_ids=tuple(f"fixture_seq_{i + 1:02d}" for i in range(len(agents))),
        input_tokens=seq_billing.get("input_tokens"),
        amount_nano_usd=seq_billing.get("amount_nano_usd"),
        cost_usd=(seq_billing["amount_nano_usd"] / 1e9)
        if isinstance(seq_billing.get("amount_nano_usd"), (int, float))
        else None,
        cost_source="fixture_replay",
        price_version=seq_billing.get("price_version"),
        provider_latency_ms=seq_raw.get("diagnostics", {}).get("latency_ms"),
        end_to_end_ms=None,
        live_run=False,
    )

    default_low = float(jev_raw.get("default_low_score", 0.02))
    raw_scores = jev_raw.get("per_message_scores") or {}
    expanded_scores: dict[str, dict[str, float]] = {}
    for msg in messages:
        overrides = raw_scores.get(msg.id) or {}
        expanded_scores[msg.id] = {
            agent.agent_id: float(overrides.get(agent.agent_id, default_low))
            for agent in agents
        }
    jev_decisions = evaluate_jev_scores_to_decisions(
        messages,
        agents,
        expanded_scores,
        threshold=jev_threshold,
    )
    jev_usage = jev_raw.get("usage") or {}
    jev_cost = jev_usage.get("cost_usd")
    jev_lat = jev_raw.get("per_call_latency_ms")
    jev_telem = RunTelemetry(
        api_calls=int(jev_raw.get("api_calls", len(messages))),
        endpoint=str(jev_raw.get("endpoint", "/api/alpha/decisions")),
        model=str(jev_raw.get("model", "typesafe/jev-1.14")),
        provider=str(jev_raw.get("provider", "OpenRouter / TypeSafe")),
        request_ids=tuple(f"fixture_jev_{i + 1:02d}" for i in range(len(messages))),
        input_tokens=jev_usage.get("input_tokens"),
        output_tokens=jev_usage.get("output_tokens"),
        amount_nano_usd=int(round(jev_cost * 1e9)) if isinstance(jev_cost, (int, float)) else None,
        cost_usd=float(jev_cost) if isinstance(jev_cost, (int, float)) else None,
        cost_source=str(jev_usage.get("cost_source", "fixture_replay")),
        price_version="fixture_replay",
        provider_latency_ms=jev_lat.get("sum") if isinstance(jev_lat, dict) else None,
        end_to_end_ms=jev_raw.get("end_to_end_ms"),
        per_call_latency_ms=jev_lat if isinstance(jev_lat, dict) else None,
        routing_threshold=jev_threshold,
        concurrency=int(jev_raw.get("concurrency", DEFAULT_JEV_CONCURRENCY)),
        live_run=False,
    )

    return batch_decisions, batch_telem, seq_decisions, seq_telem, jev_decisions, jev_telem


def _resolve_live_providers(live_providers: str | None) -> str:
    if live_providers is not None:
        return live_providers
    has_lanius = bool(os.environ.get("LANIUS_API_KEY", "").strip())
    has_jev = bool(
        os.environ.get("OPENROUTER_API_KEY", "").strip()
        or os.environ.get("TYPESAFE_API_KEY", "").strip()
    )
    if has_lanius and has_jev:
        return "both"
    return "lanius"


def execute_swarm_feed(
    *,
    mode: str,
    compare_sequential: bool = False,
    live_providers: str | None = None,
    max_calls: int = 15,
    max_jev_calls: int = 60,
    effort: str = "auto",
    model: str = DEFAULT_MODEL,
    jev_model: str | None = None,
    jev_threshold: float = DEFAULT_JEV_THRESHOLD,
    jev_concurrency: int = DEFAULT_JEV_CONCURRENCY,
    fixtures_dir: Path | None = None,
) -> dict[str, Any]:
    board_meta, messages = load_board(fixtures_dir)
    roster_meta, agents = load_agents(fixtures_dir)
    gold_labels = load_gold_labels(fixtures_dir)

    mentions_eval = evaluate_approach(
        "mentions-only",
        "Mentions only",
        "local_baseline",
        messages,
        agents,
        run_mentions_only(messages, agents),
        gold_labels,
    )
    broadcast_eval = evaluate_approach(
        "broadcast-all",
        "Broadcast all posts",
        "local_baseline",
        messages,
        agents,
        run_broadcast_all(messages, agents),
        gold_labels,
    )
    keyword_eval = evaluate_approach(
        "keyword-filter",
        "Local keyword filter",
        "local_baseline",
        messages,
        agents,
        run_keyword_filter(messages, agents),
        gold_labels,
    )

    approaches: list[dict[str, Any]] = [mentions_eval, broadcast_eval, keyword_eval]
    jev_eval: dict[str, Any] | None = None
    osp_batch_eval: dict[str, Any] | None = None
    sequential_eval: dict[str, Any] | None = None
    resolved_providers: str | None = None

    if mode == "fixture":
        replay_data = load_fixture_replay(fixtures_dir)
        b_dec, b_tel, s_dec, s_tel, j_dec, j_tel = _run_fixture_replay(
            messages,
            agents,
            replay_data,
            jev_threshold=jev_threshold,
        )
        jev_eval = evaluate_approach(
            "jev-classifier",
            'Jev "For You" classifier',
            "synthetic_fixture_replay",
            messages,
            agents,
            j_dec,
            gold_labels,
            telemetry=j_tel,
        )
        osp_batch_eval = evaluate_approach(
            "osp-gen1-batch",
            'osp-gen1 "For You" feed',
            "synthetic_fixture_replay",
            messages,
            agents,
            b_dec,
            gold_labels,
            telemetry=b_tel,
        )
        sequential_eval = evaluate_approach(
            "osp-gen1-sequential",
            "osp-gen1 (8 separate calls)",
            "synthetic_fixture_replay",
            messages,
            agents,
            s_dec,
            gold_labels,
            telemetry=s_tel,
        )
        approaches.extend([jev_eval, osp_batch_eval])
        live_run = False
    elif mode == "live":
        resolved_providers = _resolve_live_providers(live_providers)
        run_lanius = resolved_providers in ("both", "lanius")
        run_jev = resolved_providers in ("both", "jev")

        # Validate ALL credentials and call caps BEFORE firing any HTTP request.
        lanius_key = ""
        api_base = os.environ.get("LANIUS_API_BASE", DEFAULT_API_BASE)
        if run_lanius:
            lanius_key = require_api_key()
            planned_lanius_calls = 1 + (len(agents) if compare_sequential else 0)
            if planned_lanius_calls > max_calls:
                raise LaniusConfigError(
                    f"Planned live Lanius API calls ({planned_lanius_calls}) exceed --max-calls ({max_calls}). "
                    f"Raise --max-calls to at least {planned_lanius_calls} or omit --compare-sequential."
                )

        jev_creds: tuple[str, str, str, str] | None = None
        if run_jev:
            jev_creds = resolve_jev_credentials(model=jev_model)
            if len(messages) > max_jev_calls:
                raise JevConfigError(
                    f"Planned live Jev API calls ({len(messages)}) exceed --max-jev-calls ({max_jev_calls}). "
                    f"Raise --max-jev-calls to at least {len(messages)}."
                )

        if run_jev and jev_creds is not None:
            j_key, j_url, j_model, j_provider = jev_creds
            j_dec, j_tel, _ = run_jev_per_message(
                messages,
                agents,
                api_key=j_key,
                endpoint=j_url,
                model=j_model,
                provider_label=j_provider,
                threshold=jev_threshold,
                max_calls=max_jev_calls,
                concurrency=jev_concurrency,
            )
            jev_eval = evaluate_approach(
                "jev-classifier",
                'Jev "For You" classifier',
                "live_jev",
                messages,
                agents,
                j_dec,
                gold_labels,
                telemetry=j_tel,
            )
            approaches.append(jev_eval)

        if run_lanius:
            b_dec, b_tel, _ = run_lanius_batch(
                messages,
                agents,
                api_key=lanius_key,
                api_base=api_base,
                model=model,
                effort=effort,
            )
            osp_batch_eval = evaluate_approach(
                "osp-gen1-batch",
                'osp-gen1 "For You" feed',
                "live_osp_gen1",
                messages,
                agents,
                b_dec,
                gold_labels,
                telemetry=b_tel,
            )
            approaches.append(osp_batch_eval)
            if compare_sequential:
                s_dec, s_tel, _ = run_lanius_sequential(
                    messages,
                    agents,
                    api_key=lanius_key,
                    api_base=api_base,
                    model=model,
                    effort=effort,
                )
                sequential_eval = evaluate_approach(
                    "osp-gen1-sequential",
                    "osp-gen1 (8 separate calls)",
                    "live_osp_gen1",
                    messages,
                    agents,
                    s_dec,
                    gold_labels,
                    telemetry=s_tel,
                )
        live_run = True
    else:
        raise ValueError(f"Unsupported mode: {mode!r}")

    batch_savings = (
        compute_batch_savings(osp_batch_eval, sequential_eval) if osp_batch_eval else None
    )
    head_to_head = compute_head_to_head(osp_batch_eval, jev_eval)

    report = {
        "demo": "swarm-feed-filter",
        "schema_version": "1.1.0",
        "mode": mode,
        "live_providers": resolved_providers,
        "live_run": live_run,
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "board": board_meta,
        "roster": roster_meta,
        "approaches": approaches,
        "sequential_comparison": sequential_eval,
        "batch_savings": batch_savings,
        "head_to_head": head_to_head,
    }
    return report


def _format_agent_breakdown(title: str, approach: dict[str, Any]) -> list[str]:
    lines = ["", title]
    for row in approach["per_agent"]:
        routed = (
            ", ".join(row["delivered_message_ids"])
            if row["delivered_message_ids"]
            else "— (undisturbed)"
        )
        expected = (
            ", ".join(row["expected_message_ids"])
            if row["expected_message_ids"]
            else "— (quiet)"
        )
        status_note = row["outcome_status"]
        if row["missed_relevant_ids"]:
            status_note += f" [missed: {','.join(row['missed_relevant_ids'])}]"
        if row["false_positive_ids"]:
            status_note += f" [extra: {','.join(row['false_positive_ids'])}]"
        quote_note = ""
        if row.get("quote_chars_injected") != row.get("chars_injected"):
            quote_note = f" (quotes={row['quote_chars_injected']})"
        lines.append(
            f"  - {row['agent_id']:<20} status={status_note:<26} "
            f"routed=[{routed}] expected=[{expected}] "
            f"chars={row['chars_injected']}{quote_note}/{row['board_chars_total']}"
        )
    return lines


def format_report_text(report: dict[str, Any]) -> str:
    if report["live_run"]:
        prov = report.get("live_providers")
        if prov == "both":
            mode_banner = "LIVE HEAD-TO-HEAD RUN (osp-gen1 + Jev)"
        elif prov == "jev":
            mode_banner = "LIVE JEV RUN (typesafe/jev-1.14)"
        else:
            mode_banner = "LIVE LANIUS osp-gen1 RUN"
    else:
        mode_banner = "SYNTHETIC FIXTURE REPLAY — live API not run"

    lines: list[str] = [
        f"=== swarm-feed-filter :: {mode_banner} ===",
        (
            f"Board: {report['board']['board_id']} ({report['board']['message_count']} messages) | "
            f"Agents: {report['roster']['agent_count']} (6 active updates, 2 quiet)"
        ),
        "",
        "Approach Comparison (48-Message Shared Swarm Board -> 8 Specialist Agents):",
        (
            f"  {'Approach':<28} {'Signal Caught':>14} {'Noise Dropped':>14} "
            f"{'Quiet Agents':>13} {'Decoys Hit':>11} {'Avg Chars/Agent':>16}"
        ),
        "  " + "-" * 100,
    ]

    for app in report["approaches"]:
        s = app["summary"]
        sig = f"{s['signal_caught']}/{s['signal_total']} ({s['signal_caught_pct']:.1f}%)"
        noise = f"{s['noise_dropped_pct']:.1f}%"
        quiet = f"{s['quiet_agents_undisturbed']}/{s['quiet_agents_total']}"
        decoys = str(s["decoy_traps_hit"])
        avg_c = f"{s['avg_chars_per_agent']:,.0f}"
        if (
            app["approach_id"] == "osp-gen1-batch"
            and s.get("avg_quote_chars_per_agent") is not None
            and s["avg_quote_chars_per_agent"] < s["avg_chars_per_agent"]
        ):
            avg_c = f"{s['avg_chars_per_agent']:,.0f} ({s['avg_quote_chars_per_agent']:,.0f}q)"
        lines.append(
            f"  {app['label']:<28} {sig:>14} {noise:>14} {quiet:>13} {decoys:>11} {avg_c:>16}"
        )

    osp_batch = next(
        (a for a in report["approaches"] if a["approach_id"] == "osp-gen1-batch"),
        None,
    )
    jev_app = next(
        (a for a in report["approaches"] if a["approach_id"] == "jev-classifier"),
        None,
    )

    if osp_batch:
        lines.extend(
            _format_agent_breakdown(
                "osp-gen1 Shared Batch Routing Breakdown (1 POST /v1/extract_batch call):",
                osp_batch,
            )
        )
    if jev_app:
        thresh = jev_app["telemetry"].get("routing_threshold", DEFAULT_JEV_THRESHOLD)
        calls = jev_app["telemetry"].get("api_calls", 48)
        lines.extend(
            _format_agent_breakdown(
                f"Jev Per-Message Classifier Breakdown ({calls} calls, noul >= {thresh:g}):",
                jev_app,
            )
        )

    lines.append("")
    lines.append("Measured Telemetry:")
    if osp_batch:
        telem = osp_batch["telemetry"]
        tokens_str = f"{telem['input_tokens']:,}" if telem["input_tokens"] is not None else "n/a"
        cost_str = f"${telem['cost_usd']:.6f}" if telem["cost_usd"] is not None else "n/a"
        prov_str = (
            f"{telem['provider_latency_ms']:.1f} ms"
            if telem["provider_latency_ms"] is not None
            else "n/a"
        )
        e2e_str = f"{telem['end_to_end_ms']:.1f} ms" if telem["end_to_end_ms"] is not None else "n/a"
        lines.append(
            f"  osp-gen1 Batch (/v1/extract_batch): calls={telem['api_calls']} | "
            f"input_tokens={tokens_str} | cost={cost_str} ({telem.get('cost_source') or 'n/a'}) | "
            f"provider_latency={prov_str} | wall_time={e2e_str} | "
            f"verified_spans={osp_batch['summary']['verified_spans']}/{osp_batch['summary']['total_spans']}"
        )

    savings = report.get("batch_savings")
    if savings:
        seq_tokens = (
            f"{savings['sequential_input_tokens']:,}"
            if savings["sequential_input_tokens"] is not None
            else "n/a"
        )
        seq_cost = (
            f"${savings['sequential_cost_usd']:.6f}"
            if savings["sequential_cost_usd"] is not None
            else "n/a"
        )
        seq_prov = (
            f"{savings['sequential_provider_latency_ms']:.1f} ms"
            if savings["sequential_provider_latency_ms"] is not None
            else "n/a"
        )
        seq_e2e = (
            f"{savings['sequential_end_to_end_ms']:.1f} ms"
            if savings["sequential_end_to_end_ms"] is not None
            else "n/a"
        )
        lines.append(
            f"  osp-gen1 Sequential (/v1/extract):  calls={savings['sequential_api_calls']} | "
            f"input_tokens={seq_tokens} | cost={seq_cost} | "
            f"provider_latency={seq_prov} | wall_time={seq_e2e}"
        )
        mult_parts: list[str] = []
        if savings.get("token_savings_multiplier"):
            mult_parts.append(f"{savings['token_savings_multiplier']:.2f}x fewer input tokens")
        if savings.get("cost_savings_multiplier"):
            mult_parts.append(f"{savings['cost_savings_multiplier']:.2f}x lower API cost")
        if savings.get("wall_time_speedup_multiplier"):
            w = savings["wall_time_speedup_multiplier"]
            if w >= 1.0:
                mult_parts.append(f"{w:.2f}x faster wall time")
            else:
                mult_parts.append(f"{1.0 / w:.2f}x slower wall time")
        if mult_parts:
            lines.append("  osp-gen1 Batch advantage:           " + " | ".join(mult_parts))

    if jev_app:
        jt = jev_app["telemetry"]
        j_tokens = f"{jt['input_tokens']:,}" if jt["input_tokens"] is not None else "n/a"
        j_cost = f"${jt['cost_usd']:.6f}" if jt["cost_usd"] is not None else "n/a"
        j_wall = f"{jt['end_to_end_ms']:.1f} ms" if jt["end_to_end_ms"] is not None else "n/a"
        lat = jt.get("per_call_latency_ms") or {}
        lat_str = (
            f"avg={lat['avg']:.1f} ms, median={lat['median']:.1f} ms, "
            f"p95={lat['p95']:.1f} ms, sum={lat['sum']:.1f} ms"
            if lat
            else "n/a"
        )
        lines.append(
            f"  Jev ({jt.get('model')} via {jt.get('endpoint')}): calls={jt['api_calls']} "
            f"(concurrency={jt.get('concurrency')}) | input_tokens={j_tokens} | "
            f"cost={j_cost} ({jt.get('cost_source') or 'n/a'}) | wall_time={j_wall}"
        )
        lines.append(
            f"  Jev per-call latency & threshold:   {lat_str} | threshold=noul>={jt.get('routing_threshold')}"
        )

    h2h = report.get("head_to_head")
    if h2h:
        parts: list[str] = []
        if h2h.get("calls_multiplier_jev_vs_osp"):
            parts.append(f"{h2h['calls_multiplier_jev_vs_osp']:.0f}x fewer API calls")
        if h2h.get("tokens_multiplier_jev_vs_osp"):
            parts.append(f"{h2h['tokens_multiplier_jev_vs_osp']:.2f}x fewer input tokens")
        if h2h.get("cost_multiplier_jev_vs_osp"):
            parts.append(f"{h2h['cost_multiplier_jev_vs_osp']:.2f}x lower API cost")
        if h2h.get("wall_time_multiplier_jev_vs_osp"):
            w = h2h["wall_time_multiplier_jev_vs_osp"]
            if w >= 1.0:
                parts.append(f"{w:.2f}x faster wall time")
            else:
                parts.append(f"{1.0 / w:.2f}x slower wall time (parallel Jev)")
        if parts:
            lines.append("  Head-to-head (osp-gen1 vs Jev):     " + " | ".join(parts))

    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m demo",
        description="Swarm Feed Filter — personalized multi-agent board routing comparing osp-gen1 vs Jev.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sf = sub.add_parser(
        "swarm-feed",
        help="Compare 5 message-board routing approaches across 8 swarm agents.",
    )
    sf.add_argument(
        "--mode",
        choices=("fixture", "live"),
        default="fixture",
        help="Execution mode: 'fixture' (offline deterministic replay) or 'live' (real API calls).",
    )
    sf.add_argument(
        "--live-providers",
        choices=("both", "lanius", "jev"),
        default=None,
        help=(
            "Which live provider(s) to run when --mode live: 'both', 'lanius', or 'jev'. "
            "Defaults to 'both' when LANIUS_API_KEY and OPENROUTER_API_KEY/TYPESAFE_API_KEY are set, else 'lanius'."
        ),
    )
    sf.add_argument(
        "--compare-sequential",
        action="store_true",
        help="In live mode, also run 8 separate /v1/extract calls to measure exact osp-gen1 batch savings.",
    )
    sf.add_argument(
        "--max-calls",
        type=int,
        default=15,
        help="Safety cap on live Lanius osp-gen1 HTTP calls before dispatching (default: 15).",
    )
    sf.add_argument(
        "--max-jev-calls",
        type=int,
        default=60,
        help="Safety cap on live Jev per-message HTTP calls before dispatching (default: 60).",
    )
    sf.add_argument(
        "--jev-threshold",
        type=float,
        default=DEFAULT_JEV_THRESHOLD,
        help="Routing probability threshold for Jev `noul` scores (default: 0.5).",
    )
    sf.add_argument(
        "--jev-concurrency",
        type=int,
        default=DEFAULT_JEV_CONCURRENCY,
        help="Bounded worker threads for Jev's 48 independent per-message calls (default: 8).",
    )
    sf.add_argument(
        "--jev-model",
        type=str,
        default=None,
        help="Optional Jev model override (default: typesafe/jev-1.14 on OpenRouter or jev-latest on TypeSafe).",
    )
    sf.add_argument(
        "--effort",
        choices=("fast", "auto", "max"),
        default="auto",
        help="Lanius osp-gen1 effort setting in live mode (default: auto).",
    )
    sf.add_argument(
        "--json-out",
        type=Path,
        default=None,
        help="Optional path to write the full structured JSON report.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "swarm-feed":
        try:
            report = execute_swarm_feed(
                mode=args.mode,
                compare_sequential=args.compare_sequential,
                live_providers=args.live_providers,
                max_calls=args.max_calls,
                max_jev_calls=args.max_jev_calls,
                effort=args.effort,
                jev_model=args.jev_model,
                jev_threshold=args.jev_threshold,
                jev_concurrency=args.jev_concurrency,
            )
        except (LaniusConfigError, JevConfigError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        except (LaniusAPIError, JevAPIError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1

        output_text = format_report_text(report)
        print(output_text)

        if args.json_out is not None:
            args.json_out.parent.mkdir(parents=True, exist_ok=True)
            args.json_out.write_text(
                json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
        return 0

    parser.error(f"Unknown command: {args.command}")
    return 2
