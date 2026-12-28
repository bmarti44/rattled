#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""TRIAL. Theorem steps from a process that holds the library, against fresh ones: seconds, copied pages, and the same bytes.

    session.py OLD NEW [PROGRAM...]

OLD is a rattle/ folder with a compiler and the library that it proved. NEW has the trial's compiler, which takes OLD's
checked files as its own (trial.rs in antt-elab says how). If both are one folder, nothing stands in for anything.
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

OLD, NEW = (Path(it).resolve() for it in sys.argv[1:3])
WANTED = sys.argv[3:] or ["small", "proofs", "large"]
PLACE = Path("/tmp/antt-trial")
WORK = Path("/tmp/session")
ROUNDS = 5
AXIOM = "axiom pub wrong : 10 < 10"
USE = "pub relies : 10 < 10\nrelies = wrong"
LIB = """from Prim.Native.Nat use ℕ, ◌<◌

pub ten : ℕ
ten = 10

-- HERE
"""


def run(words, fails=False):
    done = subprocess.run([str(it) for it in words], capture_output=True, text=True, errors="replace", check=False)
    if done.returncode and not fails:
        print(f"FAILED: {' '.join(map(str, words))[:300]}\nstatus {done.returncode}\n{done.stdout[-3000:]}\n{done.stderr[-5000:]}")
        raise SystemExit(1)
    return done


def texts():
    """The programs of the trial that measured what an edit costs."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.argv[1:] = [str(OLD), "/tmp/unused", "small"]
    import edits
    found = {}
    for size in ("small", "medium", "large"):
        edits.SIZE = size
        found[size] = edits.program()
    return found


def commands(source):
    copy = WORK / "rattle"
    shutil.rmtree(copy, ignore_errors=True)
    (copy / "build").mkdir(parents=True)
    shutil.copy(OLD / "rattle-run", copy)
    (copy / "build/release").symlink_to(OLD / "build/release")
    seen = WORK / "seen"
    shutil.rmtree(seen, ignore_errors=True)
    seen.mkdir()
    wrapper = copy / "build/rattle"
    # Only the words are wanted, so nothing is proved here.
    wrapper.write_text(f"#!/bin/bash\nprintf '%s\\0' \"$@\" > {seen}/$1\nexit 1\n")
    wrapper.chmod(0o755)
    run([copy / "rattle-run", "--output", seen / "made", source], fails=True)
    return (seen / "theorem").read_text().split("\0")[:-1]


def step(compiler, words, threads, plan=(), fails=False, start=None, perf=None):
    """One theorem step in a folder of its own, empty or a copy of `start`. Gives its seconds and what it said."""
    folder = WORK / "run"
    if start != folder:
        shutil.rmtree(folder, ignore_errors=True)
        if start:
            run(["cp", "-a", start, folder])
        else:
            folder.mkdir()
    old = str(Path(words[words.index("--output") + 1]).parent) + "/"
    words = [f"{folder}/{it[len(old):]}" if it.startswith(old) else it for it in words]
    words[words.index("--threads") + 1] = str(threads)
    (PLACE / "plan").write_text("".join("\t".join(line) + "\n" for line in plan))
    note = WORK / "note"
    done = run(["/usr/bin/time", "--quiet", "-f", "%e %U %S %M", "-o", note, *(perf or []), compiler / "build/rattle", *words], fails)
    seconds = note.read_text().split("\n")[-2].split()
    return float(seconds[0]), int(seconds[3]) // 1024, done.stderr, folder


def result(name):
    path = PLACE / f"{name}.result"
    return path.read_text() if path.exists() else "no result\n"


def compare(what, name, fresh):
    ours, theirs = result(name).splitlines(), result(fresh).splitlines()
    if ours == theirs:
        print(f"   {what}: the same as a fresh step's: {ours[0][:200]}; {len(ours) - 1} further lines")
        return True
    print(f"   {what}: DIFFERS from a fresh step's: {len(ours)} and {len(theirs)} lines")
    for mark, lines, others in (("session", ours, theirs), ("fresh", theirs, ours)):
        for line in [it for it in lines if it not in others][:12]:
            print(f"      {mark}: {line[:300]}")
    return False


def adopt(words):
    """The build that OLD's checked files name."""
    *_, folder = step(OLD, words, 4)
    form = re.compile(rb"src-[0-9a-f]+\.bid-[0-9a-f]+")
    found = {it for path in folder.rglob("*.oantt") for it in form.findall(path.read_bytes())}
    if len(found) != 1:
        sys.exit(f"the checked files name {len(found)} builds")
    (PLACE / "build").write_bytes(found.pop())
    print("stands in for", (PLACE / "build").read_text(), flush=True)


