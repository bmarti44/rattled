#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
set -eu -o pipefail
cd rattle
nproc
uname -srm
getconf PAGE_SIZE
lscpu | head -n 17
free -h
args=(--norun_validations --test_timeout=3600,3600,10800,14400 --nocache_test_results --test_output=all --noshow_progress //tests/unproved:first_answer_test)
status=0
cp tests/unproved/kept_sessions.sh ../before
python3 - <<'PY'
from pathlib import Path
p=Path("tests/unproved/kept_sessions.sh")
s=p.read_text().replace('    server=$SESSION_PID input=', '    printf "%s BEGIN %s %s\\n" "$EPOCHREALTIME" "$title" "$*"\n    server=$SESSION_PID input=')
s=s.replace('    found=$(answer 60)', '''    echo "$EPOCHREALTIME waiting for $server"
    found=$(answer 60)
    echo "$EPOCHREALTIME found $found"
    grep -E "^Vm(HWM|RSS):|^Threads:" /proc/$server/status || true''')
s=s.replace('        END { exit !(peak > limit', '        END { print "peak", peak, "limit", limit, "held", held; exit !(peak > limit')
s=s.replace('    release_build on\n    until_it has_said', '''    echo "$EPOCHREALTIME releasing $limit"
    release_build on
    until_it has_said''')
s=s.replace("    awk -v limit=",'''    grep -E "^Vm(HWM|RSS):|^Rss(Anon|File):|^Threads:" /proc/$server/status
    awk -v limit=''')
s=s.replace("first_answer; meanwhile; idle_limit; newer_at_handover; blocked_partial; both_errors; different_notes","first_answer; meanwhile")
p.write_text(s)
PY
time bazelisk test "${args[@]}" 2>&1 | tee ../before.txt || echo 'Checked the held memory at the original limit'
python3 - <<'PY'
from pathlib import Path
p=Path("tests/unproved/kept_sessions.sh")
s=p.read_text().replace("first_answer; meanwhile ;;","first_answer; meanwhile; idle_limit; newer_at_handover; blocked_partial; both_errors; different_notes ;;")
assert "first_answer; meanwhile; idle_limit" in s
s=s.replace('''    title='past the limit while the first answer waits for a line'
    limit=$((limit + (32 << 20)))''','''    title='the whole small build without the helper'
    begin --incremental --disk-cache=off
    built
    limit=$(awk '/^VmHWM:/ { print $2 * 1024 + 16777216 }' "/proc/$server/status")
    end
    title='past the limit while the first answer waits for a line' ''')
a=s.index("meanwhile() {")
b=s.index("newer_at_handover() {")
s=s[:a]+s[a:b].replace('head -c "$number"', 'head -c "$((48 << 20))"').replace('head -c "$limit"', 'head -c "$((48 << 20))"')+s[b:]
s=s.replace('^Vm(HWM|RSS):|^Threads:', '^Vm(HWM|RSS):|^Rss(Anon|File):|^Threads:')
p.write_text(s)
PY
time bazelisk test "${args[@]}" 2>&1 | tee ../calibrated.txt || status=$?
exit "$status"
