#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# run.sh PROGRAM: the program kills another process, and then itself. 137 is what a shell says of SIGKILL.
set -euo pipefail

sleep 60 &
"$1" $!
other=0
wait $! || other=$?

# The inner shell has a number of its own, which the program keeps.
itself=0
# shellcheck disable=SC2016
bash -c 'exec "$0" $$' "$1" || itself=$?

[ "$other $itself" = "137 137" ]
