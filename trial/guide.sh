#!/usr/bin/env bash
# By the Rattled project. Exercise a downloaded release without a network connection.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
cd "$HOME"
test "$(id -u)" != 0
test ! -d .local/share/rattled
export RATTLED_URL=file:///release
bash /release/install.sh
export PATH=$HOME/.local/bin:$PATH
description=$(rattle --version | sed -n '1p')
test "$description" = "rattled $VERSION for $(uname -m)-linux, commit $COMMIT"
echo "$description"
page="$HOME/.local/share/rattled/current/rattle/docs/FIRST_PROGRAM.md"
block() {
  awk -v want="$1" '/^```rattle/ { found++; show = (found == want); next } /^```/ { show=0 } show' "$page"
}
mkdir -p midpoint/src
source_file=midpoint/src/main.rt
block 1 > "$source_file"
sed '/^fn midpoint/,$d' "$source_file" > header
variant() {
  { cat header; block "$1"; } > "$source_file"
}
check() {
  local required=$1 words=$2 status=0
  shift 2
  echo "Trying $*"
  "$@" > answers 2> messages || status=$?
  cat messages answers
  echo "Status $status"
  if [[ $required == refused ]]; then
    [[ $status != 0 ]]
  else
    [[ $status == "$required" ]]
  fi
  grep -Fq -- "$words" messages
}
good() {
  check 0 "Only verdict.sh gives a verdict that counts." rattle-run midpoint
  [[ $(cat answers) == "$1" ]]
  if [[ $(uname -m) == aarch64 ]]; then
    grep -Fq 'note: the baseline generator compiled this program, and no optimization ran' messages
  fi
}
check 132 'attempt to add with overflow' rattle-run --unproved midpoint
check refused 'the goal is false for low = 255, high = 1' rattle-run midpoint
variant 2
good $'3\n150'
variant 3
check refused 'the goal is false for low = 1, high = 1' rattle-run midpoint
variant 4
good $'4\n150'
grep -Fq 'takes the proofs of an earlier run that still hold' messages
sed -i 's/midpoint(3, 5)/midpoint(5, 3)/' "$source_file"
check refused '⟦low ≤ high⟧ where low = 5, high = 3' rattle-run midpoint
variant 4
check refused 'allow(unproved_code)' rattle-run --unproved midpoint
rattle-run --output proved midpoint
rattle-run --disk-cache=off --output separate midpoint
cmp proved separate
[[ $(./proved) == $'4\n150' ]]
sha256sum proved
echo "PASS three stages with no network on $(uname -m), same output with the proof cache off"

