"""Local deterministic baselines for swarm message board routing."""

from __future__ import annotations

import re
from typing import Iterable

from demo.models import AgentDecision, BoardMessage, SwarmAgent, VerifiedSpan, format_board_source_text

WORD_RE = re.compile(r"[a-zA-Z][a-zA-Z0-9_-]{1,}")

STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "has",
        "have",
        "how",
        "in",
        "into",
        "is",
        "it",
        "of",
        "on",
        "or",
        "that",
        "the",
        "their",
        "this",
        "to",
        "under",
        "with",
        # Common path / task boilerplate words
        "src",
        "app",
        "py",
        "tsx",
        "ts",
        "js",
        "md",
        "sql",
        "db",
        "web",
        "assets",
        "all",
        "new",
        "implement",
        "maintain",
        "author",
        "update",
        "updated",
        "updating",
        "write",
        "export",
        "compile",
        "consuming",
        "explaining",
        "handling",
        "enable",
        "invite",
        "changes",
        "change",
        "notes",
        "customer",
        "facing",
        "public",
        "internal",
        "user",
        "self",
        "serve",
        "full",
        "text",
        "store",
        "table",
        "reporting",
        "formatting",
        "display",
        "component",
        "teammates",
        "verification",
        "lookups",
        "pipeline",
    }
)


def normalize_token(word: str) -> str:
    """Simple deterministic stem/plural normalization for lexical matching."""
    w = word.lower().strip("_-")
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and w.endswith("ing"):
        return w[:-3]
    if len(w) > 4 and w.endswith("es") and not w.endswith(("ses", "ces")):
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def tokenize_terms(text: str) -> set[str]:
    terms: set[str] = set()
    for chunk in re.split(r"[^a-zA-Z0-9]+", text.lower()):
        if len(chunk) < 3:
            continue
        if chunk in STOPWORDS:
            continue
        norm = normalize_token(chunk)
        if len(norm) >= 3 and norm not in STOPWORDS:
            terms.add(norm)
    return terms


def extract_agent_keywords(agent: SwarmAgent) -> set[str]:
    """Derive lexical filter keywords strictly from the agent's task and owned files."""
    combined = " ".join([agent.task, *agent.owned_files])
    return tokenize_terms(combined)


def _message_full_span(msg: BoardMessage) -> VerifiedSpan:
    source_text = format_board_source_text(msg)
    return VerifiedSpan(
        source_id=msg.id,
        start=0,
        end=len(source_text),
        text=source_text,
        score=None,
        valid=True,
        error=None,
    )


def run_mentions_only(
    messages: list[BoardMessage],
    agents: list[SwarmAgent],
) -> list[AgentDecision]:
    """Baseline 1: Deliver only posts that explicitly @mention the agent or @all."""
    decisions: list[AgentDecision] = []
    for agent in agents:
        target = f"@{agent.agent_id}".lower()
        routed_ids: list[str] = []
        spans: list[VerifiedSpan] = []
        for msg in messages:
            mention_set = {m.lower() for m in msg.mentions}
            if target in mention_set or "@all" in mention_set or target in msg.text.lower():
                routed_ids.append(msg.id)
                spans.append(_message_full_span(msg))
        decisions.append(
            AgentDecision(
                agent_id=agent.agent_id,
                outcome_status="routed" if routed_ids else "no_relevant_updates",
                raw_status="answered" if routed_ids else "empty",
                delivered_message_ids=tuple(routed_ids),
                spans=tuple(spans),
            )
        )
    return decisions


def run_broadcast_all(
    messages: list[BoardMessage],
    agents: list[SwarmAgent],
) -> list[AgentDecision]:
    """Baseline 2: Broadcast every board message to every agent (0% noise dropped)."""
    all_ids = tuple(msg.id for msg in messages)
    all_spans = tuple(_message_full_span(msg) for msg in messages)
    return [
        AgentDecision(
            agent_id=agent.agent_id,
            outcome_status="routed" if all_ids else "no_relevant_updates",
            raw_status="answered" if all_ids else "empty",
            delivered_message_ids=all_ids,
            spans=all_spans,
        )
        for agent in agents
    ]


def filter_messages_by_keywords(
    messages: Iterable[BoardMessage],
    keywords: set[str],
) -> tuple[list[str], dict[str, list[str]], list[VerifiedSpan]]:
    """Match board messages sharing at least one normalized keyword with `keywords`."""
    routed_ids: list[str] = []
    matched_kw_map: dict[str, list[str]] = {}
    spans: list[VerifiedSpan] = []

    for msg in messages:
        msg_terms = tokenize_terms(f"{msg.channel} {msg.text}")
        overlap = sorted(keywords & msg_terms)
        if overlap:
            routed_ids.append(msg.id)
            matched_kw_map[msg.id] = overlap
            spans.append(_message_full_span(msg))

    return routed_ids, matched_kw_map, spans


def run_keyword_filter(
    messages: list[BoardMessage],
    agents: list[SwarmAgent],
) -> list[AgentDecision]:
    """Baseline 3: Local keyword filter matching task/file terms against board posts."""
    decisions: list[AgentDecision] = []
    for agent in agents:
        keywords = extract_agent_keywords(agent)
        routed_ids, matched_kw_map, spans = filter_messages_by_keywords(messages, keywords)
        decisions.append(
            AgentDecision(
                agent_id=agent.agent_id,
                outcome_status="routed" if routed_ids else "no_relevant_updates",
                raw_status="answered" if routed_ids else "empty",
                delivered_message_ids=tuple(routed_ids),
                spans=tuple(spans),
                matched_keywords=matched_kw_map,
            )
        )
    return decisions
