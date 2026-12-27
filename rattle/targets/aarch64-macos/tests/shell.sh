#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# shell.sh TEST [ARGUMENT...]: runs a test on a Mac for ../../aarch64-linux/tests/run.py. The tests are written for GNU's
# tools and for a bash with `inherit_errexit`, and Apple's bash is version 3.2. So it takes both from Homebrew. Nothing
# that Bazel builds uses them.

homebrew=/opt/homebrew
for tool in coreutils findutils gawk gnu-sed grep; do
  PATH=$homebrew/opt/$tool/libexec/gnubin:$PATH
done
export PATH
read -r first < "$1"
[[ $first != '#!/bin/bash' ]] || exec "$homebrew/bin/bash" "$@"
exec "$@"
