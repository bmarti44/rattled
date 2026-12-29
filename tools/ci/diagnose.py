#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""A trial: in what a program compiled before its proofs differs from its verdict's."""
import json, os, subprocess, sys
from pathlib import Path
R = Path(__file__).resolve().parents[2] / "rattle"
def ran(*w, **k):
    return subprocess.run(w, cwd=R, stdout=subprocess.PIPE, text=True, **k)
programs = ["//tests/main:unit.baseline", "//tests/language/patterns/keys:keys", "//tests/dialect/sizes:sizes", "//tests/library/simd:floats.o3_crates"]
print(ran("bazelisk", "test", "--noshow_progress", "--keep_going", "--norun_validations", "--define=programs=compared", *[p + "_test" for p in programs]).stdout[-3000:])
root = Path(ran("bazelisk", "info", "execution_root").stdout.strip())
def command(kind, label):
    found = json.loads(ran("bazelisk", "aquery", "--noshow_progress", "--define=programs=compared", "--output=jsonproto", "--include_param_files", f'mnemonic("{kind}", {label})').stdout)
    return found["actions"][0]["arguments"]
os.makedirs("/tmp/d", exist_ok=True)
for p in programs:
    print("=====", p, flush=True)
    words = command("RattleVerdict", p)
    at = words.index("--output") + 1
    executable = root / words[at]
    print("  verdict:", " ".join(w for w in words if "bazel-out" not in w)[:700])
    words[at] = "/tmp/d/v.mir"
    print("  exit", subprocess.run([*words, "--mir"], cwd=root).returncode, "compared with", executable, executable.exists())
    early = command("RattleEarly", p + "_test")
    print("  early:", " ".join(w for w in early if "bazel-out" not in w)[:700], flush=True)
    at = early.index("--output") + 1
    for how in ("tell", "verdicts", "cut", "order"):
        early[at] = f"/tmp/d/{how}"
        ended = subprocess.run([early[0], "diagnose", how, "/tmp/d/v.mir", *early[1:]], cwd=root)
        same = subprocess.run(["cmp", f"/tmp/d/{how}", str(executable)]).returncode == 0
        print(f"RESULT {p} {how}: exit {ended.returncode}, {'the same' if same else 'other'} bytes", flush=True)
