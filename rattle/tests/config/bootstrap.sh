#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# ../../bootstrap.sh has to refuse wrong arguments before it removes the last build, and to keep the last
# compiler if it fails.
set -euo pipefail

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work"/{bootstrap,build/stage5}
cp bootstrap.sh "$work"
echo 'build_antt() { exit 7; }' > "$work/bootstrap/steps.sh"
cp /bin/true "$work/compiler"
cp /bin/true "$work/build/stage5/rattle"
touch "$work"/{text,build/rattle}
cd "$work"

ends() {
  local expected=$1 status=0
  shift
  ./bootstrap.sh "$@" 2> said || status=$?
  if [ $status != "$expected" ]; then
    echo "bootstrap.sh $* ended with $status, not $expected:" >&2
    cat said >&2
    exit 1
  fi
}

for wrong in '' missing text build --help build/stage5/rattle; do
  ends 2 "$wrong"
done
ends 2 compiler compiler
grep -q '^usage: ' said
[ -e build/stage5/rattle ]

# With a right one the build begins.
ends 7 compiler
[ ! -e build/stage5/rattle ]
ends 7
[ -e build/rattle ]
