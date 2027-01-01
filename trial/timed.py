#!/usr/bin/env python3
"""timed.py FILE: has kept_sessions.sh also print, on stderr, how long each wait took and how long it might have. Nothing
else changes: no limit, no check, and no process that the session or the test starts."""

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
    """    local word
    if read -r -t "$1" word <&"$output"; then echo "$word"; else echo none; fi
""",
    f"""    local word began=${{EPOCHREALTIME/[.,]/}}
    if read -r -t "$1" word <&"$output"; then echo "$word"; else word=none; echo none; fi
    echo "TOOK answer|{SINCE}|$1|$word|$title" >&2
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
# It looks 1500 times and sleeps for 20 ms after each, so half a minute is the least that it gives.
put(
    """        [[ $tries -lt 1500 ]] || { fail "this never came: $*"; return 0; }
    done
}
""",
    f"""        [[ $tries -lt 1500 ]] || {{ echo "TOOK until|{SINCE}|30|never: $*|$title" >&2; fail "this never came: $*"; return 0; }}
    done
    echo "TOOK until|{SINCE}|30|$*|$title" >&2
}}
""",
)
put(
    """    local end=$((SECONDS + 180))
    until is_at_rest; do
""",
    """    local end=$((SECONDS + 180)) began=${EPOCHREALTIME/[.,]/}
    until is_at_rest; do
""",
)
put(
    """            exit 1
        fi
        sleep 0.02
    done
}
""",
    f"""            exit 1
        fi
        sleep 0.02
    done
    echo "TOOK takeover|{SINCE}|180||$title" >&2
}}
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
