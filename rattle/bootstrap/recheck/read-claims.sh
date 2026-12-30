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

# read_claims TARGET TREE PROGRAM...
read_claims() {
  local target=$1 tree=$2 program folder
  for program in "${@:3}"; do
    folder=$work/$target/$program
    mkdir -p "$folder" "$folder.cache"
    "$tree/bootstrap/recheck/claim.sh" "$program" "$folder"
    ANTT_CACHE_DIR=$folder.cache "$ANTT" check --step-limit 400000000000 --memory-limit 256GiB \
      "$folder/Claim/src/All.antt" > "$work/log" 2>&1 ||
      { cat "$work/log" >&2; echo "error: the recheck of $program for $target couldn't read its claim" >&2; exit 1; }
    echo "The claim of $program for $target can be read."
  done
}

mapfile -t programs < <(basename -s .antt "$here"/claims/*.antt)
read_claims x86_64-linux "$here/../.." "${programs[@]}"

"$here/for-target.sh" aarch64-linux linux "$work/linux"
read_claims aarch64-linux "$work/linux/rattle" "${programs[@]}"
# The small compiler runs on x86-64 Linux whatever it writes for, so for macOS its tree is another than the other programs'.
"$here/for-target.sh" aarch64-macos linux "$work/verified"
read_claims aarch64-macos "$work/verified/rattle" verified
"$here/for-target.sh" aarch64-macos macos "$work/others"
mapfile -t others < <(printf '%s\n' "${programs[@]}" | grep -vx verified)
read_claims aarch64-macos "$work/others/rattle" "${others[@]}"

# The small compiler for each ARM64 target has a different claim when its programs keep loads in order.
for system in linux macos; do
  "$here/for-target.sh" "aarch64-$system" linux "$work/$system-ordered" ordered
  read_claims "aarch64-$system-ordered" "$work/$system-ordered/rattle" verified
done
