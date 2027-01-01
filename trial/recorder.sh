#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Stands where a test looks for the compiler. It runs the one that the file `compiler` names with the same words, and keeps what a theorem step
# printed, how it ended and the hash of what it wrote. A step that goes on for several requests, or that prints to a full
# disk, runs as it is. The tests compare the answers of the first kind with steps of their own, which are kept here.
here=${BASH_SOURCE[0]%/*}
real=$(< "$here/compiler")
as_it_is() { exec "$real" "$@"; }
[[ ${1:-} == theorem ]] || as_it_is "$@"
output=''
for ((at = 1; at <= $#; at++)); do
  [[ ${!at} != --incremental ]] || as_it_is "$@"
  if [[ ${!at} == --output ]]; then next=$((at + 1)) output=${!next:-}; fi
done
for stream in 1 2; do
  [[ $(/usr/bin/readlink "/proc/$$/fd/$stream") != /dev/full ]] || as_it_is "$@"
done
entry=$(/usr/bin/mktemp -d "$here/log/XXXXXXXXXX") || exit 99
printf '%s\0' "$@" > "$entry/words"
pwd > "$entry/folder"
status=0
"$real" "$@" > "$entry/said" 2> "$entry/errors" || status=$?
/bin/cat "$entry/said"
/bin/cat "$entry/errors" >&2
if [[ -f $output ]]; then /usr/bin/sha256sum < "$output" > "$entry/output"; fi
echo "$status" > "$entry/status"
exit "$status"
