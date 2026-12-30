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
time bazelisk test "${args[@]}" 2>&1 |tee ../original.txt || status=$?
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
p.write_text(s)
PY
time bazelisk test "${args[@]}" 2>&1 | tee ../readings.txt || status=$?
exit "$status"
