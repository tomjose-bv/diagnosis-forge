import json
from pathlib import Path

from diagnosis_forge.agents import run_prompt, run_sql_loop
from diagnosis_forge.llm import FakeLLM
from diagnosis_forge.reference import diagnose
from diagnosis_forge.scenario import build, load

ROOT = Path(__file__).resolve().parent.parent
S = load(ROOT / "scenarios/dev/pro_plan_refunds.yaml")
GOOD = json.dumps(diagnose(S, build(S)), default=str)


def fenced(text, lang="json"):
    return f"```{lang}\n{text}\n```"


def test_prompt_agent_correct(tmp_path):
    llm = FakeLLM([fenced(GOOD)])
    r = run_prompt(S, llm, tmp_path)
    assert r.score["success"] and r.llm_calls == 1 and r.queries == 0
    assert "Refunds went up" in llm.seen[0][1]["content"] and "pro_plan" not in llm.seen[0][1]["content"]


def test_prompt_agent_made_up_numbers(tmp_path):
    bad = json.loads(GOOD)
    for e in bad["evidence"]:
        e["value"] = 123.0
    r = run_prompt(S, FakeLLM([fenced(json.dumps(bad))]), tmp_path)
    assert not r.score["success"] and r.score["unsupported"] == len(bad["evidence"])


def test_prompt_agent_no_json(tmp_path):
    r = run_prompt(S, FakeLLM(["It was probably the weather."]), tmp_path)
    assert r.score is None and "no JSON" in r.error


def test_sql_loop_queries_then_answers(tmp_path):
    llm = FakeLLM([fenced("SELECT product, SUM(amount) FROM refunds GROUP BY 1", "sql"), fenced(GOOD)])
    r = run_sql_loop(S, llm, tmp_path)
    assert r.score["success"] and r.queries == 1
    assert "pro_plan" in llm.seen[1][-1]["content"] and "queries left" in llm.seen[1][-1]["content"]


def test_sql_loop_budget_forces_answer(tmp_path):
    llm = FakeLLM([fenced("SELECT 1", "sql")] * 3 + [fenced(GOOD)])
    r = run_sql_loop(S, llm, tmp_path, max_queries=2)
    assert r.queries == 2 and r.score["success"]
    assert "No more queries" in llm.seen[-1][-1]["content"]


def test_sql_loop_blocked_query(tmp_path):
    llm = FakeLLM([fenced("DELETE FROM orders", "sql"), fenced(GOOD)])
    r = run_sql_loop(S, llm, tmp_path)
    assert r.blocked == 1 and r.score["success"]


def test_graph_drills_and_answers(tmp_path):
    from diagnosis_forge.agents import run_graph

    llm = FakeLLM(['{"metric": "refunds"}', '{"drill": {"product": "pro_plan"}}', '{"stop": true}',
                   '{"mechanism": "refunds"}'])
    r = run_graph(S, llm, tmp_path)
    assert r.score["success"], r.score
    assert r.score["evidence_verified"] == r.score["evidence_total"] == 4
    drill_prompt = llm.seen[1][1]["content"]
    assert "by product" in drill_prompt and "pro_plan" in drill_prompt and "share of total change" in drill_prompt
    assert "refund_rate" in llm.seen[3][1]["content"]


def test_graph_noise(tmp_path):
    from diagnosis_forge.agents import run_graph

    calm = load(ROOT / "scenarios/dev/no_cause_revenue.yaml")
    r = run_graph(calm, FakeLLM(['{"metric": "revenue"}', '{"noise": true}']), tmp_path)
    assert r.score["cause"] == "correct_none"


def test_graph_bad_metric_and_bad_drill(tmp_path):
    from diagnosis_forge.agents import run_graph

    r = run_graph(S, FakeLLM(['{"metric": "happiness"}']), tmp_path / "a")
    assert r.score is None and "unknown metric" in r.error
    r = run_graph(S, FakeLLM(['{"metric": "refunds"}', '{"drill": {"color": "red"}}']), tmp_path / "b")
    assert r.score["cause"] == "missed"


VAGUE = load(ROOT / "scenarios/dev/vague_marketing.yaml")


def test_scripted_user():
    from diagnosis_forge.agents import COMPLETE, JUDGMENT, ScriptedUser

    u = ScriptedUser(VAGUE)
    assert "return on ad spend" in u.answer("Which metric do you mean?")
    assert u.answer("Is it raining?") == JUDGMENT
    assert ScriptedUser(S).answer("Which metric?") == COMPLETE


def test_graph_clarify_passes_answers(tmp_path):
    from diagnosis_forge.agents import run_graph_clarify

    llm = FakeLLM(["QUESTION: Which metric do you mean?", '{"metric": "roas"}', '{"drill": {"channel": "paid_search"}}',
                   '{"stop": true}', '{"mechanism": "cost_per_click"}'])
    r = run_graph_clarify(VAGUE, llm, tmp_path)
    assert r.questions == 1 and r.score["success"], r.score
    assert "return on ad spend" in llm.seen[1][1]["content"]


def test_graph_clarify_ready(tmp_path):
    from diagnosis_forge.agents import run_graph_clarify

    llm = FakeLLM(["READY", '{"metric": "refunds"}', '{"drill": {"product": "pro_plan"}}', '{"stop": true}',
                   '{"mechanism": "refunds"}'])
    r = run_graph_clarify(S, llm, tmp_path)
    assert r.questions == 0 and r.score["success"]
