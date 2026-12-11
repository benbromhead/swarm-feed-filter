# Fixture Data License and Provenance

## License (CC0 1.0 Universal)

All original synthetic fixture files under `fixtures/` and captured example outputs under `examples/` are dedicated to the public domain under the **CC0 1.0 Universal (CC0 1.0) Public Domain Dedication** (`https://creativecommons.org/publicdomain/zero/1.0/`).

To the extent possible under law, the author has waived all copyright and related or neighboring rights to the synthetic message board posts, worker manifests, gold labels, and replay artifacts in this repository.

## Provenance

- `fixtures/board_messages.json`: Original fictional 48-message engineering swarm board (`northstar-swarm-board-v1`) for a fictional SaaS platform ("Northstar Commerce"). Authored specifically for this repository; contains no customer data, proprietary code, or personal information.
- `fixtures/agents.json`: Original clean input manifest of 8 specialist worker agents (`northstar-swarm-workers-v1`) with owned files, task descriptions, and routing questions (strictly separated from ground-truth labels).
- `fixtures/gold_labels.json`: Original hand-labelled ground truth mapping each worker to its expected relevant board messages, decoy trap messages, and quiet-worker expectations.
- `fixtures/fixture_replay.json`: Original synthetic deterministic replay fixture for offline execution (`live_run: false`).
- `examples/fixture_replay_output.txt` and `examples/fixture_replay_report.json`: Captured offline output from `python -m demo swarm-feed --mode fixture` (synthetic fixture replay — live API not run).
- `examples/live_osp_gen1_output.txt` and `examples/live_osp_gen1_report.json`: Captured output from running `python -m demo swarm-feed --mode live --compare-sequential --max-calls 15` against live Lanius `osp-gen1` on 2026-12-11 (contains zero API keys or local filesystem paths).

No third-party datasets or external copyrighted documents are bundled in this repository.
