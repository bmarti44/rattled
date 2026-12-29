"""Only for this trial: asks targets/verdicts.py about these programs alone."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path("tree/rattle/targets").resolve()))
import verdicts  # noqa: E402

version = verdicts.said(verdicts.COMPILER, "--version")
target = re.match(r"[^,]* for ([a-z0-9_]+-[a-z0-9]+),", version)[1]
said = (verdicts.RATTLE / "targets" / target / "verdict.txt").read_text(encoding="utf-8")
options = re.search(r"^options: (.*)$", said, re.M)[1].split()
found = dict.fromkeys(f"//tests/prover/axioms/{name}:{name}" for name in ("classical", "small"))
found = dict.fromkeys(found, "nobody asked to the end")
verdicts.ask(options, found)
print(version, *(f"{label}: {answer or 'verdict'}" for label, answer in found.items()), sep="\n")
sys.exit(any(found.values()))
