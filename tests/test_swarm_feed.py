"""Comprehensive test suite for swarm-feed-filter (offline fixtures, verifier, baselines, client, CLI)."""

from __future__ import annotations

import io
import json
import urllib.error
from pathlib import Path
from unittest import mock

import pytest

from demo.baselines import run_broadcast_all, run_keyword_filter, run_mentions_only
from demo.cli import execute_swarm_feed, main
from demo.evaluator import compute_batch_savings, evaluate_approach
from demo.lanius_client import (
    LaniusAPIError,
    LaniusConfigError,
    require_api_key,
    run_lanius_batch,
    run_lanius_sequential,
)
from demo.loader import load_agents, load_board, load_fixture_replay, load_gold_labels
from demo.models import format_board_source_text, redact_secret
from demo.verifier import parse_lanius_result_to_decision, verify_span


def test_fixtures_integrity_and_separation() -> None:
    board_meta, messages = load_board()
    roster_meta, agents = load_agents()
    gold = load_gold_labels()

    assert board_meta["message_count"] == 48
    assert len(messages) == 48
    assert [m.seq for m in messages] == list(range(1, 49))
    assert [m.id for m in messages] == [f"msg-{i:02d}" for i in range(1, 49)]
    msg_ids = {m.id for m in messages}

    assert roster_meta["agent_count"] == 8
    assert len(agents) == 8

    # Ensure agents.json contains no leaked ground truth keys
    raw_agents = json.loads(
        (Path(__file__).resolve().parent.parent / "fixtures" / "agents.json").read_text(
            encoding="utf-8"
        )
    )
    for item in raw_agents["agents"]:
        assert "relevant_message_ids" not in item
        assert "decoy_message_ids" not in item
        assert "expect_quiet" not in item

    quiet_agents = [aid for aid, lbl in gold.items() if lbl.expect_quiet]
    assert sorted(quiet_agents) == ["docs-faq-worker", "mobile-icons-worker"]

    for agent in agents:
        lbl = gold[agent.agent_id]
        rel = set(lbl.relevant_message_ids)
        dec = set(lbl.decoy_message_ids)
        assert rel.issubset(msg_ids)
        assert dec.issubset(msg_ids)
        assert rel.isdisjoint(dec)
        if lbl.expect_quiet:
            assert len(rel) == 0
        else:
            assert len(rel) >= 1


def test_fixture_replay_spans_verify_verbatim() -> None:
    _, messages = load_board()
    _, agents = load_agents()
    replay = load_fixture_replay()

    assert replay["live_run"] is False
    for key in ("batch_replay", "sequential_replay"):
        results = replay[key]["results"]
        assert len(results) == len(agents)
        for agent, res in zip(agents, results):
            decision = parse_lanius_result_to_decision(agent.agent_id, res, messages)
            assert decision.outcome_status in ("routed", "no_relevant_updates")
            assert all(sp.valid for sp in decision.spans)


def test_verifier_abstention_ignores_trailing_low_confidence_span() -> None:
    _, messages = load_board()
    src0 = format_board_source_text(messages[0])
    trailing_span = {
        "source_id": messages[0].id,
        "start": 0,
        "end": 10,
        "text": src0[:10],
        "score": 0.12,
    }

    for status in ("empty", "insufficient"):
        decision = parse_lanius_result_to_decision(
            "docs-faq-worker",
            {"status": status, "confidence": 0.85, "spans": [trailing_span]},
            messages,
        )
        assert decision.outcome_status == "no_relevant_updates"
        assert decision.delivered_message_ids == ()
        assert decision.spans == ()


def test_verifier_error_and_zero_span_answered_become_error() -> None:
    _, messages = load_board()

    err_dec = parse_lanius_result_to_decision(
        "payments-worker",
        {"status": "error", "error": "upstream timeout"},
        messages,
    )
    assert err_dec.outcome_status == "error"
    assert err_dec.delivered_message_ids == ()

    zero_span_dec = parse_lanius_result_to_decision(
        "payments-worker",
        {"status": "answered", "spans": []},
        messages,
    )
    assert zero_span_dec.outcome_status == "error"
    assert zero_span_dec.delivered_message_ids == ()

    bad_span_dec = parse_lanius_result_to_decision(
        "payments-worker",
        {
            "status": "answered",
            "spans": [
                {
                    "source_id": "msg-07",
                    "start": 0,
                    "end": 5,
                    "text": "WRONG",
                }
            ],
        },
        messages,
    )
    assert bad_span_dec.outcome_status == "error"
    assert len(bad_span_dec.spans) == 1
    assert bad_span_dec.spans[0].valid is False


