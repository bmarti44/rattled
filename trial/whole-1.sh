#!/bin/bash
# Stage 1 as today. Each process is noted, and one in 100 runs under perf.
source trial/prepare.sh
timed_antt
export PERF_EVERY=100 PERF_HZ=99
status=0
compile_with_antt build/stage1/bootstrap || status=$?
sha256sum build/stage1/bootstrap || true
echo "THE END with status $status"
