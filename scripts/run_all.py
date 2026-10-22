"""Run every agent variant over a scenario set and several seeds; resumable.

    .venv\\Scripts\\python scripts/run_all.py --set dev --seeds 1 2 3
    .venv\\Scripts\\python scripts/run_all.py --set heldout --seeds 1 2 3 --variants graph graph+repair

Each (variant, set, seed) goes to runs/<set>/<variant>/s<seed>/. A finished run has a
summary.json and is skipped next time, so the script can be restarted after an interruption.
While it runs, Windows is asked not to idle-sleep (released when the script exits).
"""

from __future__ import annotations

import argparse
import ctypes
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VARIANTS = ["prompt", "sql-loop", "graph", "graph+clarify"]


def free_memory_gb() -> float | None:
    if sys.platform != "win32":
        return None

    class MemoryStatus(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                    ("available", ctypes.c_ulonglong), ("total_page", ctypes.c_ulonglong),
                    ("available_page", ctypes.c_ulonglong), ("total_virtual", ctypes.c_ulonglong),
                    ("available_virtual", ctypes.c_ulonglong), ("available_extended", ctypes.c_ulonglong)]

    m = MemoryStatus()
    m.length = ctypes.sizeof(MemoryStatus)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.available / 2**30


def wait_for_memory(min_gb: float = 3.0, max_minutes: int = 30) -> None:
    """Pause while free memory is low (the model server needs a few GB); go on after max_minutes."""
    for _ in range(max_minutes):
        free = free_memory_gb()
        if free is None or free >= min_gb:
            return
        print(f"     waiting: only {free:.1f} GB free (want {min_gb} GB); close other apps", flush=True)
        time.sleep(60)


def ollama_ready(wait_minutes: int = 10) -> bool:
    """True once Ollama answers on localhost; runs without it would only record crashes."""
    import urllib.request

    for _ in range(wait_minutes * 6):
        try:
            urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=5).close()
            return True
        except OSError:
            time.sleep(10)
    return False


def keep_awake(on: bool) -> None:
    if sys.platform != "win32":
        return
    es_continuous, es_system_required = 0x80000000, 0x00000001
    ctypes.windll.kernel32.SetThreadExecutionState(es_continuous | (es_system_required if on else 0))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="dev", choices=("dev", "heldout"))
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    ap.add_argument("--variants", nargs="+", default=VARIANTS, choices=VARIANTS)
    ap.add_argument("--model", default="qwen2.5-coder:3b")
    args = ap.parse_args()
    exe = Path(sys.executable).with_name("diagnosis-forge.exe" if sys.platform == "win32" else "diagnosis-forge")
    keep_awake(True)
    try:
        for seed in args.seeds:
            for variant in args.variants:
                out = ROOT / "runs" / args.set / variant.replace("+", "-") / f"s{seed}"
                if (out / "summary.json").exists():
                    print(f"skip {args.set} {variant} s{seed} (done)", flush=True)
                    continue
                wait_for_memory()
                if not ollama_ready():
                    print("     Ollama is not running; stopping (start Ollama and run again to resume)", flush=True)
                    return 1
                started = time.monotonic()
                print(f"run  {args.set} {variant} s{seed}", flush=True)
                cmd = [str(exe), "agent", "--variant", variant, "--set", args.set, "--seed", str(seed),
                       "--model", args.model, "--out", str(out), "--root", str(ROOT)]
                log = out.with_suffix(".log")
                out.parent.mkdir(parents=True, exist_ok=True)
                with open(log, "w", encoding="utf-8") as f:
                    code = subprocess.call(cmd, stdout=f, stderr=subprocess.STDOUT, cwd=ROOT)
                print(f"     exit {code} in {time.monotonic() - started:.0f}s, log {log.relative_to(ROOT)}", flush=True)
    finally:
        keep_awake(False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
