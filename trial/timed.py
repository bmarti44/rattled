#!/usr/bin/env python3
"""timed.py FROM TO: a copy of kept_sessions.sh that also prints how long each wait took and how long it might have, on stderr.

Nothing else changes: no limit, no check, and no process that the session or the test starts."""

import sys
from pathlib import Path

source, to = map(Path, sys.argv[1:])
text = source.read_text(encoding="utf-8")


def put(old, new):
    global text
    if text.count(old) != 1:
        raise SystemExit(f"{old!r} is there {text.count(old)} times")
    text = text.replace(old, new)


put(
    """    local word
    if read -r -t "$1" word <&"$output"; then echo "$word"; else echo none; fi
""",
    """    local word began=${EPOCHREALTIME/[.,]/}
    if read -r -t "$1" word <&"$output"; then echo "$word"; else word=none; echo none; fi
    echo "TOOK answer|$EPOCHREALTIME|$(((${EPOCHREALTIME/[.,]/} - began) / 1000))|${1}|$word|$title" >&2
""",
)
put(
    """    local tries=0
    until "$@"; do
""",
    """    local tries=0 began=${EPOCHREALTIME/[.,]/}
    until "$@"; do
""",
)
put(
    """        [[ $tries -lt 1500 ]] || { fail "this never came: $*"; return 0; }
    done
}
""",
    """        [[ $tries -lt 1500 ]] || { echo "TOOK until|$EPOCHREALTIME|$(((${EPOCHREALTIME/[.,]/} - began) / 1000))|$tries|never: $*|$title" >&2; fail "this never came: $*"; return 0; }
    done
    echo "TOOK until|$EPOCHREALTIME|$(((${EPOCHREALTIME/[.,]/} - began) / 1000))|$tries|$*|$title" >&2
}
""",
)
put(
    "total < limit && total - files < edit && total - files < cap) exit 0\n",
    """total < limit && total - files < edit && total - files < cap) {
                print "MARGIN peak " peak " limit " limit " held " held " file-backed " files > "/dev/stderr"
                exit 0
            }
""",
)
to.write_text(text, encoding="utf-8")
