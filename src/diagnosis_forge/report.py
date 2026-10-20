"""Aggregate agent run summaries (runs/**/summary.json) into a Markdown results table.

Per run (one variant, set and seed) each metric is a mean over its scenarios; the table shows the
mean and min-max range of those per-run values across seeds.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from statistics import mean
from typing import Any

VARIANT_ORDER = ["prompt", "sql-loop", "graph", "graph+clarify"]


def _ok(sc: dict | None) -> bool:
    return bool(sc) and (sc.get("success") or sc.get("cause") == "correct_none")


def run_metrics(summary: dict[str, Any], kinds: dict[str, str]) -> dict[str, float]:
    """kinds: scenario name -> 'cause' | 'none' | 'vague'."""
    res = summary["results"]
    sc = [r["score"] or {} for r in res]
    with_cause = [s for r, s in zip(res, sc) if kinds.get(r["scenario"]) in ("cause", "vague")]
    none = [s for r, s in zip(res, sc) if kinds.get(r["scenario"]) == "none"]
    vague = [r for r in res if kinds.get(r["scenario"]) == "vague"]
    precise = [r for r in res if kinds.get(r["scenario"]) != "vague"]
    ev_total = sum(s.get("evidence_total", 0) for s in sc)
    out = {
        "scenarios": len(res),
        "success": mean(_ok(s) for s in sc),
        "cause_exact": mean(s.get("cause") == "exact" for s in with_cause) if with_cause else 0.0,
        "cause_partial": mean(s.get("cause") == "partial" for s in with_cause) if with_cause else 0.0,
        "mechanism": mean(bool(s.get("mechanism_ok")) for s in with_cause) if with_cause else 0.0,
        "evidence_valid": (sum(s.get("evidence_verified", 0) for s in sc) / ev_total) if ev_total else 0.0,
        "unsupported": mean(s.get("unsupported", 0) for s in sc),
        "false_alarms": sum(s.get("cause") == "false_alarm" for s in none),
        "queries": mean(r["queries"] for r in res),
        "tokens": mean(r["prompt_tokens"] + r["output_tokens"] for r in res),
        "seconds": mean(r["seconds"] for r in res),
        "questions_precise": mean(r.get("questions", 0) for r in precise) if precise else 0.0,
    }
    if vague:
        out["success_vague"] = mean(_ok(r["score"]) for r in vague)
        out["questions_vague"] = mean(r.get("questions", 0) for r in vague)
    return out


def scenario_kinds(root: Path) -> dict[str, str]:
    from diagnosis_forge.scenario import load

    out = {}
    for f in (root / "scenarios").rglob("*.yaml"):
        s = load(f)
        out[s.name] = "vague" if s.vague else ("none" if s.cause is None else "cause")
    return out


def load_runs(paths: list[Path], kinds: dict[str, str]) -> list[dict[str, Any]]:
    runs = []
    for p in paths:
        for f in ([p] if p.is_file() else sorted(p.rglob("summary.json"))):
            data = json.loads(f.read_text(encoding="utf-8"))
            runs.append({"meta": data["meta"], "metrics": run_metrics(data, kinds)})
    return runs


def _cell(values: list[float], pct: bool = False, digits: int = 2) -> str:
    if not values:
        return "–"
    f = (lambda v: f"{100 * v:.0f}%") if pct else (lambda v: f"{v:.{digits}f}")
    m = mean(values)
    if len(values) == 1 or min(values) == max(values):
        return f(m)
    return f"{f(m)} ({f(min(values))}–{f(max(values))})"


def render(runs: list[dict[str, Any]]) -> str:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in runs:
        groups[(r["meta"]["set"], r["meta"]["variant"])].append(r)
    lines = []
    for set_name in sorted({k[0] for k in groups}):
        lines += [
            f"### {set_name} set",
            "",
            "| variant | seeds | success | success (vague) | cause exact | cause partial | mechanism | evidence valid "
            "| unsupported claims | false alarms | questions (precise / vague) | queries | tokens | seconds |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
        ]
        variants = sorted({k[1] for k in groups if k[0] == set_name},
                          key=lambda v: VARIANT_ORDER.index(v) if v in VARIANT_ORDER else 99)
        for v in variants:
            ms = [r["metrics"] for r in groups[(set_name, v)]]
            seeds = sorted({r["meta"].get("seed") for r in groups[(set_name, v)]}, key=str)
            lines.append(
                f"| {v} | {', '.join(map(str, seeds))} | {_cell([m['success'] for m in ms], pct=True)} "
                f"| {_cell([m['success_vague'] for m in ms if 'success_vague' in m], pct=True)} "
                f"| {_cell([m['cause_exact'] for m in ms], pct=True)} | {_cell([m['cause_partial'] for m in ms], pct=True)} "
                f"| {_cell([m['mechanism'] for m in ms], pct=True)} | {_cell([m['evidence_valid'] for m in ms], pct=True)} "
                f"| {_cell([m['unsupported'] for m in ms], digits=1)} | {_cell([m['false_alarms'] for m in ms], digits=1)} "
                f"| {_cell([m['questions_precise'] for m in ms], digits=1)} / "
                f"{_cell([m['questions_vague'] for m in ms if 'questions_vague' in m], digits=1)} "
                f"| {_cell([m['queries'] for m in ms], digits=1)} | {_cell([m['tokens'] for m in ms], digits=0)} "
                f"| {_cell([m['seconds'] for m in ms], digits=0)} |"
            )
        lines.append("")
    metas = [r["meta"] for r in runs]
    dates = sorted(m["date"] for m in metas)
    machines = sorted({m["machine"] + (f", {m['processor']}" if m.get("processor") else "") for m in metas})
    lines += [
        f"Runs: {len(runs)} ({dates[0][:10]} to {dates[-1][:10]}). Model: "
        f"{', '.join(sorted({m.get('model', '-') for m in metas}))}. Machine: {'; '.join(machines)}.",
        "",
        "Per run, each metric is the mean over its scenarios (false alarms: total over no-cause scenarios); "
        "cells show the mean over seeds and the min–max range. *success* = exact cause, right mechanism, change "
        "size within tolerance and every cited number reproduced (or, for no-cause scenarios, correctly "
        "reporting no cause).",
    ]
    return "\n".join(lines) + "\n"
