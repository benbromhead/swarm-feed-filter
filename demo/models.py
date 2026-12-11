"""Core data models and deterministic source formatting helpers."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Iterable


@dataclass(frozen=True)
class BoardMessage:
    id: str
    seq: int
    author: str
    channel: str
    timestamp: str
    mentions: tuple[str, ...]
    text: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "seq": self.seq,
            "author": self.author,
            "channel": self.channel,
            "timestamp": self.timestamp,
            "mentions": list(self.mentions),
            "text": self.text,
        }


@dataclass(frozen=True)
class SwarmAgent:
    agent_id: str
    display_name: str
    team: str
    owned_files: tuple[str, ...]
    task: str
    routing_question: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "display_name": self.display_name,
            "team": self.team,
            "owned_files": list(self.owned_files),
            "task": self.task,
            "routing_question": self.routing_question,
        }


@dataclass(frozen=True)
class GoldLabel:
    agent_id: str
    relevant_message_ids: tuple[str, ...]
    decoy_message_ids: tuple[str, ...]
    expect_quiet: bool
    rationale: str


@dataclass(frozen=True)
class VerifiedSpan:
    source_id: str
    start: int
    end: int
    text: str
    score: float | None = None
    valid: bool = True
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class AgentDecision:
    agent_id: str
    outcome_status: str  # "routed" | "no_relevant_updates" | "error"
    raw_status: str
    delivered_message_ids: tuple[str, ...]
    spans: tuple[VerifiedSpan, ...] = field(default_factory=tuple)
    evidence_spans: tuple[VerifiedSpan, ...] = field(default_factory=tuple)
    confidence: float | None = None
    uncertain: bool | None = None
    error_message: str | None = None
    matched_keywords: dict[str, list[str]] = field(default_factory=dict)
    message_scores: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "outcome_status": self.outcome_status,
            "raw_status": self.raw_status,
            "delivered_message_ids": list(self.delivered_message_ids),
            "spans": [s.to_dict() for s in self.spans],
            "evidence_spans": [s.to_dict() for s in self.evidence_spans],
            "confidence": self.confidence,
            "uncertain": self.uncertain,
            "error_message": self.error_message,
            "matched_keywords": self.matched_keywords,
            "message_scores": self.message_scores,
        }


@dataclass(frozen=True)
class RunTelemetry:
    api_calls: int = 0
    endpoint: str | None = None
    model: str | None = None
    provider: str | None = None
    lane: str | None = None
    request_ids: tuple[str, ...] = field(default_factory=tuple)
    input_tokens: int | None = None
    output_tokens: int | None = None
    amount_nano_usd: int | None = None
    cost_usd: float | None = None
    cost_source: str | None = None
    price_version: str | None = None
    provider_latency_ms: float | None = None
    end_to_end_ms: float | None = None
    per_call_latency_ms: dict[str, float] | None = None
    routing_threshold: float | None = None
    concurrency: int | None = None
    live_run: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "api_calls": self.api_calls,
            "endpoint": self.endpoint,
            "model": self.model,
            "provider": self.provider,
            "lane": self.lane,
            "request_ids": list(self.request_ids),
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "amount_nano_usd": self.amount_nano_usd,
            "cost_usd": self.cost_usd,
            "cost_source": self.cost_source,
            "price_version": self.price_version,
            "provider_latency_ms": self.provider_latency_ms,
            "end_to_end_ms": self.end_to_end_ms,
            "per_call_latency_ms": self.per_call_latency_ms,
            "routing_threshold": self.routing_threshold,
            "concurrency": self.concurrency,
            "live_run": self.live_run,
        }


def format_board_source_text(msg: BoardMessage) -> str:
    """Deterministic source text representation sent to osp-gen1 and verified locally."""
    return f"[#{msg.seq} {msg.channel} @{msg.author}] {msg.text}"


def build_lanius_sources(messages: list[BoardMessage]) -> list[dict[str, str]]:
    """Build the ordered `sources` payload for /v1/extract or /v1/extract_batch."""
    return [
        {
            "source_id": msg.id,
            "name": f"#{msg.seq} {msg.channel} @{msg.author} ({msg.timestamp})",
            "text": format_board_source_text(msg),
        }
        for msg in messages
    ]


def redact_secret(text: str, secret: str | None) -> str:
    """Redact any occurrence of an API key from logs or error messages."""
    if not secret:
        return text
    cleaned = secret.strip()
    if not cleaned:
        return text
    return text.replace(cleaned, "[REDACTED]")


def redact_secrets(text: str, secrets: Iterable[str | None]) -> str:
    """Redact every provided API key from logs or error messages."""
    redacted = text
    for secret in secrets:
        redacted = redact_secret(redacted, secret)
    return redacted
