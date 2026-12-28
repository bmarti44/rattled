#!/usr/bin/env python3
"""threads.py proved | threads.py list FILE: tests in a list, whose programs have threads, once and then 200 times.
proved: programs of tests/programs from the build that the theorem about a process is for. list: built without a verdict."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path("rattle/targets/aarch64-linux/tests").resolve()))
import run

PROVED = """allowing/system:system cells:cells chosen:chosen counter:counter dekker:dekker destructors/branch:branch
destructors/cache:cache destructors/counted:counted destructors/detached:detached destructors/diamond/top:top
destructors/initial:initial destructors/layers/app:app destructors/layouts:layouts destructors/merging:merging
destructors/nested:nested destructors/uses/buffer:buffer endless:endless forks:forks keyed/counting:counting
keyed/in_order:in_order keyed/oneshot:oneshot linux/signals:signals local:local migrating:migrating noting:noting tied:tied"""

if sys.argv[1] == "proved":
    labels = [f"//tests/programs/{it}.baseline_test" for it in PROVED.split()]
else:
    labels = Path(sys.argv[2]).read_text().split()
    run.without_verdicts()
found = run.test(labels, "--norun_validations", "--test_timeout=3600")
traced = run.test([it for it in labels if run.is_good(found[it])], "--norun_validations", "--test_output=summary",
                  f"--run_under={run.HERE / 'thread.sh'}") if sys.argv[1] == "proved" else {}
often = [it for it in labels if run.is_good(found[it]) and not run.is_good(traced.get(it, {"status": "?"}))]
print(f"== {len(often)} programs that start a thread, {run.TIMES} times each", flush=True)
found |= run.test(often, "--norun_validations", f"--runs_per_test={run.TIMES}")
Path("results-threads.json").write_text(json.dumps(found, indent=1))
for it in labels:
    print("THREADS", it, found[it].get("status"), "often" if it in often else "ONCE ONLY")
bad = {it: result for it, result in found.items() if not run.is_good(result)}
for it, result in bad.items():
    print("BAD", it, result.get("status"), "\n    ".join(result.get("log", [])[:12]))
sys.exit(bool(bad))
