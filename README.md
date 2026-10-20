# diagnosis-forge

A local AI agent that answers "why did this metric change?" questions over a business's data
("revenue dipped in early March, what happened?", "ad spend spiked, why?"), plus a benchmark of
synthetic businesses with planted causes that measures whether it finds the real one. Every
number in an answer must cite the SQL behind it, and the harness re-runs those queries to check.
Everything runs on one machine: Ollama for the model, DuckDB for the data.

Most "ask your data" tools give a confident paragraph. This project measures whether the
paragraph is right and whether its evidence holds up.

**Status:** agents and benchmark built (milestones 1–4). Results come with milestone 5.

## How it works

```
scenario YAML ──► business simulator (seeded) ──► DuckDB: sessions, ad_spend, orders, refunds
     │                     │ planted cause                     ▲
     ▼                     ▼                                    │ read-only SQL
 question ──► agent (Ollama) ── tools ──► guard ───────────────┘
                   │
                   ▼
   answer JSON: change, cause (slice + mechanism), evidence [{claim, sql, value}]
                   │
   harness: re-run evidence SQL → check numbers → compare cause with the planted one
```

- **Simulator** (`sim.py`): a small online shop over 90 days: four channels with campaigns, four
  regions, four products; sessions → orders (conversion), ad spend (cost per click), refunds
  (lagging orders by up to two weeks), with weekend seasonality, growth and noise.
- **Planted causes**: a scenario changes one driver (traffic, cost per click, conversion, price or
  refund rate) for one slice during the current period. Some scenarios add a distractor (a real
  change that is not the answer) or have no cause at all; some questions are vague about the metric.
- **Metrics** (`metrics.py`): revenue, orders, sessions, ad spend, refunds, net revenue, conversion
  rate, ROAS, cost per click, unit price, refund rate, each as reproducible SQL.
- **Scoring** (`answer.py`): cause exact / partial / wrong (a campaign implies its channel), mechanism,
  size of the change, share of cited numbers the harness reproduces, unsupported claims, false
  alarms on no-cause scenarios.
- **Reference diagnoser** (`reference.py`, no AI): sizes the change, drills down while one value
  explains at least 75% of it and changed at least twice as much as the rest, then picks the
  driver with the largest relative change. It solves every scenario, which shows each planted
  cause is findable from the data.
- **Scenarios**: 21 development (2 with distractors, 2 with no cause, 4 vague) and 5 held-out.

## Agents

| variant | what it does |
|---|---|
| `reference` | hand-written drill-down, no model; proves the scenarios are solvable |
| `prompt` | one model call from the catalog and question; cites queries it never ran |
| `sql-loop` | runs one query per reply (up to 12), then answers |
| `graph` | the code runs the standard analyses (change size, breakdowns by every dimension, driver metrics); the model decides metric, noise, where to drill and the mechanism |
| `graph+clarify` | `graph`, but first may ask a scripted person up to 3 questions |

Agents only see the question, a catalog of tables and metrics, and query results. A guard allows
one read-only `SELECT`/`WITH` statement per query (no file access, time and row limits), limits
calls per tool and logs every call.

## Setup

Requires Python 3.12.

```
python scripts/setup.py
.venv\Scripts\python -m pytest -q          # Windows
.venv/bin/python -m pytest -q              # macOS/Linux
```

```
.venv\Scripts\diagnosis-forge eval --set dev             # the reference diagnoser on every scenario
.venv\Scripts\diagnosis-forge catalog                    # what agents are told about the data
.venv\Scripts\diagnosis-forge agent --variant graph --set dev --scenario pro_plan_refunds
.venv\Scripts\python scripts/run_all.py --set dev --seeds 1 2 3      # every variant, resumable
.venv\Scripts\diagnosis-forge report runs/dev --out results.md
```

The agents need [Ollama](https://ollama.com) and `ollama pull qwen2.5-coder:3b`.

## Roadmap

1. ~~Simulator, planted causes, metrics, answer format, evidence checks, scoring, reference diagnoser.~~
2. ~~Guard, tools, LLM client, `prompt` and `sql-loop` agents.~~
3. ~~The `graph` agent.~~
4. ~~Distractors, no-cause scenarios, vague questions and `graph+clarify`.~~
5. Runs over three seeds, results in this README, CI, v0.1.0 release.

Later: the data behind mock APIs, connected with
[connector-forge](https://github.com/tomjose-bv/connector-forge) first.

## License

MIT
