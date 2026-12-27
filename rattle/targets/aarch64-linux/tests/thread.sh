#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# thread.sh TEST [ARGUMENT...]: runs a test for run.py, and fails if it starts a thread.

calls=$(mktemp)
trap 'rm -f "$calls"' EXIT
strace -f -qq --seccomp-bpf -e trace=clone,clone3 -e signal=none -o "$calls" "$@" || exit
! grep -q CLONE_THREAD "$calls"
