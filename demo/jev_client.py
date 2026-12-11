"""Stdlib-only HTTP client for TypeSafe Jev via OpenRouter Decisions API (or native TypeSafe API)."""

from __future__ import annotations

import concurrent.futures
import json
import math
import os
import statistics
import time
import urllib.error
import urllib.request
from typing import Any

from demo.models import (
    AgentDecision,
    BoardMessage,
    RunTelemetry,
    SwarmAgent,
    format_board_source_text,
    redact_secrets,
)

OPENROUTER_DECISIONS_URL = "https://openrouter.ai/api/alpha/decisions"
TYPESAFE_SYSTEMONE_URL = "https://api.typesafe.ai/v1/systemone"
DEFAULT_OPENROUTER_MODEL = "typesafe/jev-1.14"
DEFAULT_TYPESAFE_MODEL = "jev-latest"
DEFAULT_JEV_THRESHOLD = 0.5
DEFAULT_JEV_CONCURRENCY = 8
# Documented OpenRouter / TypeSafe Jev input rate used ONLY if an endpoint omits usage.cost
JEV_INPUT_RATE_USD_PER_1M = 0.042


class JevConfigError(RuntimeError):
    """Raised when live Jev credentials or call-cap configuration checks fail."""


class JevAPIError(RuntimeError):
    """Raised on HTTP, network, or schema errors from the Jev API (keys always redacted)."""


def resolve_jev_credentials(
    *,
    api_key: str | None = None,
    endpoint: str | None = None,
    model: str | None = None,
    prefer_native: bool = False,
) -> tuple[str, str, str, str]:
    """Resolve (api_key, endpoint_url, model, provider_label) for live Jev calls.

    Supports OpenRouter (`OPENROUTER_API_KEY` -> `https://openrouter.ai/api/alpha/decisions`,
    model `typesafe/jev-1.14`) and optional native TypeSafe (`TYPESAFE_API_KEY` ->
    `https://api.typesafe.ai/v1/systemone`, model `jev-latest`). Never falls back to fixtures.
    """
    if api_key is not None:
        cleaned = api_key.strip()
        if not cleaned:
            raise JevConfigError(
                "Provided Jev API key is empty. Export OPENROUTER_API_KEY (or TYPESAFE_API_KEY) "
                "to run live Jev, or use --mode fixture for offline replay."
            )
        use_native = prefer_native or (
            endpoint is not None and "api.typesafe.ai" in endpoint.lower()
        )
        resolved_url = endpoint or (
            TYPESAFE_SYSTEMONE_URL if use_native else OPENROUTER_DECISIONS_URL
        )
        resolved_model = model or (
            DEFAULT_TYPESAFE_MODEL if use_native else DEFAULT_OPENROUTER_MODEL
        )
        provider_label = "TypeSafe" if use_native else "OpenRouter / TypeSafe"
        return cleaned, resolved_url, resolved_model, provider_label

    openrouter_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    typesafe_key = os.environ.get("TYPESAFE_API_KEY", "").strip()

    if prefer_native and typesafe_key:
        return (
            typesafe_key,
            endpoint or os.environ.get("TYPESAFE_API_URL", TYPESAFE_SYSTEMONE_URL),
            model or DEFAULT_TYPESAFE_MODEL,
            "TypeSafe",
        )
    if openrouter_key:
        return (
            openrouter_key,
            endpoint or os.environ.get("OPENROUTER_DECISIONS_URL", OPENROUTER_DECISIONS_URL),
            model or DEFAULT_OPENROUTER_MODEL,
            "OpenRouter / TypeSafe",
        )
    if typesafe_key:
        return (
            typesafe_key,
            endpoint or os.environ.get("TYPESAFE_API_URL", TYPESAFE_SYSTEMONE_URL),
            model or DEFAULT_TYPESAFE_MODEL,
            "TypeSafe",
        )

    raise JevConfigError(
        "OPENROUTER_API_KEY (or optional TYPESAFE_API_KEY) is missing or empty. "
        "Export OPENROUTER_API_KEY to run live Jev, or pass --live-providers lanius / --mode fixture."
    )


def agent_question_key(agent_id: str) -> str:
    """Deterministic safe question identifier for Jev `questions` maps."""
    return agent_id.replace("-", "_")


