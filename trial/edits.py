#!/usr/bin/env python3
"""TRIAL. What an edit costs in a build with proofs, stage by stage, and what of it grows with the program.

    edits.py RATTLE OUT SIZE    RATTLE is the rattle/ folder of an unpacked release, OUT gets the raw files

SIZE is small (bodies.rs of tools/ci/speed), medium (all its programs once) or large (ten times), each with two functions
that have contracts, `low` and its caller `high`. The theorem step runs from nothing, then over the files that AnTT kept,
after each edit. Those files are warm: AnTT keeps records of single declarations only from its second proof in a folder on.
Each case is timed with one thread and with four. perf samples it once with one thread, with no call stacks, since code
that Rattle compiled has none. Each sample counts for the stage of its function's crate. Nothing else may use the machine.
"""

import collections
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

RATTLE, OUT = (Path(it).resolve() for it in sys.argv[1:3])
SIZE = sys.argv[3]
# "plain" is the same program without the dialect, as tools/ci/speed.py writes it: a confined crate.
FORM = sys.argv[4]
REAL = RATTLE / "build/rattle"
SPEED = Path(__file__).resolve().parent.parent / "tools/ci/speed"
WORK = Path("/tmp/edits")
ROUNDS = {"small": 3, "medium": 1, "large": 1}[SIZE]
RATE = 997
WRAPPER = f"""#!/bin/bash
printf '%s\\0' "$@" > "$ARGUMENTS/$1"
exec {REAL} "$@"
"""
ADDED = """
mod added {
    fn low(x: usize) -> usize
        requires { x < 100 }
        ensures { x < result }
    {
        // first
        x + 1
    }

    pub fn high(x: usize) -> usize
        requires { x < 100 }
        ensures { x < result }
    {
        low(x)
    }
}
"""
CALL = """    let count = std::env::args().count();
    if count < 100 && added::high(count) == 77 {
        return;
    }
"""
EDITS = {
    "nothing": None,
    "body": ("        x + 1\n", "        x + 2\n"),
    "contract": ("ensures { x < result }", "ensures { result ≡ x + 1 }"),
    "comment": ("// first", "// other"),
    "line above": ("#![dialect(Rust)]\n", "#![dialect(Rust)]\n// One more line.\n"),
    "body of 20 lines": ("sum += 0.5 * body.mass", "sum += 0.25 * body.mass"),
}


def said(*words, **more):
    done = subprocess.run([str(it) for it in words], capture_output=True, text=True, errors="replace", check=False, **more)
    if done.returncode:
        sys.exit(f"{' '.join(map(str, words))[:400]}\nstatus {done.returncode}\n{done.stdout[-3000:]}\n{done.stderr[-5000:]}")
    return done.stdout


def fresh(name):
    folder = WORK / name
    subprocess.run(["sudo", "rm", "-rf", str(folder)], check=True)
    folder.mkdir(parents=True)
    return folder


def program():
    names = sorted(it.stem for it in SPEED.glob("*.rs"))
    if SIZE == "small":
        text = (SPEED / "bodies.rs").read_text()
        head, body = text.split("pub fn main() {\n")
        text = head + "pub fn main() {\n" + CALL + body
    else:
        copies = 1 if SIZE == "medium" else 10
        modules = [f"{name}_{copy}" for copy in range(copies) for name in names]
        text = "".join(f"mod {it} {{\n{(SPEED / it.rpartition('_')[0]).with_suffix('.rs').read_text()}}}\n" for it in modules)
        calls = "".join(f"    if chosen == {number} {{\n        {it}::main();\n    }}\n" for number, it in enumerate(modules, 1))
        text += "fn main() {\n    let chosen = std::env::args().count();\n" + CALL + calls + "}\n"
    # The attribute of a crate comes behind its `//!` lines.
    head = re.match(r"((?://.*\n|\n)*)", text)[1] if SIZE == "small" else ""
    if FORM == "plain":
        text = re.sub(r"^( *).*// plain: (.*)$", r"\1\2", text, flags=re.MULTILINE)
        text = text.replace("fn main() {\n    let chosen", "#[unconfined]\nfn main() {\n    let chosen")
        return text + ADDED
    return head + "#![dialect(Rust)]\n" + text[len(head):] + ADDED