def session(name, words, loaded, threads, jobs, start=None, memory="forget", perf=None):
    plan = [("park", loaded), ("threads", str(threads)), ("memory", memory), *(("job", *it) for it in jobs)]
    seconds, mib, said, _ = step(NEW, words, 1, plan, start=start, perf=perf)
    print(f" {name}, held by the list {Path(loaded).stem}, {threads} threads for each job, {memory} memory; the process took {seconds:.2f} s, {mib} MiB")
    for line in said.splitlines():
        if line.startswith(("parent", "child", "job")):
            print("  ", line)
    sys.stdout.flush()


def profiles(name, words, threads, start):
    """Where a child's time goes, and which functions touch pages for the first time."""
    out = PLACE / "perf"
    out.mkdir(exist_ok=True)
    for kind, events in (("time", ["-F", "4000"]), ("faults", ["-e", "minor-faults", "-c", "4"])):
        for memory in ("old", "forget", "new"):
            data = WORK / "perf.data"
            perf = ["perf", "record", "-q", "-m", "16M", *events, "--call-graph", "fp", "-o", data, "--"]
            session(name, words, str(PLACE / f"{name}.loaded"), threads, [(f"{name}-perf", "keep")], start=start, memory=memory, perf=perf)
            target = out / f"{name}.{kind}.{memory}.{threads}.zst"
            run(["bash", "-c", f"perf script --no-inline -i {data} -F pid,tid,time,ip,sym 2> /dev/null | zstd -q -f -o {target}"])


def before_and_after_antt(name, words, threads, start=None):
    """What a fresh step does outside of AnTT's facade."""
    all_ = []
    for _ in range(1 if name == "large" else 5):
        seconds, _, said, _ = step(NEW, words, threads, [("report", str(PLACE / "unused"))], start=start)
        end = float(re.search(r"the check's result at ([0-9.]+)", said)[1])
        all_.append((seconds - end, end))
    all_.sort()
    print(f"   {name}, fresh, {threads} threads, {'after an edit' if start else 'from nothing'}: {all_[len(all_) // 2][0]:.3f} s outside of the facade"
          f" ({all_[0][0]:.3f} to {all_[-1][0]:.3f}), {all_[len(all_) // 2][1]:.3f} in it", flush=True)


def edited(name, source, words):
    """The step after an edit of one body: the folder has the checked files of the text before it."""
    text, old, new = source.read_text(), "        x + 1\n", "        x + 2\n"
    if text.count(old) != 1:
        sys.exit(f"{name} has {text.count(old)} places to edit")
    before = text.replace(old, new)
    run_, warm = WORK / "run", WORK / "warm"
    # AnTT keeps records of single declarations only from its second proof in a folder on.
    for nth, it in enumerate((before, text.replace(old, "        x + 3\n"), before)):
        source.write_text(it)
        step(NEW, words, 4, start=run_ if nth else None)
    shutil.rmtree(warm, ignore_errors=True)
    run(["cp", "-a", run_, warm])
    source.write_text(text)
    same = True
    for threads in (1, 4):
        all_ = sorted(step(NEW, words, threads, start=warm)[0] for _ in range(3))
        print(f"   after an edit, fresh, {threads} threads: {all_[1]:.2f} s ({all_[0]:.2f} to {all_[-1]:.2f})", flush=True)
        before_and_after_antt(name, words, threads, start=warm)
    fresh = f"{name}-edited-fresh"
    step(NEW, words, 1, [("report", str(PLACE / fresh))], start=warm)
    for threads in (1, 4):
        for nth in range(1 if name == "large" else 5):
            for memory in ("old", "forget", "new"):
                job = f"{name}-edited-{memory}-{threads}-{nth}"
                session(name, words, str(PLACE / f"{name}.loaded"), threads, [(job, "keep")], start=warm, memory=memory)
                same &= compare(job, job, fresh)
        profiles(name, words, threads, warm)
    return same


