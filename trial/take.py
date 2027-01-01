# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Only for a trial. take.py PART..: puts the proof steps of these parts of full run 53114260998 where Bazel takes steps from."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/ci"))
import shares

RUN = 53114260998
began = time.monotonic()
there = json.loads(subprocess.check_output(["gh", "api", f"repos/bmarti44/rattled/actions/runs/{RUN}/artifacts?per_page=100"]))
ids = {it["name"]: it["id"] for it in there["artifacts"]}
wanted = {f"{shares.steps_of(label)}.{kind}" for label in shares.costs() for kind in shares.KINDS}
folder = shares.RATTLE / shares.TAKEN
folder.mkdir(parents=True)
for part in sys.argv[1:]:
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as work:
        path = Path(work, "steps.zip")
        with path.open("wb") as file:
            subprocess.run(["gh", "api", f"repos/bmarti44/rattled/actions/artifacts/{ids[f'steps-{part}']}/zip"], stdout=file, check=True)
        print(f"part {part}: {shares.unpack(path, wanted, set(), folder)} new steps of {path.stat().st_size / 1e9:.2f} GB", flush=True)
print(f"{sum(1 for _ in folder.rglob('*.tar'))} steps in {time.monotonic() - began:.0f} s")
