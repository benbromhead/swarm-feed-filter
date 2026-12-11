"""Unit and integration tests for TypeSafe Jev client, CLI flags, and 5-approach evaluation."""

from __future__ import annotations

import io
import json
import urllib.error
from unittest import mock

import pytest

from demo.cli import execute_swarm_feed, main
from demo.evaluator import compute_head_to_head, evaluate_approach
from demo.jev_client import (
    DEFAULT_OPENROUTER_MODEL,
    DEFAULT_TYPESAFE_MODEL,
    JEV_INPUT_RATE_USD_PER_1M,
    OPENROUTER_DECISIONS_URL,
    TYPESAFE_SYSTEMONE_URL,
    JevAPIError,
    JevConfigError,
    agent_question_key,
    build_jev_question_instruction,
    evaluate_jev_scores_to_decisions,
    parse_jev_answer_score,
    resolve_jev_credentials,
    run_jev_per_message,
)
from demo.loader import load_agents, load_board, load_gold_labels


def test_parse_jev_answer_score_variants() -> None:
    assert parse_jev_answer_score({"type": "noul", "noul": 0.91}) == (0.91, None)
    assert parse_jev_answer_score({"type": "noul", "noul": 0.01}) == (0.01, None)
    assert parse_jev_answer_score({"decision": True, "probability": 0.88}) == (0.88, True)
    assert parse_jev_answer_score(True) == (1.0, True)
    assert parse_jev_answer_score(False) == (0.0, False)
    assert parse_jev_answer_score(0.42) == (0.42, None)

    with pytest.raises(JevAPIError):
        parse_jev_answer_score({"unexpected": "shape"})


def test_build_jev_question_instructions_fairness() -> None:
    _, agents = load_agents()
    for agent in agents:
        instr = build_jev_question_instruction(agent)
        assert instr.startswith("Does this board message ")
        assert "Return all relevant messages" not in instr
        assert agent.owned_files[0] in instr


def test_resolve_jev_credentials_openrouter_and_native(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)

    with pytest.raises(JevConfigError):
        resolve_jev_credentials()

    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test-key")
    key, url, model, provider = resolve_jev_credentials()
    assert key == "sk-or-test-key"
    assert url == OPENROUTER_DECISIONS_URL
    assert model == DEFAULT_OPENROUTER_MODEL
    assert "OpenRouter" in provider

    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("TYPESAFE_API_KEY", "ts-native-key")
    key, url, model, provider = resolve_jev_credentials()
    assert key == "ts-native-key"
    assert url == TYPESAFE_SYSTEMONE_URL
    assert model == DEFAULT_TYPESAFE_MODEL
    assert provider == "TypeSafe"