def build_jev_question_instruction(agent: SwarmAgent) -> str:
    """Convert an agent's board routing question into a single-message yes/no relevance instruction.

    Uses the exact same scope and phrasing as `agent.routing_question` (zero extra hints or gold
    labels) so `osp-gen1` and Jev are evaluated on identical task criteria.
    """
    q = agent.routing_question.strip()
    suffix = " Return all relevant messages, or nothing if none apply."
    if q.endswith(suffix):
        q = q[: -len(suffix)].strip()

    replacements = (
        ("Which board messages report ", "Does this board message report "),
        ("Which board messages announce ", "Does this board message announce "),
        ("Which board messages ", "Does this board message "),
    )
    for old, new in replacements:
        if q.startswith(old):
            q = new + q[len(old) :]
            break
    return q


def build_jev_questions_payload(agents: list[SwarmAgent]) -> dict[str, dict[str, str]]:
    """Build the 8-agent parallel `noul` questions object for a single board message call."""
    return {
        agent_question_key(agent.agent_id): {
            "type": "noul",
            "instructions": build_jev_question_instruction(agent),
        }
        for agent in agents
    }


def parse_jev_answer_score(raw_answer: Any) -> tuple[float, bool | None]:
    """Extract (probability, optional_explicit_bool) from one Jev `answers[key]` entry.

    Primary OpenRouter Decisions / TypeSafe `noul` schema:
        {"type": "noul", "noul": 0.91}
    Also supports fallback boolean or numeric shapes cleanly.
    """
    if isinstance(raw_answer, bool):
        return (1.0 if raw_answer else 0.0), raw_answer
    if isinstance(raw_answer, (int, float)):
        return float(raw_answer), None
    if isinstance(raw_answer, dict):
        explicit_bool: bool | None = None
        if isinstance(raw_answer.get("decision"), bool):
            explicit_bool = raw_answer["decision"]
        elif isinstance(raw_answer.get("answer"), bool):
            explicit_bool = raw_answer["answer"]

        for field_name in ("noul", "probability", "prob", "score", "value", "answer"):
            val = raw_answer.get(field_name)
            if isinstance(val, bool):
                return (1.0 if val else 0.0), val
            if isinstance(val, (int, float)):
                return float(val), explicit_bool

        if explicit_bool is not None:
            return (1.0 if explicit_bool else 0.0), explicit_bool

    raise JevAPIError(f"Unrecognized Jev answer payload shape: {raw_answer!r}")


