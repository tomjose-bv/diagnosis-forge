# diagnosis-forge

A local AI agent that answers "why did this metric change?" questions over a business's data
("revenue dipped in early March, what happened?", "ad spend spiked, why?"), plus a benchmark of
synthetic businesses with planted causes that measures whether it finds the real one. Every
number in an answer must cite the SQL behind it, and the harness re-runs those queries to check.
Everything runs on one machine: Ollama for the model, DuckDB for the data.

Most "ask your data" tools give a confident paragraph. This project measures whether the
paragraph is right and whether its evidence holds up.

**Status:** agents, benchmark and first results (milestones 1–5). Results below are for a 3B
model on a laptop CPU.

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

## Results

`qwen2.5-coder:3b` through Ollama, three seeds per variant (seeds 1–3; the seed sets the model
sampling). Machine: Windows 11 laptop, Intel Core i7-1185G7, 16 GB RAM, no discrete GPU. Model
replies may take up to 900 s. Cells show the mean over seeds and the min–max range; each run's
metric is the mean over its scenarios (false alarms: total over the no-cause scenarios).
*Success* means exact cause, right mechanism, change size within tolerance and every cited number
reproduced (or, for a no-cause scenario, correctly reporting no cause).

**Development set** (21 scenarios: 2 with distractors, 2 with no cause, 4 vague; runs 2026-10-26
to 2026-11-10):

| variant | success | success (vague) | cause exact | cause partial | mechanism | evidence valid | unsupported claims | false alarms | queries | tokens / scenario | seconds / scenario |
|---|---|---|---|---|---|---|---|---|---|---|---|
| prompt | 0% | 0% | 0% | 0% | 40% (37–42%) | 0% | 2.2 | 2.0 | 0 | 1,292 | 35 |
| sql-loop | 6% (5–10%) | 0% | 0% | 0% | 19% (16–26%) | 2% (0–4%) | 1.7 | 0.7 | 2.9 | 15,474 | 309 |
| graph | 21% (14–24%) | 25% | 51% (47–53%) | 25% (21–32%) | 35% (32–37%) | 100% | 0.0 | 2.0 | 12 | 3,874 | 70 |
| graph+clarify | 21% (14–24%) | 25% | 47% | 28% (26–32%) | 35% (32–37%) | 100% | 0.0 | 2.0 | 12 | 4,838 | 50 |

**Held-out set** (5 scenarios, 1 with no cause, never used while building the agents; runs
2026-11-02 to 2026-11-06):

| variant | success | cause exact | cause partial | mechanism | evidence valid | unsupported claims | false alarms | queries | tokens / scenario | seconds / scenario |
|---|---|---|---|---|---|---|---|---|---|---|
| prompt | 0% | 0% | 0% | 25% (0–50%) | 0% | 2.1 | 1.0 | 0 | 1,282 | 23 |
| sql-loop | 13% (0–20%) | 0% | 0% | 25% | 0% | 1.5 | 0.3 | 3.3 | 18,147 | 141 |
| graph | 0% | 0% | 58% (50–75%) | 25% | 100% | 0.0 | 1.0 | 12 | 4,419 | 35 |
| graph+clarify | 0% | 0% | 50% | 25% | 100% | 0.0 | 1.0 | 12 | 5,353 | 29 |

No variant asked a clarifying question.

What this shows:

- **Letting the code run the standard analyses is what helps.** `graph` finds the exact cause on
  about half of the development scenarios and every number it cites reproduces, at a quarter of
  the tokens of `sql-loop`. A single prompt invents its evidence: none of its cited numbers
  reproduce.
- **The model names the cause but not why.** `graph` gets the mechanism (traffic, cost per click,
  conversion, price or refunds) right on about a third of scenarios, which holds success to about
  20%.
- **It does not generalise yet.** On the held-out set `graph` gets the right area (for example
  the channel) on about half the scenarios but never the exact slice. `sql-loop`'s 13% there is
  the no-cause scenario, answered correctly in 2 of 3 runs.
- **Every variant except `sql-loop` reports a cause when there is none.**
- **Free-form querying is costly and fragile on a 3B model.** `sql-loop` often stops after two or
  three queries, or returns an answer whose change is missing or not a number.
- **The clarify step does not help yet:** the model never asks a question, so `graph+clarify`
  matches `graph`.

The benchmark is the useful part here: it checks the cause against a planted one and re-runs
every cited query, and it is ready for larger models.

Reproduce: `python scripts/run_all.py --set dev --seeds 1 2 3`, then
`diagnosis-forge report runs/dev`. Results depend on the machine, the Ollama version and the model.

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
5. ~~Runs over three seeds, results in this README, CI.~~ Next: v0.1.0 release, a 7B model comparison.

Later: the data behind mock APIs, connected with
[connector-forge](https://github.com/tomjose-bv/connector-forge) first.

## License

MIT
