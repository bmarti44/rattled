#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""TRIAL. What AnTT does in a theorem step for modules that didn't change: with its interface, and as an answer alone.

    unchanged.py OLD NEW [PROGRAM...]        as session.py, whose functions this uses

"answer" is a check of the same step that writes no interface and goes by AnTT's record of what was judged. "whole" is
the step as it is. Each is a copy of a process that holds the library, or a process of its own. All times of a copy count
from the fork. The files that a copy finds are those of the text before the edit, checked whole and then for an answer.
"""

import collections
import os
import re
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import session as s

BODY = "        x + 1\n"
CASES = {
    "nothing": None,
    "body": (BODY, "        x + 2\n"),
    "contract": ("ensures { x < result }", "ensures { result ≡ x + 1 }"),
    "line above": ("#![dialect(Rust)]\n", "#![dialect(Rust)]\n// One more line.\n"),
    "body of 20 lines": ("sum += 0.5 * body.mass", "sum += 0.25 * body.mass"),
    "false body": (BODY, "        x\n"),
}
REFUSED = {"false body"}
ROUNDS = {"small": 5, "medium": 3, "large": 3}
MARKS = re.compile(r"([A-Za-z' ]+) at (-?[0-9.]+)")


def marks(line):
    return [(what.strip(" ,"), float(at)) for what, at in MARKS.findall(line)]


def alone(mode):
    return [("answer", "alone")] if mode == "answer" else []


def in_a_copy(name, words, threads, mode, start, job, perf=None, parts=False):
    """The marks of one job in seconds from the fork, and what else it said."""
    plan = [("park", str(s.PLACE / f"{name}.loaded")), ("threads", str(threads)), ("memory", "forget"), *alone(mode)]
    plan += [("parts", "all")] if parts else []
    _, _, said, folder = s.step(s.NEW, words, 1, [*plan, ("job", job, "keep")], start=start, perf=perf, fails=True)
    ours = [line for line in said.splitlines() if line.startswith(f"job {job}: ")]
    if not ours:
        sys.exit(f"the copy {job} said nothing:\n{said[-6000:]}")
    return marks(ours[0]), said, folder


def on_its_own(words, threads, mode, start, job, parts=False):
    plan = [("report", str(s.PLACE / job)), ("threads", "1"), *alone(mode)]
    plan += [("parts", "all")] if parts else []
    seconds, mib, said, folder = s.step(s.NEW, words, threads, plan, start=start, fails=True)
    ours = [line for line in said.splitlines() if line.startswith("a check of its own")]
    found = marks(ours[0]) if ours else []
    return seconds, mib, dict(found), folder


def verdict(job):
    return s.result(job).splitlines()[0]


def split(job):
    """The lines of a report by kind: the interface, its parts, and the checked files."""
    interface, parts, files = None, {}, {}
    for line in s.result(job).splitlines():
        words = line.split()
        if words[0] == "interface":
            interface = words[1:]
        elif words[0] == "part":
            parts[words[1]] = (int(words[2]), words[3])
        elif words[0] == "file":
            files[" ".join(words[1:-2])] = (int(words[-2]), words[-1])
    return interface, parts, files


def moved(what, before, after):
    new = {it: size for it, (size, _) in after.items() if before.get(it) != after[it]}
    gone = [it for it in before if it not in after]
    print(f"      {what}: {len(new)} of {len(after)} are new or other ({sum(new.values()) / 1024:.0f} of {sum(it[0] for it in after.values()) / 1024:.0f} KiB), {len(gone)} gone")
    for it, size in sorted(new.items(), key=lambda it: -it[1])[:30]:
        print(f"         {it} {size}")


def table(title, rounds):
    """The middle of the rounds for each mark, as the time from the fork and since the mark before."""
    first = rounds[0]
    if any([it[0] for it in one] != [it[0] for it in first] for one in rounds):
        print(f"   {title}: the rounds have different marks")
        rounds = [first]
    last, words = 0.0, []
    for at, (what, _) in enumerate(first):
        now = statistics.median(one[at][1] for one in rounds)
        words.append(f"{what} {now:.3f} (+{now - last:.3f})")
        last = now
    ends = sorted(one[-1][1] for one in rounds)
    print(f"   {title}: {last:.3f} s ({ends[0]:.3f} to {ends[-1]:.3f}): {'; '.join(words)}", flush=True)
    return last


def debug(name, words, mode, start):
    """How each module came, by AnTT's own words."""
    os.environ["ANTT_CACHE_DEBUG"] = "1"
    _, said, _ = in_a_copy(name, words, 1, mode, start, f"{name}-debug")
    del os.environ["ANTT_CACHE_DEBUG"]
    kinds, some = collections.Counter(), collections.defaultdict(list)
    for line in said.splitlines():
        if not line.startswith("antt: cache: "):
            continue
        module, _, how = line[len("antt: cache: "):].partition(": ")
        kind = re.sub(r"[0-9]+", "N", re.sub(r"`[^`]*`|Rattle[^ ;,)]*", "M", how))[:110]
        kinds[kind] += 1
        some[kind].append(module)
    for kind, count in kinds.most_common(28):
        print(f"         {count:5} {kind}   {' '.join(some[kind][:6]) if count < 40 else ''}")