def main():
    PLACE.mkdir(exist_ok=True)
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir()
    (PLACE / "plan").write_text("")
    (PLACE / "none.loaded").write_text("")
    all_texts = texts()
    programs = {}
    all_texts["empty"] = "fn main() {}\n"
    for name in ("empty", "small", "proofs", "medium", "large"):
        text = all_texts["small" if name == "proofs" else name]
        if name == "proofs":
            source = WORK / "programs" / name
            (source / "src").mkdir(parents=True)
            (source / "proofs").mkdir()
            (source / "src/main.rt").write_text(text)
            (source / "proofs/Lib.antt").write_text(LIB)
        else:
            source = WORK / "programs" / f"{name}.rt"
            source.parent.mkdir(exist_ok=True)
            source.write_text(text)
        programs[name] = (source, commands(source))
    if OLD != NEW:
        adopt(programs["small"][1])
    same = True
    for name in ("empty", "small"):
        for threads in (1, 4):
            before_and_after_antt(name, programs[name][1], threads)
    for name in WANTED:
        source, words = programs[name]
        print(f"== {name}: {len(all_texts['small' if name == 'proofs' else name].splitlines())} lines", flush=True)
        for threads in (1, 4):
            for compiler in {OLD: "old", NEW: "new"}:
                all_ = sorted(step(compiler, words, threads)[0] for _ in range(1 if name == "large" else ROUNDS))
                print(f"   fresh, {'new' if compiler == NEW else 'old'} compiler, {threads} threads: {all_[len(all_) // 2]:.2f} s ({all_[0]:.2f} to {all_[-1]:.2f})", flush=True)
        fresh = f"{name}-fresh"
        plan = [("report", str(PLACE / fresh)), ("record", str(PLACE / f"{name}.loaded"))]
        seconds, mib, said, _ = step(NEW, words, 1, plan)
        print(f"   fresh and compared: {seconds:.2f} s, {mib} MiB;", "".join(it for it in said.splitlines() if it.startswith("a check of its own")))
        kinds = [line.split("\t", 1)[0] for line in (PLACE / f"{name}.loaded").read_text().splitlines()]
        print("   it loaded", ", ".join(f"{kinds.count(it)} {it}" for it in ("module", "opened", "item", "body")), flush=True)
        same &= edited(name, source, words) if name != "proofs" else True
        times = 1 if name == "large" else ROUNDS
        lists = [name]
        for loaded in lists:
            for threads in (1, 4):
                jobs = [(f"{name}-{nth}", "new") for nth in range(times)] + [(f"{name}-kept", "keep")]
                session(name, words, str(PLACE / f"{loaded}.loaded"), threads, jobs)
                for nth in sorted({0, times - 1}):
                    same &= compare(f"job {nth}", f"{name}-{nth}", fresh)
        if name != "proofs":
            continue
        # A job must not learn what another one stated.
        lib = source / "proofs/Lib.antt"
        texts_ = {"axiom": AXIOM, "both": f"{AXIOM}\n\n{USE}", "use": USE}
        for case, text in texts_.items():
            lib.write_text(LIB.replace("-- HERE", text))
            step(NEW, words, 1, [("report", str(PLACE / f"fresh-{case}"))], fails=True)
        lib.write_text(LIB)
        jobs = [("first", "new")]
        for nth, case in enumerate(("axiom", "use", "both", "use", "axiom")):
            jobs.append((f"{case}-{nth}", "keep" if nth % 2 else "new", "-- HERE", texts_[case].replace("\n", "\\n")))
        jobs += [("last", "new")]
        print(" isolation: a job that states a false lemma, then one that uses its name")
        session(name, words, str(PLACE / f"{name}.loaded"), 1, jobs)
        for job, *_ in jobs:
            same &= compare(job, job, f"fresh-{job.split('-')[0]}" if "-" in job else fresh)
        accepted = [job for job, *_ in jobs if result(job).startswith("accepted")]
        print("   accepted:", ", ".join(accepted))
        same &= accepted == ["first", "last"]
    print("all results are those of fresh steps" if same else "SOME RESULTS DIFFER")
    sys.exit(not same)


if __name__ == "__main__":
    main()
