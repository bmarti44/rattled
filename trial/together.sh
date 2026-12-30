#!/usr/bin/env bash
# By the Rattled project. Runs only in this trial. The final job checks both sets of results.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
export LC_ALL=C
lscpu | grep -E 'Model name|^CPU\(s\):'
tools/ci/use-antt
echo 'b5748367f93a87cfb3a3095b5e2fa537da777155d042b9cdbe4a694981168ffa  rattle/build/rattle' | sha256sum -c
if [[ $1 == record ]]; then test ! -d rattle/build/checked; else test -d rattle/build/checked; fi
/usr/bin/time -f "PROVE $1 %e elapsed" tools/ci/tests.py 1 1 \
 --cache_test_results=no "--define=checked=$1" //tests/programs:variants_test --test_env=VARIANTS=9/18
/usr/bin/time -f "LIST $1 %e elapsed" python3 trial/records.py "$1"