def _post_jev_json(
    url: str,
    payload: dict[str, Any],
    api_key: str,
    timeout_s: float = 60.0,
) -> tuple[dict[str, Any], float]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url=url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "swarm-feed-filter/0.1.0",
        },
    )
    secrets_to_redact = (
        api_key,
        os.environ.get("OPENROUTER_API_KEY"),
        os.environ.get("TYPESAFE_API_KEY"),
        os.environ.get("LANIUS_API_KEY"),
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw_bytes = resp.read()
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            parsed = json.loads(raw_bytes.decode("utf-8"))
            if not isinstance(parsed, dict):
                raise JevAPIError(f"Expected JSON object from {url}, got {type(parsed).__name__}")
            return parsed, elapsed_ms
    except urllib.error.HTTPError as exc:
        err_body = ""
        try:
            err_body = exc.read().decode("utf-8", errors="replace")
        except Exception:
            err_body = ""
        msg = f"Jev API HTTP {exc.code} on {url}: {err_body[:400]}"
        raise JevAPIError(redact_secrets(msg, secrets_to_redact)) from None
    except urllib.error.URLError as exc:
        msg = f"Jev API network error on {url}: {exc.reason}"
        raise JevAPIError(redact_secrets(msg, secrets_to_redact)) from None
    except JevAPIError:
        raise
    except Exception as exc:
        msg = f"Jev API request failed on {url}: {exc}"
        raise JevAPIError(redact_secrets(msg, secrets_to_redact)) from None


def _compute_latency_stats(call_latencies_ms: list[float]) -> dict[str, float] | None:
    if not call_latencies_ms:
        return None
    ordered = sorted(call_latencies_ms)
    n = len(ordered)
    p95_idx = min(n - 1, max(0, math.ceil(0.95 * n) - 1))
    return {
        "avg": round(sum(ordered) / n, 2),
        "median": round(statistics.median(ordered), 2),
        "p95": round(ordered[p95_idx], 2),
        "min": round(ordered[0], 2),
        "max": round(ordered[-1], 2),
        "sum": round(sum(ordered), 2),
    }


def evaluate_jev_scores_to_decisions(
    messages: list[BoardMessage],
    agents: list[SwarmAgent],
    per_message_scores: dict[str, dict[str, float]],
    *,
    per_message_bools: dict[str, dict[str, bool | None]] | None = None,
    threshold: float = DEFAULT_JEV_THRESHOLD,
) -> list[AgentDecision]:
    """Convert per-message Jev `noul` scores into per-agent routing decisions.

    A message is routed to an agent if its `noul` probability is `>= threshold` (or if an explicit
    boolean decision is `True` when provided).
    """
    decisions: list[AgentDecision] = []
    for agent in agents:
        delivered: list[str] = []
        scores_for_agent: dict[str, float] = {}
        for msg in messages:
            msg_map = per_message_scores.get(msg.id, {})
            score = float(msg_map.get(agent.agent_id, 0.0))
            rounded = round(score, 4)
            scores_for_agent[msg.id] = rounded

            explicit_bool = (
                per_message_bools.get(msg.id, {}).get(agent.agent_id)
                if per_message_bools
                else None
            )
            routed = explicit_bool if explicit_bool is not None else (score >= threshold)
            if routed:
                delivered.append(msg.id)

        if delivered:
            confidence = max(scores_for_agent[mid] for mid in delivered)
            decisions.append(
                AgentDecision(
                    agent_id=agent.agent_id,
                    outcome_status="routed",
                    raw_status=f"noul>={threshold:g}",
                    delivered_message_ids=tuple(delivered),
                    confidence=round(confidence, 4),
                    message_scores=scores_for_agent,
                )
            )
        else:
            max_score = max(scores_for_agent.values(), default=0.0)
            decisions.append(
                AgentDecision(
                    agent_id=agent.agent_id,
                    outcome_status="no_relevant_updates",
                    raw_status=f"below_threshold<{threshold:g}",
                    delivered_message_ids=(),
                    confidence=round(1.0 - max_score, 4),
                    message_scores=scores_for_agent,
                )
            )
    return decisions


def run_jev_per_message(
    messages: list[BoardMessage],
    agents: list[SwarmAgent],
    *,
    api_key: str,
    endpoint: str = OPENROUTER_DECISIONS_URL,
    model: str = DEFAULT_OPENROUTER_MODEL,
    provider_label: str = "OpenRouter / TypeSafe",
    threshold: float = DEFAULT_JEV_THRESHOLD,
    max_calls: int = 60,
    concurrency: int = DEFAULT_JEV_CONCURRENCY,
    timeout_s: float = 60.0,
) -> tuple[list[AgentDecision], RunTelemetry, list[dict[str, Any]]]:
    """Evaluate every board message against all agents in parallel (1 call per message).

    Matches the asynchronous per-message "For You" classifier architecture: each of the N board
    messages triggers 1 Decisions API call with M `noul` relevance questions (here 48 calls x 8
    agents). Reports both per-call latency statistics (avg/median/p95/sum) and total wall time.
    """
    planned_calls = len(messages)
    if planned_calls > max_calls:
        raise JevConfigError(
            f"Planned live Jev API calls ({planned_calls}) exceed --max-jev-calls ({max_calls}). "
            f"Raise --max-jev-calls to at least {planned_calls}."
        )

    questions_payload = build_jev_questions_payload(agents)
    key_to_agent_id = {agent_question_key(a.agent_id): a.agent_id for a in agents}
    worker_count = max(1, min(concurrency, max(1, planned_calls)))

    def _classify_one(msg: BoardMessage) -> tuple[BoardMessage, dict[str, Any], float]:
        payload = {
            "model": model,
            "state": format_board_source_text(msg),
            "questions": questions_payload,
        }
        resp, elapsed_ms = _post_jev_json(endpoint, payload, api_key=api_key, timeout_s=timeout_s)
        return msg, resp, elapsed_ms

    wall_t0 = time.perf_counter()
    results_by_msg_id: dict[str, tuple[dict[str, Any], float]] = {}

    if worker_count == 1:
        for msg in messages:
            _, resp, elapsed_ms = _classify_one(msg)
            results_by_msg_id[msg.id] = (resp, elapsed_ms)
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=worker_count) as pool:
            future_map = {pool.submit(_classify_one, msg): msg for msg in messages}
            for future in concurrent.futures.as_completed(future_map):
                msg, resp, elapsed_ms = future.result()
                results_by_msg_id[msg.id] = (resp, elapsed_ms)

    wall_ms = (time.perf_counter() - wall_t0) * 1000.0

    per_message_scores: dict[str, dict[str, float]] = {}
    per_message_bools: dict[str, dict[str, bool | None]] = {}
    raw_responses: list[dict[str, Any]] = []
    request_ids: list[str] = []
    call_latencies_ms: list[float] = []
    total_input_tokens = 0
    has_input_tokens = False
    total_output_tokens = 0
    has_output_tokens = False
    total_api_cost_usd = 0.0
    api_cost_count = 0
    detected_model = model
    detected_provider = provider_label

    for msg in messages:
        resp, elapsed_ms = results_by_msg_id[msg.id]
        raw_responses.append(resp)
        call_latencies_ms.append(elapsed_ms)

        if resp.get("id"):
            request_ids.append(str(resp["id"]))
        elif resp.get("request_id"):
            request_ids.append(str(resp["request_id"]))
        if resp.get("model"):
            detected_model = str(resp["model"])
        if resp.get("provider") and provider_label == "OpenRouter / TypeSafe":
            detected_provider = f"OpenRouter / {resp['provider']}"

        usage = resp.get("usage") if isinstance(resp.get("usage"), dict) else {}
        if isinstance(usage.get("input_tokens"), int):
            total_input_tokens += usage["input_tokens"]
            has_input_tokens = True
        elif isinstance(usage.get("prompt_tokens"), int):
            total_input_tokens += usage["prompt_tokens"]
            has_input_tokens = True
        if isinstance(usage.get("output_tokens"), int):
            total_output_tokens += usage["output_tokens"]
            has_output_tokens = True
        elif isinstance(usage.get("completion_tokens"), int):
            total_output_tokens += usage["completion_tokens"]
            has_output_tokens = True
        if isinstance(usage.get("cost"), (int, float)):
            total_api_cost_usd += float(usage["cost"])
            api_cost_count += 1

        answers = resp.get("answers")
        if not isinstance(answers, dict):
            raise JevAPIError(
                f"Unexpected Jev response for {msg.id}: missing 'answers' dict"
            )

        msg_scores: dict[str, float] = {}
        msg_bools: dict[str, bool | None] = {}
        for q_key, agent_id in key_to_agent_id.items():
            raw_ans = answers.get(q_key)
            if raw_ans is None and agent_id in answers:
                raw_ans = answers[agent_id]
            if raw_ans is None:
                raise JevAPIError(
                    f"Jev response for {msg.id} missing answer for {q_key!r}"
                )
            prob, explicit_bool = parse_jev_answer_score(raw_ans)
            msg_scores[agent_id] = prob
            msg_bools[agent_id] = explicit_bool

        per_message_scores[msg.id] = msg_scores
        per_message_bools[msg.id] = msg_bools

    decisions = evaluate_jev_scores_to_decisions(
        messages,
        agents,
        per_message_scores,
        per_message_bools=per_message_bools,
        threshold=threshold,
    )

    if api_cost_count == len(messages) and len(messages) > 0:
        cost_usd: float | None = round(total_api_cost_usd, 9)
        cost_source: str | None = "api_reported"
    elif has_input_tokens:
        cost_usd = round(total_input_tokens * (JEV_INPUT_RATE_USD_PER_1M / 1_000_000.0), 9)
        cost_source = f"rate_computed (${JEV_INPUT_RATE_USD_PER_1M}/1M input tokens)"
    else:
        cost_usd = None
        cost_source = None

    latency_stats = _compute_latency_stats(call_latencies_ms)
    endpoint_path = (
        "/api/alpha/decisions"
        if "/api/alpha/decisions" in endpoint
        else ("/v1/systemone" if "/v1/systemone" in endpoint else endpoint)
    )

    telemetry = RunTelemetry(
        api_calls=len(messages),
        endpoint=endpoint_path,
        model=detected_model,
        provider=detected_provider,
        request_ids=tuple(request_ids),
        input_tokens=total_input_tokens if has_input_tokens else None,
        output_tokens=total_output_tokens if has_output_tokens else None,
        amount_nano_usd=int(round(cost_usd * 1e9)) if cost_usd is not None else None,
        cost_usd=cost_usd,
        cost_source=cost_source,
        price_version=(
            "openrouter-decisions-reported"
            if cost_source == "api_reported"
            else "jev-1.14-input-0.042-per-1m"
        ),
        provider_latency_ms=latency_stats["sum"] if latency_stats else None,
        end_to_end_ms=round(wall_ms, 2),
        per_call_latency_ms=latency_stats,
        routing_threshold=threshold,
        concurrency=worker_count,
        live_run=True,
    )
    return decisions, telemetry, raw_responses