def test_verify_span_edge_cases() -> None:
    source_texts = {"msg-01": "Hello world"}
    ok = verify_span({"source_id": "msg-01", "start": 0, "end": 5, "text": "Hello"}, source_texts)
    assert ok.valid is True

    unknown = verify_span({"source_id": "msg-99", "start": 0, "end": 2, "text": "He"}, source_texts)
    assert unknown.valid is False

    oob = verify_span({"source_id": "msg-01", "start": 0, "end": 50, "text": "Hello"}, source_texts)
    assert oob.valid is False

    non_int = verify_span(
        {"source_id": "msg-01", "start": "0", "end": 5, "text": "Hello"}, source_texts
    )
    assert non_int.valid is False


def test_baselines_behavior_on_board() -> None:
    _, messages = load_board()
    _, agents = load_agents()
    gold = load_gold_labels()

    mentions_eval = evaluate_approach(
        "mentions-only",
        "Mentions only",
        "local_baseline",
        messages,
        agents,
        run_mentions_only(messages, agents),
        gold,
    )
    broadcast_eval = evaluate_approach(
        "broadcast-all",
        "Broadcast all posts",
        "local_baseline",
        messages,
        agents,
        run_broadcast_all(messages, agents),
        gold,
    )
    kw_eval = evaluate_approach(
        "keyword-filter",
        "Local keyword filter",
        "local_baseline",
        messages,
        agents,
        run_keyword_filter(messages, agents),
        gold,
    )

    # Mentions-only catches only explicitly mentioned update and misses un-mentioned cross-team updates
    assert mentions_eval["summary"]["signal_caught"] == 1
    assert mentions_eval["summary"]["signal_total"] == 11
    assert mentions_eval["summary"]["quiet_agents_undisturbed"] == 2

    # Broadcast-all dumps all 48 messages to all 8 agents (0% noise dropped)
    assert broadcast_eval["summary"]["signal_caught"] == 11
    assert broadcast_eval["summary"]["noise_dropped_pct"] == 0.0
    assert broadcast_eval["summary"]["quiet_agents_undisturbed"] == 0

    # Keyword filter gets tripped by overlapping buzzwords & wakes both quiet agents
    assert kw_eval["summary"]["decoy_traps_hit"] >= 10
    assert kw_eval["summary"]["quiet_agents_undisturbed"] == 0
    mobile_row = next(r for r in kw_eval["per_agent"] if r["agent_id"] == "mobile-icons-worker")
    assert "msg-21" in mobile_row["decoys_hit_ids"]


