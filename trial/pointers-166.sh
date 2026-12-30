#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
#
# Ask for the files the pointer test needs, then measure its old dependency
# and check that the interface used by each test was the same.
set -euo pipefail
cd rattle
work=$(mktemp -d)
file=tests/unproved/BUILD.bazel
sha256sum build/rattle
lscpu | grep -E 'Model name|^CPU\(s\):'
for which in code previous; do
  if [[ $which == previous ]]; then
    git show 50b9d1988d970f4eb07c6d4ffe8e0f1124842e67:rattle/$file > "$file"
  fi
  echo "### $which"
  bazelisk clean >/dev/null
  /usr/bin/time -f "BUILD $which %e elapsed %U user %S system" \
    bazelisk test --noshow_progress --norun_validations --profile="$work/$which.gz" \
    --test_output=errors //tests/unproved:pointers_test
  sha256sum bazel-bin/library/core/core.rti | tee "$work/$which.rti"
done
diff "$work"/{code,previous}.rti
python3 - "$work" <<'PY'
from pathlib import Path
import gzip,json,sys
for it in ['code', 'previous']:
    data = json.load(gzip.open(Path(sys.argv[1],it+'.gz')))['traceEvents']
    checks = [e['name'] for e in data if e.get('cat')=='action processing' and 'Checking the theorem of' in e['name']]
    print(it, 'checked:',checks)
    assert bool(checks) == (it == 'previous')
PY
