# swarm-feed-filter

**Live interactive demo:** [https://benbromhead.github.io/swarm-feed-filter/](https://benbromhead.github.io/swarm-feed-filter/)

Give every worker in a multi-agent swarm a personalized **"For You" feed** over a shared engineering message board—comparing **5 routing approaches** head-to-head, including live [`osp-gen1`](https://api.lanius.ai/docs) (1 shared-board batch call) and live **Jev** (`typesafe/jev-1.14` via OpenRouter Decisions API, 48 per-message calls).

Inspired by the public discussion on scaling multi-agent swarms past 100+ agents with personalized feeds instead of pull-only mentions or broadcast-all dumps ([original post on X](https://x.com/IshaanGoyal05/status/2130821580427243916)).

## What this demo is testing

When dozens of specialist agents share one engineering message board, **Mentions only** misses critical cross-team changes whenever another team forgets to `@mention` every affected worker, while **Broadcast all posts** dumps the entire board into every agent's prompt—flooding context windows and breaking KV-cache reuse. Even a **Local keyword filter** gets tripped up by overlapping engineering buzzwords (`timeout`, `retry`, `token`, `schema`, `search`, `SVG`, `icons`) and wakes workers that had no real updates.

This repo benchmarks **5 approaches** on an original 48-message engineering swarm board (`fixtures/board_messages.json`) across 8 specialist workers (`fixtures/agents.json`), including **2 quiet workers** (`docs-faq-worker` and `mobile-icons-worker`) that should receive zero messages:

1. **Mentions only** (`@name` pull)
2. **Broadcast all posts** (full board dump)
3. **Local keyword filter** (task & owned-file keyword matching)
4. **Jev per-message classifier** (`typesafe/jev-1.14`, 48 per-message calls, whole-message routing)
5. **`osp-gen1` shared-board batch feed** (`osp-gen1`, 1 shared batch call, exact verbatim quote extraction)

## How `osp-gen1` and Jev are used

Both models receive the **exact same 48 formatted board messages** and the **exact same 8 worker task criteria** from `fixtures/agents.json` (zero gold-label hints):

- **`osp-gen1` shared-board batch feed (`POST /v1/extract_batch`, 1 call):**
  1. Sends all 48 board messages **once** in the shared `sources` list alongside all 8 workers' questions (`return_evidence=true`).
  2. Returns exact `source_id` references and verbatim character spans for each worker, verified character-for-character locally before routing.
  3. Returns `status="empty"` when no message applies to a worker—injecting **0 characters** and leaving quiet workers' KV caches untouched.
- **Jev per-message "For You" classifier (`POST https://openrouter.ai/api/alpha/decisions`, 48 calls):**
  1. Matches the asynchronous per-message classifier pattern: each of the 48 board posts triggers 1 call evaluating all 8 workers' `noul` relevance questions in parallel.
  2. Routes whole messages whose `noul` probability is `>= 0.5` (configurable via `--jev-threshold`).
  3. Optional native TypeSafe endpoint (`TYPESAFE_API_KEY` -> `https://api.typesafe.ai/v1/systemone`, `model="jev-latest"`) is also supported.

## Measured live head-to-head results (2026-12-11)

Captured live against both `api.lanius.ai` (`osp-gen1`) and `openrouter.ai/api/alpha/decisions` (`typesafe/jev-1.14-20261014`) on the same 48-message board (full console output in [`examples/live_osp_gen1_output.txt`](examples/live_osp_gen1_output.txt), full JSON in [`examples/live_osp_gen1_report.json`](examples/live_osp_gen1_report.json)):

### 5-Approach Comparison (48-Message Board → 8 Specialist Workers)

| Approach | Signal Caught | Noise Dropped | Quiet Workers Undisturbed | Decoy Traps Hit | Avg Board Text Injected / Worker |
| --- | ---: | ---: | ---: | ---: | ---: |
| Mentions only | 1/11 (9.1%) | 100.0% | 2/2 | 0 | 28 chars |
| Broadcast all posts | 11/11 (100.0%) | 0.0% | 0/2 | 22 | 7,435 chars |
| Local keyword filter | 11/11 (100.0%) | 93.6% | 0/2 | 17 | 789 chars |
| **Jev per-message classifier** (`typesafe/jev-1.14`) | **11/11 (100.0%)** | **99.7%** | **1/2** | **0** | **344 chars** *(whole messages)* |
| **`osp-gen1` shared-board feed** | **11/11 (100.0%)** | **100.0%** | **2/2** | **0** | **284 chars** exact quotes *(315 full msgs)* |

*Note:* Both `osp-gen1` and Jev caught 11/11 relevant cross-team updates and hit **0 of the 22 buzzword decoys**. Jev had 1 false positive (`msg-37`, the Node SDK v2.4.0 breaking change, scored `0.58` for `docs-faq-worker` above the `0.50` cutoff), whereas `osp-gen1` left both quiet workers undisturbed (`2/2`) and extracted exact verified verbatim quotes (`11/11` exact spans).

### Head-to-Head Telemetry: `osp-gen1` (1 Shared Batch Call) vs. Jev (48 Per-Message Calls)

| Metric | `osp-gen1` Batch (`/v1/extract_batch`) | Jev (`typesafe/jev-1.14-20261014`) | Head-to-Head |
| --- | ---: | ---: | --- |
| API calls | **1 call** | 48 calls (8 `noul` questions/post) | **48× fewer API calls** |
| Input tokens | **3,607** | 29,582 | **8.20× fewer input tokens** |
| Measured API cost (USD, API-reported) | **$0.000108** | $0.001242 | **11.48× lower API cost** |
| End-to-end wall time | **1.07 s** (`1,067.0 ms`; `423.0 ms` compute) | **1.64 s** (`1,635.0 ms` @ 8 concurrent; `12.29 s` sequential sum; median `215.1 ms`/call, p95 `449.0 ms`) | **1.53× faster wall time** *(11.5× faster vs. sequential sum)* |
| Output granularity | Verified verbatim quotes (`284` chars/worker) | Whole routed messages (`344` chars/worker) | Exact-quote extraction |

### Inside `osp-gen1`: 1 Shared Batch Call vs. 8 Separate Calls

| Metric | 1 Shared Batch Call (`/v1/extract_batch`) | 8 Separate Calls (`/v1/extract`) | Batch Advantage |
| --- | ---: | ---: | --- |
| API calls (`return_evidence=true`) | **1 call** | 8 calls | **8× fewer HTTP calls** |
| Billed input tokens | **3,607** | 26,560 | **7.36× fewer input tokens** |
| Measured API cost (USD) | **$0.000108** | $0.000797 | **7.36× lower API cost** |
| End-to-end wall time | **1.07 s** (`1,067.0 ms`) | 8.32 s (`8,315.7 ms`) | **7.79× faster wall time** |

## Quickstart

Requires Python 3.11+ (stdlib-only runtime; `pytest` for tests). Offline `--mode fixture` requires zero network access or API keys and evaluates all 5 approaches deterministically.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# Run the offline 5-approach comparison (zero network / zero API keys)
python -m demo swarm-feed --mode fixture

# Run unit & integration tests
python -m pytest -q
```

### Live Mode (`osp-gen1` and/or Jev)

Set `LANIUS_API_KEY` and/or `OPENROUTER_API_KEY` (or optional native `TYPESAFE_API_KEY`) and pass `--mode live`:

```bash
export LANIUS_API_KEY="your-lanius-key"
export OPENROUTER_API_KEY="your-openrouter-key"

# Run full live head-to-head (osp-gen1 batch + 8 sequential calls + 48 Jev per-message calls)
python -m demo swarm-feed --mode live \
  --live-providers both \
  --compare-sequential \
  --max-calls 15 \
  --max-jev-calls 60 \
  --json-out examples/live_osp_gen1_report.json

# Or run only one live provider:
python -m demo swarm-feed --mode live --live-providers lanius
python -m demo swarm-feed --mode live --live-providers jev --max-jev-calls 60
```

If any requested provider's API key is unset or empty—or if planned calls exceed `--max-calls` / `--max-jev-calls`—the CLI exits immediately with status code `2` before sending any HTTP request (never silently falling back to fixture data).

### Interactive Web Dashboard

Visit the hosted dashboard at [https://benbromhead.github.io/swarm-feed-filter/](https://benbromhead.github.io/swarm-feed-filter/), or serve the prebuilt static bundle locally from `web/dist/`:

```bash
# Serve the prebuilt static bundle locally
python3 -m http.server 8080 --directory web/dist

# Or develop / rebuild from source (Node.js 22+)
cd web && npm ci && npm run dev
```

## License

- Code: MIT ([`LICENSE`](LICENSE))
- Original synthetic swarm board fixtures & examples: CC0 1.0 Universal ([`DATA_LICENSE.md`](DATA_LICENSE.md))
