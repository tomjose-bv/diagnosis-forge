import json

from diagnosis_forge.report import load_runs, render, run_metrics

KINDS = {"a": "cause", "b": "cause", "calm": "none", "vague": "vague"}


def result(name, cause, success, verified=2, total=2, questions=0):
    sc = {"cause": cause, "success": success, "mechanism_ok": success, "evidence_verified": verified,
          "evidence_total": total, "unsupported": total - verified}
    return {"scenario": name, "score": sc, "queries": 3, "prompt_tokens": 100, "output_tokens": 10,
            "seconds": 4.0, "questions": questions}


def summary(seed, results):
    return {"meta": {"set": "dev", "variant": "graph", "seed": seed, "model": "m", "machine": "Win",
                     "date": f"2026-10-2{seed}T00:00:00+00:00"}, "results": results}


def test_metrics():
    s = summary(1, [result("a", "exact", True), result("b", "partial", False, 1, 2),
                    result("calm", "false_alarm", False), result("vague", "exact", True, questions=2)])
    m = run_metrics(s, KINDS)
    assert m["success"] == 0.5 and m["cause_exact"] == 2 / 3 and m["false_alarms"] == 1
    assert m["evidence_valid"] == 7 / 8 and m["success_vague"] == 1.0 and m["questions_vague"] == 2


def test_render(tmp_path):
    for seed, ok in ((1, True), (2, False)):
        d = tmp_path / f"s{seed}"
        d.mkdir()
        (d / "summary.json").write_text(json.dumps(summary(seed, [result("a", "exact" if ok else "wrong", ok)])))
    md = render(load_runs([tmp_path], KINDS))
    assert "| graph | 1, 2 | 50% (0%–100%) |" in md and "Machine: Win." in md
