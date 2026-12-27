#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# read-claims.sh: lays out each program's claim, and has antt read it with the specs that it cites. That finds a crate that
# is missing from claims/PROGRAM.crates, which only a recheck would tell, hours later. It proves nothing of a program.

set -euo pipefail
shopt -s inherit_errexit
here=$(dirname "$(realpath "$0")")
export LC_ALL=C ANTT=${ANTT:-antt}
"$here/../mounts/generate.sh"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
for file in "$here"/claims/*.antt; do
  program=$(basename "$file" .antt)
  mkdir "$work/$program" "$work/$program.cache"
  "$here/claim.sh" "$program" "$work/$program"
  ANTT_CACHE_DIR=$work/$program.cache "$ANTT" check --step-limit 400000000000 --memory-limit 256GiB \
    "$work/$program/Claim/src/All.antt" > "$work/log" 2>&1 ||
    { cat "$work/log" >&2; echo "error: the recheck of $program couldn't read its claim" >&2; exit 1; }
  echo "The claim of $program can be read."
done
