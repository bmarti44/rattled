#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""TRIAL. A theorem step in three forms, in one binary on one machine: `today`, where a private module's pieces are its
children; `apart`, where they are in a library of their own; `direct`, where each item is also taken from its piece.

    direct.py OLD NEW [PROGRAM...]        as unchanged.py, whose functions this uses

`apart` and `direct` have to make the same interface, byte for byte. `today` has other names in it.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import unchanged as u

s = u.s
FORMS = {"today": [("form", "today")], "apart": [("form", "apart")], "direct": []}
OTHER = "    pub fn other{}(x: usize) -> usize\n        ensures {{ result ≡ x }}\n    {{\n        x\n    }}\n\n"
HIGH = "    pub fn high("
CASES = {
    "nothing": lambda text: text,
    "body": lambda text: text.replace(*u.CASES["body"], 1),
    "body of 20 lines": lambda text: text.replace(*u.CASES["body of 20 lines"], 1),
    "one function more": lambda text: text.replace(HIGH, OTHER.format("") + HIGH, 1),
    "forty functions more": lambda text: text.replace(HIGH, "".join(map(OTHER.format, range(40))) + HIGH, 1),
    "a function more, and a call": lambda text: text.replace(HIGH, OTHER.format("") + HIGH, 1).replace(u.BODY, "        other(x) + 1\n"),
    "false body": lambda text: text.replace(*u.CASES["false body"], 1),
}


def homes(name):
    pairs = [line.split(" ", 1) for line in (s.PLACE / name).read_text().splitlines()]
    return {(piece.split(".")[0], item): piece for piece, item in pairs}


def moved(name, before):
    now = homes(name)
    both = before.keys() & now.keys()
    return f"{sum(before[it] != now[it] for it in both)} of {len(both)} items are in another piece, {len(now.keys() - before.keys())} are new"


def plain(parts):
    return {name.replace("-'", ""): size for name, (size, _) in parts.items()}


def program(name, text):
    source = s.WORK / "programs" / f"{name}.rt"
    source.parent.mkdir(exist_ok=True)
    source.write_text(text)
    words = s.commands(source)
    if not (s.PLACE / "build").exists():
        s.adopt(words)
    print(f"== {name}: {len(text.splitlines())} lines", flush=True)
    made, same, before = {}, True, None
    for form, plan in FORMS.items():
        source.write_text(text)
        folder, warm = s.WORK / "run", s.WORK / f"warm-{form}"
        s.step(s.NEW, words, 4, [*plan, ("report", str(s.PLACE / f"{name}-first")), ("record", str(s.PLACE / f"{name}.loaded")), ("homes", str(s.PLACE / f"{name}-homes"))])
        before = homes(f"{name}-homes")
        for it in (text.replace(u.BODY, "        x + 3\n"), text):
            source.write_text(it)
            s.step(s.NEW, words, 4, plan, start=folder)
        u.alone = lambda mode, plan=plan: [*plan, *([("answer", "alone")] if mode == "answer" else [])]
        u.on_its_own(words, 4, "answer", folder, "ready")
        s.shutil.rmtree(warm, ignore_errors=True)
        s.run(["cp", "-a", folder, warm])
        print(f" - {form}: {len(set(before.values()))} pieces, {len(list(warm.rglob('*.oantt')))} checked files, {sum(it.stat().st_size for it in warm.rglob('*.oantt')) / 2**20:.1f} MiB", flush=True)
        for case, edit in CASES.items():
            edited = edit(text)
            if edited == text and case != "nothing":
                continue
            source.write_text(edited)
            for threads in (4, 1) if case in ("nothing", "body") else (4,):
                for mode in ("answer", "whole"):
                    rounds = [u.in_a_copy(name, words, threads, mode, warm, "job")[0] for _ in range(3)]
                    said = u.verdict("job")
                    u.table(f"{case}: {mode}, {threads} threads", rounds)
                    if said.startswith("accepted") == (case == "false body"):
                        print(f"      WRONG: {said[:500]}")
                        same = False
                    elif case == "false body" and mode == "whole":
                        print(f"      {said[:300]}")
            if case == "false body":
                continue
            job = f"{name}-{form}-{case.replace(' ', '-').replace(',', '')}"
            s.step(s.NEW, words, 4, [*plan, ("report", str(s.PLACE / job)), ("parts", "all"), ("homes", str(s.PLACE / "homes"))], start=warm, fails=True)
            print(f"      {moved('homes', before)}")
            made[form, case] = u.split(job)[:2]
    for case in CASES:
        if ("direct", case) not in made:
            continue
        today, apart, direct = (made[form, case] for form in FORMS)
        is_same = apart == direct and direct[0] is not None
        same &= is_same
        print(f"   {case}: the interfaces of `apart` and `direct` are {'the same' if is_same else 'DIFFERENT'}: {direct[0]}")
        ours, theirs = plain(today[1]), plain(direct[1])
        print(f"      against `today`: {today[0]}; {len(ours)} and {len(theirs)} parts; only there {sorted(ours.keys() - theirs.keys())[:5]}, only here {sorted(theirs.keys() - ours.keys())[:5]};"
              f" {sum(ours[it] == theirs[it] for it in ours.keys() & theirs.keys())} have the same size, {sum(ours.values())} and {sum(theirs.values())} bytes")
    source.write_text(text)
    return same


def main():
    s.PLACE.mkdir(exist_ok=True)
    s.shutil.rmtree(s.WORK, ignore_errors=True)
    s.WORK.mkdir()
    (s.PLACE / "plan").write_text("")
    texts = s.texts()
    same = all([program(name, texts[name]) for name in s.WANTED])
    print("all as it should be" if same else "SOMETHING IS NOT AS IT SHOULD BE")
    sys.exit(not same)


main()
