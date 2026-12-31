#!/usr/bin/env python3
"""restore.py TESTS WORK: an edit while a session that has just reached its limit restores the program, stopped in each look.

It needs the compiler with triggers.patch, in $RATTLE. `plant-over` has the session reach its limit right after it has put its
own program in place, and with `plant-old_order` it asks in the old order. A process builds the program then. After that all
looks go by the paths: the build's last one, the question about the first answer, and with the mend one more of its own.
Each ascends, so a smaller number begins the next."""
import os
import signal
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import takeover  # noqa: E402

core = Path(sys.argv[1]).absolute().parents[1] / "library/core/core"
check = takeover.Check(Path(sys.argv[2]).absolute(), Path(os.environ["RATTLE"]).absolute(), core)
check.edit("z.rt")
check.edit("a.rt")
Path("plant-over").touch()
bad = Counter()


def stop_in(look):
    """Stops it in that look after a process has built the program again."""
    known, changes, seen, number_of_look, mode, young = check.program(), 0, [], 0, 0o600, 0
    end = time.monotonic() + 60
    while time.monotonic() < end:
        now = time.monotonic()
        if changes < 2:
            if now - young > 1:
                mode ^= 0o100
                for it in takeover.LONG:
                    os.chmod(f"{it}.rt", mode)
                young = now
            if (found := check.program()) not in (None, known):
                known, changes = found, changes + 1
                end = min(end, now + 5) if changes == 2 else end
            continue
        number = takeover.reads(check.session.pid)
        if number is None or seen[-1:] == [number]:
            continue
        number_of_look += not seen or number < seen[-1]
        seen.append(number)
        if number_of_look == look and number not in (1, takeover.COUNT):
            check.session.send_signal(signal.SIGSTOP)
            time.sleep(0.005)
            number = takeover.reads(check.session.pid)
            if number is not None and number >= seen[-1]:
                return seen
            return None
        if number_of_look > look:
            return None
    return None


for order in ("old", "new"):
    if order == "old":
        Path("plant-old_order").touch()
    else:
        os.unlink("plant-old_order")
    for look in (1, 2, 3, 4):
        for name in ("a.rt", "z.rt"):
            for _ in range(10):
                subprocess.run([*check.command, *check.words], env=check.env, check=True, stderr=subprocess.DEVNULL)
                with open("said", "wb") as said:
                    check.session = subprocess.Popen([*check.command, "--watch", *check.words], env=check.env,
                                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=said, bufsize=0)
                assert check.answer(60) == "ok"
                seen = stop_in(look)
                if seen is None:
                    check.session.kill(), check.session.wait()
                    continue
                check.edit(name)
                check.session.send_signal(signal.SIGCONT)
                answers = [(check.answer(60), check.runs() == check.first + check.last)]
                while (it := check.answer(1)) is not None:
                    answers.append((it, check.runs() == check.first + check.last))
                good = answers == [("ok", True)]
                bad[order] += not good
                has_let_go = "has reached its limit" in Path("said").read_text()
                print(f"{order} order, look {look}, edit of {name}, read {seen}, let go {has_let_go}: {answers}{'' if good else '  WRONG'}", flush=True)
                check.session.kill(), check.session.wait()
                break
            else:
                print(f"{order} order, look {look}, edit of {name}: never stopped there", flush=True)
print("wrong:", dict(bad))
sys.exit(bad["new"] > 0 or bad["old"] == 0)
