"""Score the detector on evals/messages.json with the live API. Usage: python evals/run.py

The "tuning" messages were used while writing the prompts. The "held-out" ones were not.
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import detector  # noqa: E402
import sarvam  # noqa: E402

sarvam.load_env()
cases = json.loads((ROOT / "evals" / "messages.json").read_text())
with ThreadPoolExecutor(8) as pool:
    results = list(pool.map(lambda case: detector.analyse(case["text"]), cases))

for case, r in zip(cases, results):
    case["ok"] = (r["verdict"] != detector.CLEAR) == (case["expect"] == "warn")
    print("ok  " if case["ok"] else "MISS", f'{case["set"]:8} {case["expect"]:5} {r["verdict"]:10}',
          f'{r["probability"]:.2f} {case["language"]:9}', ",".join(r["flags"]) or "-", "|", case["text"][:50])
for name in ("tuning", "held-out"):
    for kind, label in (("warn", "scams warned about"), ("clear", "genuine messages left alone")):
        group = [c["ok"] for c in cases if c["set"] == name and c["expect"] == kind]
        print(f"{name}: {sum(group)}/{len(group)} {label}")
