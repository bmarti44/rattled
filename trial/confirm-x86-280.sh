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
time bazelisk test "${args[@]}" --runs_per_test=2 --local_test_jobs=1 |& tee ../readings.txt

