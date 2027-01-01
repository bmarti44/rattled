#!/usr/bin/env python3
"""timed.py FILE: has kept_sessions.sh also print, on stderr, how long each wait took and how long it might have, and when each
save began after its build. Nothing else changes: no limit, no check, and no process that the session or the test starts."""

import sys
from pathlib import Path

path = Path(sys.argv[1])
text = path.read_text(encoding="utf-8")
SINCE = "$(((${EPOCHREALTIME/[.,]/} - began) / 1000))"


def put(old, new):
    global text
    if text.count(old) != 1:
        raise SystemExit(f"{old!r} is there {text.count(old)} times")
    text = text.replace(old, new)


put(
    """    local word= rest=
    if read""",
    """    local word= rest= began=${EPOCHREALTIME/[.,]/}
    if read""",
)
put(
    """        echo "$word"
    else
        echo none
    fi
""",
    f"""        echo "$word"
    else
        word=none
        echo none
    fi
    echo "TOOK answer|{SINCE}|${{1:-$patience}}|$word|$title" >&2
""",
)
put(
    """    local end=$((SECONDS + patience))
    until "$@"; do
        sleep 0.02
        [[ $SECONDS -lt $end ]] || { fail "this never came: $*"; return 0; }
    done
}
""",
    f"""    local end=$((SECONDS + patience)) began=${{EPOCHREALTIME/[.,]/}}
    until "$@"; do
        sleep 0.02
        [[ $SECONDS -lt $end ]] || {{ echo "TOOK until|{SINCE}|$patience|never: $*|$title" >&2; fail "this never came: $*"; return 0; }}
    done
    echo "TOOK until|{SINCE}|$patience|$*|$title" >&2
}}
""",
)
put(
    """    [[ " $* " != *' save '* ]] || in_time
    starts=$(all_started)
""",
    """    [[ " $* " != *' save '* ]] || in_time
    [[ ! -e with ]] || tail -n +$((starts + 1)) helpers | awk -v built="$(stat -c %.3Z with)" -v answered="$(< answered)" \\
        -v latest=$latest -v mode="$mode" -v title="$title" '$2 == "save" && mode == "--watch" {
        after = ($1 - built) * 1000; later = ($1 - answered) * 1000
        printf "TOOK save|%d|%s|%s|%s\\nTOOK later|%d|%s|%s|%s\\n", after, latest, $2, title, later, latest, $2, title }' >&2
    starts=$(all_started)
""",
)
put(
    """    if ! is_standing $helper || [[ $(lists kept | wc -l) -lt $1 ]]; then
""",
    """    echo "HELD $(lists kept | wc -l) wanted $1|$title" >&2
    if ! is_standing $helper || [[ $(lists kept | wc -l) -lt $1 ]]; then
""",
)
put(
    "total < limit && total - files < edit && total - files < cap) exit 0\n",
    """total < limit && total - files < edit && total - files < cap) {
                print "MARGIN peak " peak " limit " limit > "/dev/stderr"
                exit 0
            }
""",
)
path.write_text(text, encoding="utf-8")
