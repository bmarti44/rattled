#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""TRIAL. The proof of one function, given to a loaded AnTT.

    one.py OLD NEW PROGRAM...        as unchanged.py, whose functions this uses

The definitions of `added::low` that its theorem rests on, and that an edit of its body reaches, get a piece of their own in
each generated library. The files are those of the text before the edit. A copy of a waiting process is then asked for the
piece with that one theorem. The waiting process holds, by the name of the list that it loads:
    library    what the copy needs of the library
    reached    and of the program's other modules
    all        all of the library and of the program's other modules that a whole check opens
It is meant to refuse a false body. Whole checks of the same folders follow, to compare.
"""

import re
import sys
from pathlib import Path

NAMES = sys.argv[3:]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import unchanged as u

s = u.s
APART = [("apart", "added", "low"), ("direct", "")]
ROUNDS = {"small": 7, "large": 5}


def lines_about_the_parent(said):
    return [it for it in said.splitlines() if it.startswith(("parent", "apart:", "direct:", "one:", "antt: parent"))]


DIRECT = [("direct", "")]


def compared(name, words, source, text, warm, what):
    """The other two kinds of check, over a parent that holds the library."""
    print(f" - {what}", flush=True)
    for case in ("nothing", "body", "body of 20 lines"):
        edit = u.CASES[case]
        source.write_text(text.replace(*edit, 1) if edit else text)
        if edit and edit[0] not in text:
            continue
        for threads in (4, 1):
            for mode in ("answer", "whole"):
                rounds = [u.in_a_copy(f"{name}-below", words, threads, mode, warm, "job")[0] for _ in range(3)]
                if not u.verdict("job").startswith("accepted"):
                    sys.exit(f"{case} has to pass: {u.verdict('job')[:500]}")
                u.table(f"{case}: {mode}, {threads} threads", rounds)


def program(name, text):
    source = s.WORK / "programs" / f"{name}.rt"
    source.parent.mkdir(exist_ok=True)
    source.write_text(text)
    words = s.commands(source)
    if not (s.PLACE / "build").exists():
        s.adopt(words)
    print(f"== {name}: {len(text.splitlines())} lines", flush=True)
    folder, warm = s.WORK / "run", s.WORK / "warm"
    # What a parent of a whole check loads: the library alone, as in the earlier trials.
    s.step(s.NEW, words, 4, [("report", str(s.PLACE / f"{name}-first")), ("record", str(s.PLACE / f"{name}-below.loaded"))])
    # As it is today, for comparison on this machine.
    s.step(s.NEW, words, 4)
    for it in (text.replace(u.BODY, "        x + 3\n"), text):
        source.write_text(it)
        s.step(s.NEW, words, 4, start=folder)
    u.alone = lambda mode: [("answer", "alone")] if mode == "answer" else []
    u.on_its_own(words, 4, "answer", folder, "ready")
    s.shutil.rmtree(warm, ignore_errors=True)
    s.run(["cp", "-a", folder, warm])
    compared(name, words, source, text, warm, "today")

    source.write_text(text)
    s.step(s.NEW, words, 4, DIRECT)
    for it in (text.replace(u.BODY, "        x + 3\n"), text):
        source.write_text(it)
        s.step(s.NEW, words, 4, DIRECT, start=folder)
    u.alone = lambda mode: [*DIRECT, *([("answer", "alone")] if mode == "answer" else [])]
    u.on_its_own(words, 4, "answer", folder, "ready")
    s.shutil.rmtree(warm, ignore_errors=True)
    s.run(["cp", "-a", folder, warm])
    compared(name, words, source, text, warm, "pieces imported directly")

    source.write_text(text)
    s.step(s.NEW, words, 4, APART)
    for it in (text.replace(u.BODY, "        x + 3\n"), text):
        source.write_text(it)
        _, _, said, _ = s.step(s.NEW, words, 4, APART, start=folder)
    print("\n".join("   " + it for it in lines_about_the_parent(said)))
    s.shutil.rmtree(warm, ignore_errors=True)
    s.run(["cp", "-a", folder, warm])
    same = True

    # What a parent could load, by checks of the edited text.
    source.write_text(text.replace(*u.CASES["body"], 1))
    u.alone = lambda mode: [*APART, *([("answer", "alone"), ("one", "")] if mode == "one" else [])]
    for mode, kind in (("one", "reached"), ("whole", "all")):
        listed = s.PLACE / f"{name}-{kind}.loaded"
        plan = [("report", str(s.PLACE / f"{name}-{mode}")), ("record", str(listed)), *u.alone(mode)]
        seconds, mib, said, _ = s.step(s.NEW, words, 4, plan, start=warm, fails=True)
        said_first = u.verdict(f"{name}-{mode}")
        print(f"   {mode}, a process of its own: {seconds:.2f} s, {mib} MiB; {said_first[:300]}")
        if not said_first.startswith("accepted"):
            print("\n".join(said.splitlines()[-30:]))
            sys.exit("the edited text has to pass")
        kinds = [line.split("\t", 1)[0] for line in listed.read_text().splitlines()]
        print("   it loaded", ", ".join(f"{kinds.count(it)} {it}" for it in ("module", "opened", "item", "body")), flush=True)
    own = f"Rattle-{name}-"
    lower = [it for it in (s.PLACE / f"{name}-reached.loaded").read_text().splitlines() if not it.split("\t")[1].startswith(own)]
    (s.PLACE / f"{name}-library.loaded").write_text("".join(f"{it}\n" for it in lower))

    for case in ("body", "false body"):
        source.write_text(text.replace(*u.CASES[case], 1))
        print(f" - {case}", flush=True)
        for kind in ("library", "reached", "all"):
            for threads in (4, 1):
                rounds = []
                for _ in range(ROUNDS[name]):
                    found, said, _ = u.in_a_copy(f"{name}-{kind}", words, threads, "one", warm, "job")
                    rounds.append(found)
                    if u.verdict("job").startswith("accepted") == (case in u.REFUSED):
                        print(f"      WRONG: {u.verdict('job')[:300]}")
                        same = False
                if threads == 4:
                    print("\n".join("      " + it[:400] for it in lines_about_the_parent(said) if it.startswith(("parent", "antt: parent"))))
                    print("\n".join("      " + it[:400] for it in said.splitlines() if it.startswith("job job:") and "KiB" in it))
                    print(f"      {u.verdict('job')[:200]}")
                u.table(f"{kind}, {threads} threads", rounds)
        if case == "body":
            print("      how the modules came, with all held:")
            u.debug(f"{name}-all", words, "one", warm)
            for kind in ("reached", "all"):
                u.profile(f"{name}-{kind}", words, 1, "one", "body", warm)
        if case == "body":
            u.profile(f"{name}-all", words, 4, "one", "body", warm)
    return same


def main():
    s.PLACE.mkdir(exist_ok=True)
    s.shutil.rmtree(s.WORK, ignore_errors=True)
    s.WORK.mkdir()
    (s.PLACE / "plan").write_text("")
    texts = s.texts()
    same = all([program(name, texts[name]) for name in NAMES])
    print("all as it should be" if same else "SOMETHING IS NOT AS IT SHOULD BE")
    sys.exit(not same)


main()
