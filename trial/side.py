# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Only for a trial. The script of the compiler's test of itself alone on a machine, as it was and with its levels side by side."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RATTLE = ROOT / "rattle"
sys.path.insert(0, str(ROOT / "tools/ci"))
import kept_proofs
import tests

FOLDER, NAME = "compiler/cli/verified/tests", "compiles_itself_test_early"
TICKS = os.sysconf("SC_CLK_TCK")
bad, runs = [], []
env = {name: value for name, value in os.environ.items() if name != "GH_TOKEN"}


def watch(seen, totals, ended):
    """Each half second: every process of the compiler or of what it compiled, and what they hold together."""
    while not ended.wait(0.5):
        now, held = time.monotonic(), 0
        for folder in Path("/proc").glob("[0-9]*"):
            try:
                words = (folder / "cmdline").read_bytes().decode().split("\0")
                if os.path.basename(words[0]) not in ("next", f"{NAME}.early") or words[1:2] not in (["mir"], ["compile"]):
                    continue
                kib = dict(re.findall(r"(Vm(?:HWM|RSS)):\s+(\d+)", (folder / "status").read_text()))
                used = (folder / "stat").read_text().rpartition(")")[2].split()[11:13]
                held += int(kib["VmRSS"]) / 1024
            except (OSError, KeyError, UnicodeDecodeError):
                continue
            what = "its result" if words[0].endswith("next") else "the program"
            what += " makes the MIR" if words[1] == "mir" else f" compiles {' '.join(words[5:-1])}"
            level = Path(words[0]).parent.name if words[0].endswith("next") else ""
            its = seen.setdefault(folder.name, {"what": what, "folder": level, "from": now})
            its |= {"to": now, "processor_s": sum(map(int, used)) / TICKS, "mib": int(kib["VmHWM"]) / 1024}
        free = int(re.search(r"MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text())[1]) / 1024
        totals.append((now, held, free))


def busy():
    """The processor seconds of everything on this machine."""
    user, nice, system, _, _, irq, softirq, steal = map(int, Path("/proc/stat").read_text().split("\n")[0].split()[1:9])
    return (user + nice + system + irq + softirq) / TICKS, steal / TICKS


def run(which):
    folder = RATTLE / "bazel-bin" / FOLDER / f"{NAME}.sh.runfiles/_main"
    text = (ROOT / f"trial/{which}.sh").read_text(encoding="utf-8")
    for name, ending in {"crates": "crates", "paths": "paths", "program": "early"}.items():
        assert f"{{{name}}}" in text and (folder / FOLDER / f"{NAME}.{ending}").exists(), name
        text = text.replace(f"{{{name}}}", f"{FOLDER}/{NAME}.{ending}")
    seen, totals, ended = {}, [], threading.Event()
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as scratch:
        script = Path(scratch, "script.sh")
        script.write_text(text, encoding="utf-8")
        script.chmod(0o755)
        watcher = threading.Thread(target=watch, args=(seen, totals, ended))
        before, others, began = os.times(), busy(), time.monotonic()
        watcher.start()
        done = subprocess.run([script], cwd=folder, env=env | {"TEST_TMPDIR": scratch}, capture_output=True, text=True)
        seconds, after, now = time.monotonic() - began, os.times(), busy()
        ended.set()
        watcher.join()
        last = Path(scratch, "next" if which == "old" else "O3/next")
        if which == "new":
            for level in ("baseline", "O3"):  # for where.sh
                if Path(scratch, level, "next").exists():
                    shutil.copy(Path(scratch, level, "next"), ROOT / "kept" / level)
        made = hashlib.sha256(last.read_bytes()).hexdigest() if last.exists() else None
    used = after.children_user + after.children_system - before.children_user - before.children_system
    its = {"which": which, "status": done.returncode, "seconds": seconds, "processor_s": used, "last": made}
    its |= {"beside_s": now[0] - others[0] - used, "stolen_s": now[1] - others[1]}
    its |= {"mib": max(it[1] for it in totals), "least_free_mib": min(it[2] for it in totals)}
    print(
        f"\n{which}: status {done.returncode}, {seconds:.1f} s, {used:.0f} processor s, at most {its['mib']:.0f} MiB together,",
        end=" ",
    )
    print(f"at least {its['least_free_mib']:.0f} MiB free, O3 made {(made or '-')[:16]}")
    print(f"  beside it: {its['beside_s']:.0f} processor s of all else here, {its['stolen_s']:.0f} s taken by the host")
    for it in seen.values():
        print(
            f"  from {it['from'] - began:6.1f} for {it['to'] - it['from'] + 0.5:6.1f} s  {it['processor_s']:7.1f} processor s"
            f"  {it['mib']:5.0f} MiB  {it['folder']:20} {it['what']}"
        )
    print(f"what it printed:\n{done.stdout}{done.stderr}", flush=True)
    runs.append(its | {"steps": list(seen.values()), "totals": totals})
    if done.returncode:
        bad.append(f"{which} ended with {done.returncode}")


print(re.search(r"model name\s*: (.*)", Path("/proc/cpuinfo").read_text())[1], os.cpu_count(), "processors", flush=True)
options = ["--noshow_progress", "--define=checked=run", tests.shared(), *kept_proofs.marking(RATTLE)]
began = time.monotonic()
subprocess.run(["bazelisk", "build", *options, f"//{FOLDER}:{NAME}"], cwd=RATTLE, check=True)
subprocess.run(["bazelisk", "shutdown"], cwd=RATTLE, check=True)
print(f"compiled in {time.monotonic() - began:.0f} s", flush=True)
# Nothing of Bazel's may run beside any of the four, and it isn't what starts them.
left = subprocess.run(["pgrep", "-fl", "bazel|java|rattle/|antt"], capture_output=True, text=True).stdout
print("still there:", left or "nothing", flush=True)
(ROOT / "kept").mkdir()
for which in ("old", "new", "new", "old"):
    run(which)
if len({it["last"] for it in runs}) != 1:
    bad.append("old and new made different programs")
(ROOT / "runs.json").write_text(json.dumps(runs))
old, new = ([it["seconds"] for it in runs if it["which"] == which] for which in ("old", "new"))
print(f"old {old}, new {new}: {sum(new) / sum(old) - 1:+.1%}")
print("\n".join(bad) or "all four passed")
sys.exit(bool(bad))
