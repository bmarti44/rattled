#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""TRIAL. Whether an edit costs less if a large module is divided into more pieces, and what that costs a step from nothing.

    pieces.py OLD NEW MOST...        as unchanged.py, for the large program, with each of these as the most pieces
"""

import sys
from pathlib import Path

MOST = sys.argv[3:]
sys.argv[3:] = ["large"]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import unchanged as u

s = u.s
CASES = ("nothing", "body", "body of 20 lines", "false body")


def main():
    s.PLACE.mkdir(exist_ok=True)
    s.shutil.rmtree(s.WORK, ignore_errors=True)
    s.WORK.mkdir()
    (s.PLACE / "plan").write_text("")
    text = s.texts()["large"]
    source = s.WORK / "programs/large.rt"
    source.parent.mkdir()
    source.write_text(text)
    words = s.commands(source)
    s.adopt(words)
    plain, own = u.alone, u.on_its_own
    same = True
    # The first is measured once more at the end, to show how far the machine drifts.
    for most in [*MOST, MOST[0]]:
        pieces = [("pieces", most)]
        u.alone = lambda mode: [*pieces, *plain(mode)]
        print(f"== at most {most} pieces", flush=True)
        source.write_text(text)
        for threads in (4, 1):
            seconds, mib, found, _ = own(words, threads, "whole", None, f"new-{most}")
            print(f"   from nothing, {threads} threads: {seconds:.2f} s, {found['AnTT has returned'] - found['the facade begins']:.2f} in the facade up to AnTT's result, {mib} MiB; {u.verdict(f'new-{most}')}", flush=True)
        _, _, files = u.split(f"new-{most}")
        needs = [size for it, (size, _) in files.items() if "-needs.piece" in it]
        print(f"   {len(files)} files, {sum(it[0] for it in files.values()) >> 20} MiB; {len(needs)} pieces of needs, the largest {max(needs) >> 10} KiB, the middle one {sorted(needs)[len(needs) // 2] >> 10} KiB")
        folder, warm = s.WORK / "run", s.WORK / "warm"
        s.step(s.NEW, words, 1, [*pieces, ("report", str(s.PLACE / "first")), ("record", str(s.PLACE / "large.loaded"))])
        for it in (text.replace(u.BODY, "        x + 3\n"), text):
            source.write_text(it)
            s.step(s.NEW, words, 4, pieces, start=folder)
        for _ in range(2):
            own(words, 4, "answer", folder, "ready")
        s.shutil.rmtree(warm, ignore_errors=True)
        s.run(["cp", "-a", folder, warm])
        own(words, 4, "whole", warm, "before", parts=True)
        for case in CASES:
            edit = u.CASES[case]
            source.write_text(text.replace(*edit, 1) if edit else text)
            print(f" - {case}")
            for threads in (4, 1):
                for mode in ("answer", "whole") if threads == 4 else ("answer",):
                    rounds = [u.in_a_copy("large", words, threads, mode, warm, "job")[0] for _ in range(3)]
                    u.table(f"{mode}, a copy, {threads} threads", rounds)
                    if u.verdict("job").startswith("accepted") == (case in u.REFUSED):
                        print(f"      WRONG: {u.verdict('job')[:300]}")
                        same = False
            if case in u.REFUSED:
                continue
            own(words, 4, "whole", warm, "whole", parts=True)
            *_, left = u.in_a_copy("large", words, 4, "answer", warm, "job")
            own(words, 4, "whole", left, "after", parts=True)
            is_same = u.split("after")[:2] == u.split("whole")[:2]
            same &= is_same
            print(f"      the interface over the files of the answer is {'the same' if is_same else 'ANOTHER'}")
            u.moved("checked files", u.split("before")[2], u.split("whole")[2])
            if case == "body":
                for threads in (1, 4):
                    u.profile("large", words, threads, "answer", f"body {most}", warm)
    print("all as it should be" if same else "SOMETHING IS NOT AS IT SHOULD BE")
    sys.exit(not same)


main()
