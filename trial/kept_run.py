#!/usr/bin/env python3
"""TRIAL. What an edit costs with rattle-run, from nothing and with the files that it keeps. kept_run.py RATTLE NEW SIZE"""
import os, shutil, statistics, subprocess, sys, time
from pathlib import Path

release, new, size = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3]
sys.argv = ["edits.py", str(release), "/tmp/out", size]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import edits

work = Path("/tmp/kept") / size
shutil.rmtree(work, ignore_errors=True)
(work / "r/build").mkdir(parents=True)
(work / "r/build/release").symlink_to(release / "build/release")
wrapper = work / "r/build/rattle"
wrapper.write_text(f"""#!/bin/bash
began=${{EPOCHREALTIME/./}}
{release}/build/rattle "$@" || exit
echo "$1 $((${{EPOCHREALTIME/./}} - began))" >> {work}/steps
""")
wrapper.chmod(0o755)
shutil.copy(new, work / "r/rattle-run")
shutil.copy(release / "rattle-run", work / "r/old")
source, cache = work / f"{size}.rt", work / "cache"
os.environ["XDG_CACHE_HOME"] = str(cache)
text = edits.program()
rounds = {"small": 5, "medium": 3, "large": 2}[size]


def run(script="rattle-run", *options):
    (work / "steps").write_text("")
    began = time.monotonic()
    done = subprocess.run([str(work / "r" / script), *options, "--output", str(work / "made"), str(source)], capture_output=True, text=True)
    took = time.monotonic() - began
    if done.returncode:
        sys.exit(done.stderr[-4000:])
    steps = {a: int(b) / 1e6 for a, b in (it.split() for it in (work / "steps").read_text().splitlines())}
    return {"all": took, **steps, "script": took - sum(steps.values()), "kept": "takes the proofs" in done.stderr}, (work / "made").read_bytes()


def case(title, edited, before, *how):
    samples = []
    for _ in range(rounds):
        before()
        source.write_text(edited)
        samples.append(run(*how))
    middle = {it: statistics.median(one[0][it] for one in samples) for it in ("all", "theorem", "verdict", "script")}
    print(f"{size}, {title}: {middle['all']:.2f} s ({min(s[0]['all'] for s in samples):.2f} to {max(s[0]['all'] for s in samples):.2f}), "
          f"theorem {middle['theorem']:.2f}, verdict {middle['verdict']:.2f}, script {middle['script']:.2f}, took files: {samples[0][0]['kept']}", flush=True)
    return samples[0][1]


def empty():
    shutil.rmtree(cache, ignore_errors=True)


def restored(name):
    def go():
        empty()
        subprocess.run(["cp", "-a", str(work / name), str(cache)], check=True)
    return go


def keep(name):
    subprocess.run(["cp", "-a", str(cache), str(work / name)], check=True)
    count = [it for it in (work / name).rglob("*") if it.is_file()]
    print(f"   {name}: {len(count)} files, {sum(it.stat().st_size for it in count) / 2**20:.1f} MiB", flush=True)


print(f"{size}: {len(text.splitlines())} lines", flush=True)
case("the release's own script", text, empty, "old")
case("--from-nothing", text, empty, "rattle-run", "--from-nothing")
case("the first run", text, empty)
empty(); source.write_text(text); run(); keep("first")
source.write_text(text.replace("        x + 1\n", "        x + 3\n")); run()
source.write_text(text); run(); keep("later")
for name in ("nothing", "body", "contract", "line above") if size != "large" else ("nothing", "body", "contract"):
    edit = edits.EDITS[name]
    edited = text.replace(edit[0], edit[1], 1) if edit else text
    if edit and edited == text:
        continue
    clean = case(f"{name}, from nothing", edited, empty, "rattle-run", "--from-nothing")
    for state in ("first", "later"):
        if case(f"{name}, over the {state} files", edited, restored(state)) != clean:
            sys.exit("WRONG: another program")