def test_cli_fixture_mode_and_json_out(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out_json = tmp_path / "fixture_report.json"
    rc = main(["swarm-feed", "--mode", "fixture", "--json-out", str(out_json)])
    assert rc == 0
    captured = capsys.readouterr()
    assert "SYNTHETIC FIXTURE REPLAY" in captured.out
    assert out_json.exists()

    report = json.loads(out_json.read_text(encoding="utf-8"))
    assert report["live_run"] is False
    assert len(report["approaches"]) == 5
    approach_ids = [a["approach_id"] for a in report["approaches"]]
    assert approach_ids == [
        "mentions-only",
        "broadcast-all",
        "keyword-filter",
        "jev-classifier",
        "osp-gen1-batch",
    ]
    osp = next(a for a in report["approaches"] if a["approach_id"] == "osp-gen1-batch")
    assert osp["summary"]["signal_caught"] == 11
    assert osp["summary"]["quiet_agents_undisturbed"] == 2
    assert osp["summary"]["decoy_traps_hit"] == 0
    assert osp["summary"]["avg_quote_chars_per_agent"] < osp["summary"]["avg_chars_per_agent"]
    jev = next(a for a in report["approaches"] if a["approach_id"] == "jev-classifier")
    assert jev["telemetry"]["api_calls"] == 48
    assert jev["summary"]["signal_caught"] == 11
    assert report["batch_savings"]["token_savings_multiplier"] > 5.0
    assert report["head_to_head"] is not None
    assert report["head_to_head"]["calls_multiplier_jev_vs_osp"] == 48.0


def test_live_mode_missing_key_exits_2_no_fallback(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("LANIUS_API_KEY", raising=False)
    rc = main(["swarm-feed", "--mode", "live"])
    assert rc == 2
    captured = capsys.readouterr()
    assert "LANIUS_API_KEY" in captured.err
    assert "SYNTHETIC FIXTURE REPLAY" not in captured.out


def test_live_mode_max_calls_cap_enforced_before_http(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("LANIUS_API_KEY", "sk_test_dummy_cap_key")
    with mock.patch("urllib.request.urlopen") as mocked_open:
        rc = main(["swarm-feed", "--mode", "live", "--compare-sequential", "--max-calls", "5"])
        assert rc == 2
        mocked_open.assert_not_called()
    captured = capsys.readouterr()
    assert "--max-calls" in captured.err


def test_secret_redaction_on_http_error() -> None:
    secret = "sk_live_SUPER_SECRET_TOKEN_98765"
    assert secret not in redact_secret(f"failed with {secret} in header", secret)

    _, messages = load_board()
    _, agents = load_agents()

    err = urllib.error.HTTPError(
        url="https://api.lanius.ai/v1/extract_batch",
        code=401,
        msg="Unauthorized",
        hdrs=None,
        fp=io.BytesIO(f'{{"error":"invalid key {secret}"}}'.encode("utf-8")),
    )
    with mock.patch("urllib.request.urlopen", side_effect=err):
        with pytest.raises(LaniusAPIError) as exc_info:
            run_lanius_batch(messages, agents, api_key=secret)
    assert secret not in str(exc_info.value)
    assert "[REDACTED]" in str(exc_info.value)


def test_mocked_live_batch_and_sequential_client_contract() -> None:
    _, messages = load_board()
    _, agents = load_agents()
    replay = load_fixture_replay()

    seen_headers: list[dict[str, str]] = []
    seen_payloads: list[dict[str, object]] = []

    class _FakeResp:
        def __init__(self, body: dict[str, object]) -> None:
            self._data = json.dumps(body).encode("utf-8")

        def read(self) -> bytes:
            return self._data

        def __enter__(self) -> "_FakeResp":
            return self

        def __exit__(self, *args: object) -> None:
            return None

    def fake_urlopen(req: object, timeout: float = 120.0) -> _FakeResp:
        headers = {k.lower(): v for k, v in req.header_items()}  # type: ignore[attr-defined]
        seen_headers.append(headers)
        payload = json.loads(req.data.decode("utf-8"))  # type: ignore[attr-defined]
        seen_payloads.append(payload)
        if req.full_url.endswith("/v1/extract_batch"):  # type: ignore[attr-defined]
            return _FakeResp(replay["batch_replay"])
        idx = len(seen_payloads) - 2
        res_item = dict(replay["sequential_replay"]["results"][idx])
        res_item["request_id"] = f"req_seq_{idx}"
        res_item["model"] = "osp-gen1"
        res_item["lane"] = "short"
        res_item["diagnostics"] = {"latency_ms": 75.0}
        res_item["billing"] = {
            "input_tokens": 2210,
            "amount_nano_usd": 66300,
            "price_version": "osp-gen1-v1",
        }
        return _FakeResp(res_item)

    with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
        b_dec, b_tel, _ = run_lanius_batch(messages, agents, api_key="sk_mock_key")
        s_dec, s_tel, _ = run_lanius_sequential(messages, agents, api_key="sk_mock_key")

    assert len(b_dec) == 8
    assert len(s_dec) == 8
    assert b_tel.api_calls == 1
    assert s_tel.api_calls == 8
    assert b_tel.input_tokens == 2350
    assert s_tel.input_tokens == 2210 * 8
    assert b_tel.live_run is True
    assert b_tel.end_to_end_ms is not None

    # Every call sends Bearer auth, return_evidence=True, and unique Idempotency-Key
    idempotency_keys = [h["idempotency-key"] for h in seen_headers]
    assert len(set(idempotency_keys)) == len(idempotency_keys) == 9
    assert all(h["authorization"] == "Bearer sk_mock_key" for h in seen_headers)
    assert all(p["return_evidence"] is True for p in seen_payloads)
    assert all(p["model"] == "osp-gen1" for p in seen_payloads)

    gold = load_gold_labels()
    b_eval = evaluate_approach("osp-gen1-batch", "batch", "live", messages, agents, b_dec, gold, b_tel)
    s_eval = evaluate_approach("osp-gen1-seq", "seq", "live", messages, agents, s_dec, gold, s_tel)
    savings = compute_batch_savings(b_eval, s_eval)
    assert savings is not None
    assert savings["batch_api_calls"] == 1
    assert savings["sequential_api_calls"] == 8
    assert savings["token_savings_multiplier"] == round((2210 * 8) / 2350, 2)


def test_require_api_key_whitespace_rejected() -> None:
    with pytest.raises(LaniusConfigError):
        require_api_key("   ")


def test_execute_swarm_feed_fixture_structure() -> None:
    report = execute_swarm_feed(mode="fixture")
    assert report["demo"] == "swarm-feed-filter"
    assert report["board"]["message_count"] == 48
    assert report["roster"]["agent_count"] == 8
