#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
set -eu -o pipefail
cd rattle
p=tests/unproved/kept_sessions.sh
cp "$p" "$RUNNER_TEMP/kept_sessions.orig"
for amount in 48 96 32; do
    echo "Edit in MiB $amount"
    python3 - "$RUNNER_TEMP/kept_sessions.orig" "$p" "$amount" <<'PY'
import sys
from pathlib import Path
s=Path(sys.argv[1]).read_text().replace('comment_bytes=$((48 << 20))','comment_bytes=$(('+sys.argv[3]+' << 20))')
s=s.replace('first_answer; meanwhile; idle_limit; newer_at_handover; blocked_partial; both_errors; different_notes','idle_limit')
s=s.replace('    for way in --incremental --watch; do\n        title="a save', '    return 0\n    for way in --incremental --watch; do\n        title="a save')
s=s.replace("        released_memory || fail",'''        echo "idle $way, limit $number"
        for i in {1..24}; do
            awk '/^(VmHWM|VmRSS|RssAnon|RssFile|VmSwap|Threads):/ { printf "%s %s ",$1,$2 } END { print "" }' "/proc/$server/status"
            sleep 0.1
        done
        released_memory || fail''')
s=s.replace('        before=$(does with)\n        if [[ $way == --watch ]]; then chmod 644 after-limit;', '''        before=$(does with)
        echo "before $way, limit $number"
        grep -E "^Vm(HWM|RSS|Swap):|^Rss(Anon|File):|^Threads:" /proc/$server/status
        if [[ $way == --watch ]]; then chmod 644 after-limit;''')
Path(sys.argv[2]).write_text(s)
PY
    time bazelisk test --norun_validations --nocache_test_results --test_output=all --noshow_progress //tests/unproved:first_answer_test || echo "Measured an out-of-bounds reading at $amount MiB"
done