def placed(words, folder, threads):
    old = str(Path(words[words.index("--output") + 1]).parent) + "/"
    words = [f"{folder}/{it[len(old):]}" if it.startswith(old) else it for it in words]
    words[words.index("--threads") + 1] = str(threads)
    return words


def measure(words):
    numbers = WORK / "numbers"
    said("/usr/bin/time", "--quiet", "-f", "%e %U %S %M", "-o", numbers, REAL, *words)
    seconds, user, system, kib = map(float, numbers.read_text().split())
    return {"seconds": seconds, "processor": user + system, "mib": kib / 1024}


FRONT = """syntax resolve typeck types traits elaborate borrowck lower mir expansion driver engine body known macros tokens lexer parser
    mir_library codegen_interface evaluate interpreter solver unify patterns layout""".split()
STAGES = (
    ("kernel", r"antt_judge|antt_core"),
    ("reading and hashing", r"antt_bytes|known_logic|logic_hashes"),
    ("facade", r"antt_facade|rattle_shim_antt\w*|antt"),
    ("AnTT", r"antt_\w+"),
    ("generated proofs", r"proof_terms|derivation|drafts|prover::(generated|closures|instances|select)"),
    ("goals", r"statements|goals|descriptions|quote|levels|validation|prover"),
    ("front end", "|".join(FRONT)),
)


def stage(name):
    name = re.sub(r"^[<&]*(mut )?", "", name)
    if name.startswith("antt_appendvec::sha_ni"):
        return "reading and hashing"
    if "::" not in name and not name.startswith("rattle_shim"):
        return None
    for title, pattern in STAGES:
        if re.match(rf"(?:{pattern})(?:::|$)", name):
            return title
    return None


def profile(words, case, step):
    """Seconds by stage on one thread. What belongs to none, such as copying, goes to the stage before it in its thread."""
    data = WORK / "perf.data"
    subprocess.run(["sudo", "rm", "-f", str(data)], check=True)
    subprocess.run(["sudo", "--preserve-env", "perf", "record", "-q", "-F", str(RATE), "-o", str(data), "--", str(REAL), *words],
                   check=True, capture_output=True)
    text = subprocess.run(["sudo", "perf", "script", "--no-inline", "-i", str(data), "-F", "tid,time,ip,sym"], capture_output=True,
                          text=True, errors="replace", check=True).stdout
    target = OUT / f"{SIZE}.{step}.{case.replace(' ', '-')}.leaves.zst"
    subprocess.run(["zstd", "-q", "-f", "-o", str(target)], input=text.encode(), check=True)
    last, stages, own, first = {}, collections.Counter(), collections.Counter(), {}
    zero = end = None
    for line in text.splitlines():
        found = re.match(r"\s*(\d+)\s+(\d+\.\d+):\s+[0-9a-f]+ (.*)", line)
        if not found:
            continue
        thread, when, name = found[1], float(found[2]), found[3]
        zero = when if zero is None else zero
        end = when
        at = stage(name) or last.get(thread, "start and other")
        last[thread] = at
        stages[at] += 1
        first.setdefault(at, when - zero)
        own[re.sub(r"^[<&]*(mut )?", "", name).split("::")[0][:40]] += 1
    if zero is None:
        sys.exit(f"no sample was read from:\n{text[:1000]}")
    print(f"   {SIZE}, {step}, {case}, one thread under perf, {end - zero:.2f} s:",
          ", ".join(f"{it} {n / RATE:.2f} (from {first[it]:.2f})" for it, n in stages.most_common()))
    print("      crates:", ", ".join(f"{it} {n / RATE:.2f}" for it, n in own.most_common(45)), flush=True)
    return {"seconds": end - zero, "stages": {it: n / RATE for it, n in stages.items()}}


