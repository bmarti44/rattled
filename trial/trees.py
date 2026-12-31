#!/usr/bin/env python3
"""trees.py SCRIPTS CORE OUT: a tree with the tests of the folder SCRIPTS, whose sessions can have bad luck or a planted fault.

It also writes down when each process of a session begins, and what for. These come from the environment:
CASES           functions of the test to run in place of a whole target's, separated by `;`
LATE=SECONDS    the session gets no processor time for that long after its first answer. Linux stops it. On a Mac a stopped
                thread looks like one that waits, so there it gets the lowest priority, which needs other work beside it
SLOW=SECONDS    each comparison with a new process takes that much longer
PLANT=NAME      switches on one of the faults in plants.patch, for a compiler that has them"""

import shutil
import sys
from pathlib import Path

scripts, core, out = map(Path, sys.argv[1:])
tests, library = out / "tests/unproved", out / "library/core"
tests.mkdir(parents=True)
library.mkdir(parents=True)
for kind in ("rti", "rtc", "rtg", "rts"):
    (library / f"core.{kind}").symlink_to((core / f"core.{kind}").resolve())
shutil.copy(scripts / "kept_crates.sh", tests)
text = (scripts / "kept_sessions.sh").read_text()


def put(old, new):
    global text
    if text.count(old) != 1:
        raise SystemExit(f"{old!r} is there {text.count(old)} times")
    text = text.replace(old, new)


put("\ncase ${!#} in\n", '\nif [[ -n ${CASES-} ]]; then eval "$CASES"; else case ${!#} in\n')
put("\nesac\ntrap - EXIT\n", "\nesac; fi\ntrap - EXIT\n")
put("starts=0 input= output= server=", '[[ -z ${PLANT-} ]] || : > "plant-$PLANT"\nstarts=0 input= output= server=')
# A process has the words of its parent until it has become another program.
put("            print(it, flush=True)\n", """            print(it, flush=True)
            for _ in range(50):
                try:
                    words = open(f"/proc/{it}/cmdline").read().split("\\0")
                except OSError:
                    import subprocess
                    words = subprocess.run(["ps", "-ww", "-o", "command=", "-p", str(it)], capture_output=True, text=True).stdout.split()
                kind = [word.split(":")[0] for word in words if word.startswith("--for-session=")]
                if kind:
                    break
                time.sleep(0.001)
            print(f"{time.time():.3f} {it} {kind or words[:3]}", file=open("told", "a"), flush=True)
""")
put("started() {\n", 'started() {\n    echo "$(date +%s.%3N) started $1 asked in: $title" >> told\n')
put("edit() {\n", 'edit() {\n    echo "$(date +%s.%3N) edit in: $title" >> told\n')
# The time that a wait has got one place of its own later.
wait = next(it for it in ('"$1"', '"${1:-$patience}"') if f"read -r -t {it} word" in text)
put(f'    if read -r -t {wait} word <&"$output"; then echo "$word"; else echo none; fi\n', f"    if read -r -t {wait}" + ''' word <&"$output"; then echo "$word"; else word=none; echo none; fi
    [[ $word == none ]] || echo "$(date +%s.%3N) answered $word" >> told
    if [[ $word != none && -e is_first ]]; then
        rm is_first
        if [[ -n ${LATE-} ]]; then
            if [[ $(uname -s) == Darwin ]]; then slower=(/usr/sbin/taskpolicy -b -p) faster=(/usr/sbin/taskpolicy -B -p)
            else slower=(kill -STOP) faster=(kill -CONT); fi
            "${slower[@]}" $server
            # On a Mac a process that began meanwhile has the low priority too, and would keep it.
            (sleep $LATE; "${faster[@]}" $server
             [[ $(uname -s) != Darwin ]] || for it in $(pgrep -P $server); do "${faster[@]}" $it; done) > /dev/null 2>&1 &
        fi
    fi
''')
put('    echo >&"$input"\n}\n\nchildren()', '    : > is_first\n    echo >&"$input"\n}\n\nchildren()')
put("    run empty without --disk-cache=off\n    [[ $(< without.status) == 0 ]] || expected=failed\n",
    "    sleep ${SLOW:-0}\n    run empty without --disk-cache=off\n    [[ $(< without.status) == 0 ]] || expected=failed\n")
(tests / "kept_sessions.sh").write_text(text)
