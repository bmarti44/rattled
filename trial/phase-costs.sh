#!/usr/bin/env bash
# By the Rattled project. Trial of the time the prover spends on the Mac target.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
lscpu | grep -E 'Model name|^CPU\(s\):'
echo "CLK_TCK $(getconf CLK_TCK)"
# Use the exact list of the plain macOS job in this revision.
mapfile -t labels < <(python3 - <<'PY'
from pathlib import Path
text = Path(".github/workflows/tests.yml").read_text()
names = text.split("- target: aarch64-macos\n            loads: plain\n            targets: >-\n")[1].split("\n          #")[0]
for label in names.split():
    assert label.startswith("//")
    print(label)
PY
)
test "${#labels[@]}" -gt 8
printf '%s\n' "${labels[@]}"
test ! -d rattle/build/checked
tools/ci/measure.py arm64 tools/ci/tests.py 1 1 --define=target=aarch64-macos --define=loads=plain "${labels[@]}"
cat arm64.json
python3 - <<'PY'
import collections, gzip, json
events = json.load(gzip.open("profile-1.gz"))["traceEvents"]
for counters in ("CPU usage (total)", "CPU usage (Bazel)"):
    series = [sum(e["args"].values()) for e in events if e.get("ph") == "C" and e["name"] == counters]
    print("CPU", counters, len(series), round(sum(series), 2))
sub = collections.defaultdict(list)
for e in events:
    if e.get("name") == "subprocess.run":
        sub[e["tid"]].append(e)
for e in events:
    if e.get("cat") == "action processing":
        t = e["ts"]
        took = sum(s.get("dur", 0) for s in sub[e["tid"]] if t <= s["ts"] < t+e.get("dur", 0))
        info = e.get("args", {})
        if took:
            print("COST action", took, info.get("mnemonic"), info.get("primary_output"), e["name"])
PY