def made(folder, since):
    """AnTT's files that the step wrote, by the kind of module."""
    kinds, new, size = collections.Counter(), collections.Counter(), 0
    for it in folder.glob("*.cache/**/*.oantt"):
        if "records" in it.parts:
            continue
        kind = re.sub(r"\.piece'.*|\.oantt$", "", it.name)
        kinds[kind] += 1
        if it.stat().st_mtime > since:
            new[kind] += 1
            size += it.stat().st_size
    print(f"      files made: {sum(new.values())} of {sum(kinds.values())}, {size / 2**20:.1f} MiB:",
          ", ".join(f"{it} {n} of {kinds[it]}" for it, n in new.most_common(24)), flush=True)
    return [sum(new.values()), sum(kinds.values()), size]


def count_placed(folder, text):
    """Ends red unless the proofs of as many functions as expected are for any places."""
    names = set()
    for it in folder.rglob("*"):
        if it.is_file():
            names |= set(re.findall(rb"([A-Za-z_][A-Za-z0-9_-]*)-placed", it.read_bytes()))
    functions = len(re.findall(r"^ *(?:pub )?fn ", text, re.M))
    print(f"{SIZE}: {len(names)} functions of {functions} are proved for any places", flush=True)
    if len(names) < {"small": 1, "medium": 30, "large": 300}[SIZE]:
        sys.exit(f"too few functions used the form: {sorted(names)[:40]}")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(WORK, ignore_errors=True)
    (WORK / "rattle/build").mkdir(parents=True)
    shutil.copy(RATTLE / "rattle-run", WORK / "rattle/rattle-run")
    (WORK / "rattle/build/release").symlink_to(RATTLE / "build/release")
    wrapper = WORK / "rattle/build/rattle"
    wrapper.write_text(WRAPPER)
    wrapper.chmod(0o755)
    text = program()
    source = fresh("programs") / f"{SIZE}.rt"
    source.write_text(text)
    (OUT / source.name).write_text(text)
    print(f"{SIZE}: {len(text.splitlines())} lines, {len(re.findall(r'^ *(?:pub )?fn ', text, re.M))} functions", flush=True)
    folder = fresh("arguments")
    said(WORK / "rattle/rattle-run", "--output", folder / "made", source, env={**os.environ, "ARGUMENTS": str(folder)})
    steps = {step: (folder / step).read_text().split("\0")[:-1] for step in ("theorem", "verdict")}
    results = {}

    def run(case, step, folder, before):
        """`before` puts the folder into its state before each run."""
        own = {}
        for threads in (1, 4):
            samples = []
            for _ in range(ROUNDS):
                before()
                samples.append(measure(placed(steps[step], folder, threads)))
            middle = {it: statistics.median(one[it] for one in samples) for it in samples[0]}
            values = [it["seconds"] for it in samples]
            own[str(threads)] = samples
            print(f"{SIZE}, {step}, {case}, {threads} threads: {middle['seconds']:.2f} s ({min(values):.2f} to {max(values):.2f}), "
                  f"processor {middle['processor']:.2f} s, {middle['mib']:.0f} MiB", flush=True)
        before()
        mark = folder / "mark"
        mark.write_text("")
        own["stages"] = profile(placed(steps[step], folder, 1), case, step)
        subprocess.run(["sudo", "chown", "-R", str(os.getuid()), str(folder)], check=True)
        own["files"] = made(folder, mark.stat().st_mtime)
        results[f"{step}, {case}"] = own
        (OUT / f"{SIZE}.json").write_text(json.dumps(results))

    def without_verdict():
        subprocess.run(["sudo", "rm", "-rf", *map(str, folder.glob("*.verdict*"))], check=True)

    folder = fresh("session")
    line = "#![dialect(Rust)]\n"
    first = re.compile(r"(\n *(?:pub )?fn [^{;]*\{\n)")
    cases = {
        "nothing": lambda it: it,
        "a body": lambda it: it.replace("        x + 1\n", "        x + 2\n"),
        "a longer body": lambda it: it.replace("        x + 2\n", "        x + 2 + 0\n"),
        "a comment": lambda it: it.replace("        // first\n", "        // other\n").replace("        // other\n", "        // first \n"),
        "a line at the top": lambda it: it.replace(line, line + "// One more line.\n", 1),
        "a line in the first function": lambda it: first.sub(r"\1// One more line.\n", it, count=1),
        "a line in low": lambda it: it.replace("        // first \n", "        // first \n        // second\n"),
        "a line at the end": lambda it: it + "// One more line.\n",
        "a contract": lambda it: it.replace("ensures { x < result }\n    {\n        // first ", "ensures { result ≡ x + 2 }\n    {\n        // first "),
        "a new function at the end": lambda it: it + "fn last(x: usize) -> usize { x / 3 }\n",
        "nothing again": lambda it: it,
    }
    words = placed(steps["theorem"], folder, 4)
    words.insert(1, "--incremental")
    process = subprocess.Popen([str(REAL), *words], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)

    def memory():
        status = Path(f"/proc/{process.pid}/status").read_text()
        return [int(re.search(rf"{it}:\s+(\d+)", status)[1]) // 1024 for it in ("VmRSS", "VmHWM")]

    def answer(case, since):
        said_so = {}
        while True:
            got = process.stdout.readline()
            if not got:
                sys.exit(f"{SIZE}: the session ended at `{case}`, status {process.wait()}")
            got = got.rstrip("\n")
            if got in ("ok", "failed"):
                break
            title, _, names = got.partition(":")
            said_so[title] = names.split()
        seconds = time.monotonic() - since
        now, peak = memory()
        results[case] = {"seconds": seconds, "outcome": got, "mib": now, **said_so}
        (OUT / f"{SIZE}.json").write_text(json.dumps(results))
        print(f"{SIZE}, {case}: {got}, {seconds:.2f} s, made {len(said_so.get('made', []))}, "
              f"moved {len(said_so.get('moved', []))}, fixed {len(said_so.get('fixed', []))}, "
              f"again {len(said_so.get('again', []))}, holds {now} MiB, at most {peak} MiB", flush=True)
        for title in ("fixed", "again"):
            if said_so.get(title):
                print(f"   {title}: {' '.join(said_so[title][:80])}", flush=True)

    differ = []
    answer("the first check", time.monotonic())
    for case, change in cases.items():
        edited = change(text)
        if not case.startswith("nothing") and edited == text:
            sys.exit(f"no edit: {case}")
        text = edited
        source.write_text(text)
        since = time.monotonic()
        process.stdin.write("\n")
        process.stdin.flush()
        answer(case, since)
        if case.startswith("nothing") or case in ("a body", "a line at the top"):
            other = fresh("new")
            clean = placed(steps["theorem"], other, 4)
            print(f"   a new process from nothing: {measure(clean)['seconds']:.2f} s, "
                  f"over its files: {measure(clean)['seconds']:.2f} s", flush=True)
            name = Path(words[words.index("--output") + 1]).name
            if (folder / name).read_bytes() != (other / name).read_bytes():
                print(f"{SIZE}: the theorem after `{case}` isn't a new process's", flush=True)
                shutil.copy(folder / name, OUT / f"{SIZE}.{case.replace(' ', '-')}.session")
                shutil.copy(other / name, OUT / f"{SIZE}.{case.replace(' ', '-')}.new")
                differ.append(case)
    # The same edit many times: what the process holds may not grow.
    for turn in range({"small": 40, "medium": 12, "large": 4}[SIZE]):
        text = text.replace("x + 2 + 0\n", "x + 2\n") if turn % 2 == 0 else text.replace("        x + 2\n", "        x + 2 + 0\n")
        source.write_text(text)
        since = time.monotonic()
        process.stdin.write("\n")
        process.stdin.flush()
        answer(f"turn {turn + 1}", since)
    process.stdin.close()
    if process.wait():
        sys.exit("the session ended with an error")
    if differ:
        sys.exit(f"{SIZE}: other theorems after {differ}")


if __name__ == "__main__":
    main()
