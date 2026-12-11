"""Client-side span verification and Lanius status-to-routing normalization."""

from __future__ import annotations

from typing import Any

from demo.models import AgentDecision, BoardMessage, VerifiedSpan, format_board_source_text

ABSTENTION_STATUSES = frozenset({"empty", "insufficient"})
ANSWER_STATUSES = frozenset({"answered", "partial"})


def verify_span(
    raw_span: dict[str, Any],
    source_texts: dict[str, str],
) -> VerifiedSpan:
    """Verify a single returned span against exact Python Unicode code-point offsets."""
    source_id = str(raw_span.get("source_id", ""))
    raw_start = raw_span.get("start")
    raw_end = raw_span.get("end")
    text = str(raw_span.get("text", ""))
    score_val = raw_span.get("score")
    score = float(score_val) if isinstance(score_val, (int, float)) else None

    if source_id not in source_texts:
        return VerifiedSpan(
            source_id=source_id,
            start=int(raw_start) if isinstance(raw_start, int) else -1,
            end=int(raw_end) if isinstance(raw_end, int) else -1,
            text=text,
            score=score,
            valid=False,
            error=f"Unknown source_id: {source_id!r}",
        )

    if not isinstance(raw_start, int) or not isinstance(raw_end, int):
        return VerifiedSpan(
            source_id=source_id,
            start=-1,
            end=-1,
            text=text,
            score=score,
            valid=False,
            error="Non-integer start/end offsets",
        )

    source_text = source_texts[source_id]
    if not (0 <= raw_start < raw_end <= len(source_text)):
        return VerifiedSpan(
            source_id=source_id,
            start=raw_start,
            end=raw_end,
            text=text,
            score=score,
            valid=False,
            error=f"Offsets [{raw_start}:{raw_end}] out of range (len={len(source_text)})",
        )

    actual = source_text[raw_start:raw_end]
    if actual != text:
        return VerifiedSpan(
            source_id=source_id,
            start=raw_start,
            end=raw_end,
            text=text,
            score=score,
            valid=False,
            error="Span text mismatch against exact source slice",
        )

    return VerifiedSpan(
        source_id=source_id,
        start=raw_start,
        end=raw_end,
        text=text,
        score=score,
        valid=True,
        error=None,
    )


def parse_lanius_result_to_decision(
    agent_id: str,
    raw_result: dict[str, Any],
    messages: list[BoardMessage],
) -> AgentDecision:
    """Convert one Lanius extract result into a verified AgentDecision.

    Contract rules:
    - status in ("empty", "insufficient") -> outcome_status = "no_relevant_updates"
      (abstention, even if a trailing low-confidence span is present; 0 messages delivered).
    - status == "error" -> outcome_status = "error".
    - status in ("answered", "partial") with 0 valid spans -> outcome_status = "error".
    - Otherwise -> outcome_status = "routed", delivering unique verified source_ids in board order.
    """
    source_texts = {msg.id: format_board_source_text(msg) for msg in messages}
    msg_order = {msg.id: msg.seq for msg in messages}

    raw_status = str(raw_result.get("status", "error")).strip().lower()
    confidence_val = raw_result.get("confidence")
    confidence = float(confidence_val) if isinstance(confidence_val, (int, float)) else None
    uncertain_val = raw_result.get("uncertain")
    uncertain = bool(uncertain_val) if isinstance(uncertain_val, bool) else None

    if raw_status == "error":
        return AgentDecision(
            agent_id=agent_id,
            outcome_status="error",
            raw_status=raw_status,
            delivered_message_ids=(),
            spans=(),
            confidence=confidence,
            uncertain=uncertain,
            error_message=str(raw_result.get("error") or "Provider returned status=error"),
        )

    if raw_status in ABSTENTION_STATUSES:
        # Clean abstention: ignore any trailing low-confidence spans and leave agent undisturbed.
        return AgentDecision(
            agent_id=agent_id,
            outcome_status="no_relevant_updates",
            raw_status=raw_status,
            delivered_message_ids=(),
            spans=(),
            confidence=confidence,
            uncertain=uncertain,
            error_message=None,
        )

    # Verify primary `spans` (used for routing) and optional `evidence` spans separately.
    raw_spans = raw_result.get("spans")
    verified_spans = tuple(
        verify_span(sp, source_texts)
        for sp in (raw_spans if isinstance(raw_spans, list) else [])
        if isinstance(sp, dict)
    )
    raw_evidence = raw_result.get("evidence")
    verified_evidence = tuple(
        verify_span(sp, source_texts)
        for sp in (raw_evidence if isinstance(raw_evidence, list) else [])
        if isinstance(sp, dict)
    )

    valid_spans = [sp for sp in verified_spans if sp.valid]

    if raw_status in ANSWER_STATUSES and len(valid_spans) == 0:
        return AgentDecision(
            agent_id=agent_id,
            outcome_status="error",
            raw_status=raw_status,
            delivered_message_ids=(),
            spans=verified_spans,
            evidence_spans=verified_evidence,
            confidence=confidence,
            uncertain=uncertain,
            error_message="Provider returned answered/partial with zero valid spans",
        )

    if raw_status not in ANSWER_STATUSES:
        return AgentDecision(
            agent_id=agent_id,
            outcome_status="error",
            raw_status=raw_status,
            delivered_message_ids=(),
            spans=verified_spans,
            evidence_spans=verified_evidence,
            confidence=confidence,
            uncertain=uncertain,
            error_message=f"Unexpected provider status: {raw_status!r}",
        )

    routed_ids = tuple(
        sorted({sp.source_id for sp in valid_spans}, key=lambda mid: msg_order.get(mid, 10**9))
    )
    return AgentDecision(
        agent_id=agent_id,
        outcome_status="routed",
        raw_status=raw_status,
        delivered_message_ids=routed_ids,
        spans=verified_spans,
        evidence_spans=verified_evidence,
        confidence=confidence,
        uncertain=uncertain,
        error_message=None,
    )
