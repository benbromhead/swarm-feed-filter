"""Stdlib-only HTTP client for Lanius osp-gen1 (/v1/extract_batch and /v1/extract)."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
import uuid
from typing import Any

from demo.models import (
    AgentDecision,
    BoardMessage,
    RunTelemetry,
    SwarmAgent,
    build_lanius_sources,
    redact_secrets,
)
from demo.verifier import parse_lanius_result_to_decision

DEFAULT_API_BASE = "https://api.lanius.ai"
DEFAULT_MODEL = "osp-gen1"


class LaniusConfigError(RuntimeError):
    """Raised when live mode configuration (e.g. LANIUS_API_KEY) or call caps fail."""


class LaniusAPIError(RuntimeError):
    """Raised on HTTP or network errors from the Lanius API (API key always redacted)."""


def require_api_key(api_key: str | None = None) -> str:
    key = api_key if api_key is not None else os.environ.get("LANIUS_API_KEY", "")
    key = key.strip()
    if not key:
        raise LaniusConfigError(
            "LANIUS_API_KEY is missing or empty. Export LANIUS_API_KEY to run --mode live, "
            "or run --mode fixture for the offline deterministic replay."
        )
    return key


def _post_json(
    url: str,
    payload: dict[str, Any],
    api_key: str,
    timeout_s: float = 120.0,
) -> tuple[dict[str, Any], float]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    nonce = f"swarm-feed-{uuid.uuid4().hex}"
    req = urllib.request.Request(
        url=url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Idempotency-Key": nonce,
            "User-Agent": "swarm-feed-filter/0.1.0",
        },
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw_bytes = resp.read()
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            parsed = json.loads(raw_bytes.decode("utf-8"))
            return parsed, elapsed_ms
    except urllib.error.HTTPError as exc:
        err_body = ""
        try:
            err_body = exc.read().decode("utf-8", errors="replace")
        except Exception:
            err_body = ""
        msg = f"Lanius API HTTP {exc.code} on {url}: {err_body[:400]}"
        raise LaniusAPIError(
            redact_secrets(
                msg,
                (
                    api_key,
                    os.environ.get("LANIUS_API_KEY"),
                    os.environ.get("OPENROUTER_API_KEY"),
                    os.environ.get("TYPESAFE_API_KEY"),
                ),
            )
        ) from None
    except urllib.error.URLError as exc:
        msg = f"Lanius API network error on {url}: {exc.reason}"
        raise LaniusAPIError(
            redact_secrets(
                msg,
                (
                    api_key,
                    os.environ.get("LANIUS_API_KEY"),
                    os.environ.get("OPENROUTER_API_KEY"),
                    os.environ.get("TYPESAFE_API_KEY"),
                ),
            )
        ) from None
    except Exception as exc:
        msg = f"Lanius API request failed on {url}: {exc}"
        raise LaniusAPIError(
            redact_secrets(
                msg,
                (
                    api_key,
                    os.environ.get("LANIUS_API_KEY"),
                    os.environ.get("OPENROUTER_API_KEY"),
                    os.environ.get("TYPESAFE_API_KEY"),
                ),
            )
        ) from None


def _extract_provider_latency_ms(obj: dict[str, Any]) -> float | None:
    diag = obj.get("diagnostics")
    if isinstance(diag, dict):
        val = diag.get("latency_ms")
        if isinstance(val, (int, float)):
            return float(val)
    # Batch response may put diagnostics at top level or per-result
    results = obj.get("results")
    if isinstance(results, list):
        latencies = [
            float(r["diagnostics"]["latency_ms"])
            for r in results
            if isinstance(r, dict)
            and isinstance(r.get("diagnostics"), dict)
            and isinstance(r["diagnostics"].get("latency_ms"), (int, float))
        ]
        if latencies:
            return round(sum(latencies), 2)
    return None


def run_lanius_batch(
    messages: list[BoardMessage],
    agents: list[SwarmAgent],
    *,
    api_key: str,
    api_base: str = DEFAULT_API_BASE,
    model: str = DEFAULT_MODEL,
    effort: str = "auto",
    timeout_s: float = 120.0,
) -> tuple[list[AgentDecision], RunTelemetry, dict[str, Any]]:
    """Send the shared board ONCE via POST /v1/extract_batch for all agents."""
    url = f"{api_base.rstrip('/')}/v1/extract_batch"
    payload = {
        "model": model,
        "effort": effort,
        "return_evidence": True,
        "sources": build_lanius_sources(messages),
        "questions": [agent.routing_question for agent in agents],
    }
    resp, e2e_ms = _post_json(url, payload, api_key=api_key, timeout_s=timeout_s)

    raw_results = resp.get("results")
    if not isinstance(raw_results, list) or len(raw_results) != len(agents):
        raise LaniusAPIError(
            f"Unexpected /v1/extract_batch response: expected {len(agents)} results, "
            f"got {len(raw_results) if isinstance(raw_results, list) else type(raw_results).__name__}"
        )

    decisions = [
        parse_lanius_result_to_decision(agent.agent_id, raw_res, messages)
        for agent, raw_res in zip(agents, raw_results)
    ]

    billing = resp.get("billing") if isinstance(resp.get("billing"), dict) else {}
    input_tokens = billing.get("input_tokens")
    amount_nano_usd = billing.get("amount_nano_usd")
    cost_usd = (amount_nano_usd / 1e9) if isinstance(amount_nano_usd, (int, float)) else None

    telemetry = RunTelemetry(
        api_calls=1,
        endpoint="/v1/extract_batch",
        model=str(resp.get("model") or model),
        provider="Lanius",
        lane=str(resp.get("lane")) if resp.get("lane") is not None else None,
        request_ids=(str(resp.get("request_id")),) if resp.get("request_id") else (),
        input_tokens=int(input_tokens) if isinstance(input_tokens, int) else None,
        amount_nano_usd=int(amount_nano_usd) if isinstance(amount_nano_usd, int) else None,
        cost_usd=cost_usd,
        cost_source="api_reported" if cost_usd is not None else None,
        price_version=str(billing.get("price_version")) if billing.get("price_version") else None,
        provider_latency_ms=_extract_provider_latency_ms(resp),
        end_to_end_ms=round(e2e_ms, 2),
        live_run=True,
    )
    return decisions, telemetry, resp


def run_lanius_sequential(
    messages: list[BoardMessage],
    agents: list[SwarmAgent],
    *,
    api_key: str,
    api_base: str = DEFAULT_API_BASE,
    model: str = DEFAULT_MODEL,
    effort: str = "auto",
    timeout_s: float = 120.0,
) -> tuple[list[AgentDecision], RunTelemetry, list[dict[str, Any]]]:
    """Send the shared board once per agent via N separate POST /v1/extract calls."""
    url = f"{api_base.rstrip('/')}/v1/extract"
    sources = build_lanius_sources(messages)

    decisions: list[AgentDecision] = []
    raw_responses: list[dict[str, Any]] = []
    request_ids: list[str] = []
    total_tokens = 0
    has_tokens = False
    total_nano_usd = 0
    has_cost = False
    total_provider_ms = 0.0
    has_provider_ms = False
    total_e2e_ms = 0.0
    detected_model = model
    detected_lane: str | None = None
    price_version: str | None = None

    for agent in agents:
        payload = {
            "model": model,
            "effort": effort,
            "return_evidence": True,
            "sources": sources,
            "question": agent.routing_question,
        }
        resp, e2e_ms = _post_json(url, payload, api_key=api_key, timeout_s=timeout_s)
        raw_responses.append(resp)
        total_e2e_ms += e2e_ms

        if resp.get("request_id"):
            request_ids.append(str(resp["request_id"]))
        if resp.get("model"):
            detected_model = str(resp["model"])
        if resp.get("lane"):
            detected_lane = str(resp["lane"])

        billing = resp.get("billing") if isinstance(resp.get("billing"), dict) else {}
        if isinstance(billing.get("input_tokens"), int):
            total_tokens += billing["input_tokens"]
            has_tokens = True
        if isinstance(billing.get("amount_nano_usd"), int):
            total_nano_usd += billing["amount_nano_usd"]
            has_cost = True
        if billing.get("price_version"):
            price_version = str(billing["price_version"])

        prov_ms = _extract_provider_latency_ms(resp)
        if prov_ms is not None:
            total_provider_ms += prov_ms
            has_provider_ms = True

        decisions.append(parse_lanius_result_to_decision(agent.agent_id, resp, messages))

    telemetry = RunTelemetry(
        api_calls=len(agents),
        endpoint="/v1/extract",
        model=detected_model,
        provider="Lanius",
        lane=detected_lane,
        request_ids=tuple(request_ids),
        input_tokens=total_tokens if has_tokens else None,
        amount_nano_usd=total_nano_usd if has_cost else None,
        cost_usd=(total_nano_usd / 1e9) if has_cost else None,
        cost_source="api_reported" if has_cost else None,
        price_version=price_version,
        provider_latency_ms=round(total_provider_ms, 2) if has_provider_ms else None,
        end_to_end_ms=round(total_e2e_ms, 2),
        live_run=True,
    )
    return decisions, telemetry, raw_responses
