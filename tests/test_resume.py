"""cmd_agent resumes an interrupted run and stops (without recording failures) when Ollama is down."""
import argparse
import json
import urllib.error
from pathlib import Path

from diagnosis_forge.cli import cmd_agent
from diagnosis_forge.llm import FakeLLM

ROOT = Path(__file__).resolve().parent.parent
ITEMS = ["no_cause_revenue", "pro_plan_refunds"]  # run in name order


class DownLLM(FakeLLM):
    def chat(self, messages):
        raise urllib.error.URLError(ConnectionRefusedError(10061, "connection refused"))


def _args(out):
    return argparse.Namespace(root=str(ROOT), set="dev", scenario=ITEMS, variant="prompt", model="fake", seed=1,
                              temperature=0.0, out=str(out))


def test_rerun_reuses_finished_and_redoes_interrupted(tmp_path):
    out = tmp_path / "run"
    (out / ITEMS[0]).mkdir(parents=True)
    (out / ITEMS[0] / "result.json").write_text(json.dumps({"marker": "kept"}))
    (out / ITEMS[1]).mkdir()
    (out / ITEMS[1] / "stale.txt").write_text("left by an interrupted attempt")
    assert cmd_agent(_args(out), llm=FakeLLM([])) == 0  # FakeLLM raises: out of replies
    results = json.loads((out / "summary.json").read_text())["results"]
    assert results[0] == {"marker": "kept"}
    assert "agent crashed" in results[1]["error"]
    assert not (out / ITEMS[1] / "stale.txt").exists()


def test_ollama_down_stops_and_records_nothing(tmp_path):
    out = tmp_path / "run"
    assert cmd_agent(_args(out), llm=DownLLM([])) == 2
    assert not (out / "summary.json").exists()
    assert not (out / ITEMS[0] / "result.json").exists()
