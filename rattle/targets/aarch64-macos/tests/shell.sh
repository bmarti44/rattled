#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# shell.sh TEST [ARGUMENT...]: runs a test on a Mac for ../../aarch64-linux/tests/run.py. The tests are written for GNU's
# tools and for a newer bash than Apple's, version 3.2. So it takes both from Homebrew. Nothing that Bazel builds uses them.

if [ -z "${BASH_ENV:-}" ]; then
  for tool in coreutils findutils gawk gnu-sed grep; do
    PATH=/opt/homebrew/opt/$tool/libexec/gnubin:$PATH
  done
  export PATH=/opt/homebrew/opt/bash/bin:$PATH BASH_ENV=$0
  exec "$@"
fi

# Each bash reads this file first, since $BASH_ENV names it. Apple's gives way to the other one before its first command,
# since only then `$0` and `$@` are the script's.
if [ "${BASH_VERSINFO[0]}" = 3 ]; then
  if [ -n "${BASH_EXECUTION_STRING+x}" ]; then
    trap 'exec /opt/homebrew/bin/bash -c "$BASH_EXECUTION_STRING" "$0" "$@"' DEBUG
  else
    trap '[ "$0" = "$BASH" ] || exec /opt/homebrew/bin/bash "$0" "$@"' DEBUG
  fi
fi