def test_jev_cli_missing_key_exits_2_without_fallback(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    monkeypatch.setenv("LANIUS_API_KEY", "sk_lanius_dummy")

    with mock.patch("urllib.request.urlopen") as mocked_open:
        rc = main(["swarm-feed", "--mode", "live", "--live-providers", "jev"])
        assert rc == 2
        mocked_open.assert_not_called()
    captured = capsys.readouterr()
    assert "OPENROUTER_API_KEY" in captured.err
    assert "SYNTHETIC FIXTURE REPLAY" not in captured.out

    # Also verify --live-providers both checks Jev key BEFORE making any Lanius HTTP call
    with mock.patch("urllib.request.urlopen") as mocked_open:
        rc = main(["swarm-feed", "--mode", "live", "--live-providers", "both"])
        assert rc == 2
        mocked_open.assert_not_called()


def test_jev_max_calls_cap_enforced_before_http(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-cap-test")
    with mock.patch("urllib.request.urlopen") as mocked_open:
        rc = main(
            [
                "swarm-feed",
                "--mode",
                "live",
                "--live-providers",
                "jev",
                "--max-jev-calls",
                "20",
            ]
        )
        assert rc == 2
        mocked_open.assert_not_called()
    captured = capsys.readouterr()
    assert "--max-jev-calls" in captured.err


def test_jev_secret_redaction_on_http_error(monkeypatch: pytest.MonkeyPatch) -> None:
    secret_or = "sk-or-v1-SUPER_SECRET_OPENROUTER_999"
    secret_ts = "ts_live_SUPER_SECRET_TYPESAFE_888"
    monkeypatch.setenv("OPENROUTER_API_KEY", secret_or)
    monkeypatch.setenv("TYPESAFE_API_KEY", secret_ts)

    _, messages = load_board()
    _, agents = load_agents()

    err = urllib.error.HTTPError(
        url=OPENROUTER_DECISIONS_URL,
        code=401,
        msg="Unauthorized",
        hdrs=None,
        fp=io.BytesIO(f'{{"error":"bad key {secret_or} and {secret_ts}"}}'.encode("utf-8")),
    )
    with mock.patch("urllib.request.urlopen", side_effect=err):
        with pytest.raises(JevAPIError) as exc_info:
            run_jev_per_message(messages[:1], agents, api_key=secret_or, concurrency=1)
    assert secret_or not in str(exc_info.value)
    assert secret_ts not in str(exc_info.value)
    assert "[REDACTED]" in str(exc_info.value)


def test_jev_threshold_routing_behavior() -> None:
    _, messages = load_board()
    _, agents = load_agents()
    scores = {
        "msg-07": {"payments-worker": 0.92, "auth-worker": 0.12},
        "msg-29": {"payments-worker": 0.55, "auth-worker": 0.04},
        "msg-03": {"payments-worker": 0.49, "auth-worker": 0.01},
    }

    dec_05 = {
        d.agent_id: d
        for d in evaluate_jev_scores_to_decisions(messages, agents, scores, threshold=0.5)
    }
    assert dec_05["payments-worker"].outcome_status == "routed"
    assert dec_05["payments-worker"].delivered_message_ids == ("msg-07", "msg-29")
    assert dec_05["payments-worker"].message_scores["msg-07"] == 0.92
    assert dec_05["payments-worker"].message_scores["msg-03"] == 0.49
    assert dec_05["docs-faq-worker"].outcome_status == "no_relevant_updates"
    assert dec_05["docs-faq-worker"].delivered_message_ids == ()

    dec_08 = {
        d.agent_id: d
        for d in evaluate_jev_scores_to_decisions(messages, agents, scores, threshold=0.8)
    }
    assert dec_08["payments-worker"].delivered_message_ids == ("msg-07",)


def test_mocked_jev_48_calls_api_cost_and_rate_fallback() -> None:
    _, messages = load_board()
    _, agents = load_agents()
    gold = load_gold_labels()

    class _FakeResp:
        def __init__(self, body: dict[str, object]) -> None:
            self._data = json.dumps(body).encode("utf-8")

        def read(self) -> bytes:
            return self._data

        def __enter__(self) -> "_FakeResp":
            return self

        def __exit__(self, *args: object) -> None:
            return None

    seen_payloads: list[dict[str, object]] = []
    seen_auth: list[str] = []

    def make_urlopen(*, include_cost: bool):
        def _fake(req: object, timeout: float = 60.0) -> _FakeResp:
            headers = {k.lower(): v for k, v in req.header_items()}  # type: ignore[attr-defined]
            seen_auth.append(headers["authorization"])
            payload = json.loads(req.data.decode("utf-8"))  # type: ignore[attr-defined]
            seen_payloads.append(payload)
            state: str = payload["state"]

            answers: dict[str, dict[str, object]] = {}
            for agent in agents:
                q_key = agent_question_key(agent.agent_id)
                is_rel = any(
                    f"[#{m.seq} " in state and m.id in gold[agent.agent_id].relevant_message_ids
                    for m in messages
                )
                answers[q_key] = {"type": "noul", "noul": 0.93 if is_rel else 0.02}

            usage: dict[str, object] = {"input_tokens": 550, "output_tokens": 70}
            if include_cost:
                usage["cost"] = 550 * (JEV_INPUT_RATE_USD_PER_1M / 1_000_000.0)
            return _FakeResp(
                {
                    "id": f"gen-dec-{len(seen_payloads):03d}",
                    "model": "typesafe/jev-1.14-20261014",
                    "provider": "TypeSafe",
                    "answers": answers,
                    "usage": usage,
                }
            )

        return _fake

    # Case 1: OpenRouter returns usage.cost (api_reported)
    with mock.patch("urllib.request.urlopen", side_effect=make_urlopen(include_cost=True)):
        decs, telem, _ = run_jev_per_message(
            messages,
            agents,
            api_key="sk-or-mock",
            concurrency=4,
        )

    assert len(seen_payloads) == 48
    assert all(a == "Bearer sk-or-mock" for a in seen_auth)
    assert all(len(p["questions"]) == 8 for p in seen_payloads)  # type: ignore[arg-type]
    assert telem.api_calls == 48
    assert telem.model == "typesafe/jev-1.14-20261014"
    assert telem.input_tokens == 48 * 550
    assert telem.output_tokens == 48 * 70
    assert telem.cost_source == "api_reported"
    assert telem.cost_usd == pytest.approx(48 * 550 * JEV_INPUT_RATE_USD_PER_1M / 1e6, rel=1e-6)
    assert telem.per_call_latency_ms is not None
    assert set(telem.per_call_latency_ms) == {"avg", "median", "p95", "min", "max", "sum"}
    assert telem.concurrency == 4
    assert telem.routing_threshold == 0.5
    assert telem.live_run is True

    jev_eval = evaluate_approach(
        "jev-classifier",
        'Jev "For You" classifier',
        "live_jev",
        messages,
        agents,
        decs,
        gold,
        telemetry=telem,
    )
    assert jev_eval["summary"]["signal_caught"] == 11
    assert jev_eval["summary"]["noise_dropped_pct"] == 100.0
    assert jev_eval["summary"]["quiet_agents_undisturbed"] == 2

    # Case 2: Endpoint omits usage.cost -> rate_computed fallback clearly labeled
    seen_payloads.clear()
    seen_auth.clear()
    with mock.patch("urllib.request.urlopen", side_effect=make_urlopen(include_cost=False)):
        _, telem_rate, _ = run_jev_per_message(
            messages,
            agents,
            api_key="ts-mock",
            endpoint=TYPESAFE_SYSTEMONE_URL,
            model=DEFAULT_TYPESAFE_MODEL,
            provider_label="TypeSafe",
            concurrency=1,
        )
    assert telem_rate.cost_source is not None
    assert telem_rate.cost_source.startswith("rate_computed")
    assert telem_rate.cost_usd == pytest.approx(
        48 * 550 * JEV_INPUT_RATE_USD_PER_1M / 1e6, rel=1e-6
    )


def test_five_approach_fixture_and_head_to_head() -> None:
    report = execute_swarm_feed(mode="fixture")
    assert len(report["approaches"]) == 5
    h2h = report["head_to_head"]
    assert h2h is not None
    assert h2h["osp_api_calls"] == 1
    assert h2h["jev_api_calls"] == 48
    assert h2h["calls_multiplier_jev_vs_osp"] == 48.0
    assert h2h["tokens_multiplier_jev_vs_osp"] > 5.0
    assert h2h["cost_multiplier_jev_vs_osp"] > 5.0

    # Direct helper check
    osp = next(a for a in report["approaches"] if a["approach_id"] == "osp-gen1-batch")
    jev = next(a for a in report["approaches"] if a["approach_id"] == "jev-classifier")
    assert compute_head_to_head(osp, jev) == h2h