def profile(name, words, threads, mode, case, start):
    out = s.PLACE / "perf"
    out.mkdir(exist_ok=True)
    data = s.WORK / "perf.data"
    perf = ["perf", "record", "-q", "-m", "16M", "-F", "4000", "--call-graph", "fp", "-o", data, "--"]
    in_a_copy(name, words, threads, mode, start, f"{name}-perf", perf=perf)
    target = out / f"{name}.{case.replace(' ', '-')}.{mode}.{threads}.zst"
    s.run(["bash", "-c", f"perf script --no-inline -i {data} -F pid,tid,time,ip,sym 2> /dev/null | zstd -q -f -o {target}"])


def program(name, text):
    source = s.WORK / "programs" / f"{name}.rt"
    source.parent.mkdir(exist_ok=True)
    source.write_text(text)
    words = s.commands(source)
    if not (s.PLACE / "build").exists():
        s.adopt(words)
    print(f"== {name}: {len(text.splitlines())} lines", flush=True)
    s.step(s.NEW, words, 1, [("report", str(s.PLACE / f"{name}-first")), ("record", str(s.PLACE / f"{name}.loaded"))])
    # AnTT keeps records of single declarations only from its second proof in a folder on.
    folder, warm = s.WORK / "run", s.WORK / "warm"
    for it in (text.replace(BODY, "        x + 3\n"), text):
        source.write_text(it)
        s.step(s.NEW, words, 4, start=folder)
    on_its_own(words, 4, "answer", folder, f"{name}-0")
    print(f"   the first answer, over files with no record: {verdict(f'{name}-0')}")
    seconds, _, found, _ = on_its_own(words, 4, "answer", folder, f"{name}-1")
    print(f"   the second answer, a process of its own: {seconds:.2f} s; {found}")
    s.shutil.rmtree(warm, ignore_errors=True)
    s.run(["cp", "-a", folder, warm])
    same = True
    fresh = f"{name}-whole-nothing"
    on_its_own(words, 4, "whole", warm, fresh, parts=True)
    for case, edit in CASES.items():
        edited = text.replace(*edit, 1) if edit else text
        if edit and edited == text:
            print(f"   {case}: the program has no such place")
            continue
        source.write_text(edited)
        print(f" - {case}", flush=True)
        for threads in (4, 1):
            for mode in ("answer", "whole"):
                rounds = [in_a_copy(name, words, threads, mode, warm, f"{name}-job")[0] for _ in range(ROUNDS[name])]
                table(f"{mode}, a copy, {threads} threads", rounds)
                said = verdict(f"{name}-job")
                if said.startswith("accepted") == (case in REFUSED):
                    print(f"      WRONG: {said[:300]}")
                    same = False
                elif case in REFUSED:
                    print(f"      {said[:200]}")
            seconds, _, found, _ = on_its_own(words, threads, "answer", warm, f"{name}-own")
            print(f"   answer, a process of its own, {threads} threads: {seconds:.2f} s, {found.get('AnTT has returned', 0) - found.get('the facade begins', 0):.3f} in the facade up to AnTT's result")
        if case in REFUSED:
            continue
        # What a whole step makes over the files of an answer has to be what it makes without one.
        whole, after = f"{name}-whole-{case.replace(' ', '-')}", f"{name}-after"
        on_its_own(words, 4, "whole", warm, whole, parts=True)
        *_, left = in_a_copy(name, words, 4, "answer", warm, f"{name}-job")
        on_its_own(words, 4, "whole", left, after, parts=True)
        ours, theirs = split(after), split(whole)
        if ours[:2] != theirs[:2]:
            same = False
        print(f"      the interface over the files of the answer is {'the same' if ours[:2] == theirs[:2] else 'ANOTHER'}")
        before = split(fresh)
        print(f"      the interface is {'the same as' if before[0] == theirs[0] else 'other than'} before the edit")
        moved("parts", before[1], theirs[1])
        moved("checked files", {it: at for it, at in before[2].items() if it != "judged"}, theirs[2])
        debug(name, words, "answer", warm)
        if case in ("nothing", "body") and name != "small":
            for threads in (1, 4):
                for mode in ("answer", "whole"):
                    profile(name, words, threads, mode, case, warm)
    source.write_text(text)
    return same


def main():
    s.PLACE.mkdir(exist_ok=True)
    s.shutil.rmtree(s.WORK, ignore_errors=True)
    s.WORK.mkdir()
    (s.PLACE / "plan").write_text("")
    texts = s.texts()
    same = True
    for name in s.WANTED:
        same &= program(name, texts[name])
    print("all as it should be" if same else "SOMETHING IS NOT AS IT SHOULD BE")
    sys.exit(not same)


if __name__ == "__main__":
    main()
