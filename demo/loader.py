"""Fixture loading for the synthetic swarm message board, agents, gold labels, and offline replay."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from demo.models import BoardMessage, GoldLabel, SwarmAgent


def default_fixtures_dir() -> Path:
    """Locate the repository `fixtures/` directory across editable, wheel, and source runs."""
    candidates = [
        Path(__file__).resolve().parent.parent / "fixtures",
        Path.cwd() / "fixtures",
        Path(__file__).resolve().parent / "fixtures",
    ]
    for path in candidates:
        if (path / "board_messages.json").is_file():
            return path
    return candidates[0]


def load_board(fixtures_dir: Path | None = None) -> tuple[dict[str, Any], list[BoardMessage]]:
    root = fixtures_dir or default_fixtures_dir()
    raw = json.loads((root / "board_messages.json").read_text(encoding="utf-8"))
    messages = [
        BoardMessage(
            id=str(item["id"]),
            seq=int(item["seq"]),
            author=str(item["author"]),
            channel=str(item["channel"]),
            timestamp=str(item["timestamp"]),
            mentions=tuple(str(m) for m in item.get("mentions", [])),
            text=str(item["text"]),
        )
        for item in raw["messages"]
    ]
    meta = {
        "board_id": raw["board_id"],
        "version": raw["version"],
        "license": raw.get("license", "CC0-1.0"),
        "description": raw.get("description", ""),
        "message_count": len(messages),
    }
    return meta, messages


def load_agents(fixtures_dir: Path | None = None) -> tuple[dict[str, Any], list[SwarmAgent]]:
    root = fixtures_dir or default_fixtures_dir()
    raw = json.loads((root / "agents.json").read_text(encoding="utf-8"))
    agents = [
        SwarmAgent(
            agent_id=str(item["agent_id"]),
            display_name=str(item["display_name"]),
            team=str(item["team"]),
            owned_files=tuple(str(p) for p in item.get("owned_files", [])),
            task=str(item["task"]),
            routing_question=str(item["routing_question"]),
        )
        for item in raw["agents"]
    ]
    meta = {
        "roster_id": raw["roster_id"],
        "version": raw["version"],
        "license": raw.get("license", "CC0-1.0"),
        "agent_count": len(agents),
    }
    return meta, agents


def load_gold_labels(fixtures_dir: Path | None = None) -> dict[str, GoldLabel]:
    root = fixtures_dir or default_fixtures_dir()
    raw = json.loads((root / "gold_labels.json").read_text(encoding="utf-8"))
    labels: dict[str, GoldLabel] = {}
    for agent_id, item in raw["labels"].items():
        labels[agent_id] = GoldLabel(
            agent_id=agent_id,
            relevant_message_ids=tuple(str(x) for x in item.get("relevant_message_ids", [])),
            decoy_message_ids=tuple(str(x) for x in item.get("decoy_message_ids", [])),
            expect_quiet=bool(item.get("expect_quiet", False)),
            rationale=str(item.get("rationale", "")),
        )
    return labels


def load_fixture_replay(fixtures_dir: Path | None = None) -> dict[str, Any]:
    root = fixtures_dir or default_fixtures_dir()
    return json.loads((root / "fixture_replay.json").read_text(encoding="utf-8"))
