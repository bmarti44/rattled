# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: a step says that its crate has a proof.

# What the scripts here share. Each sources it, with a scratch folder and each library's name and folder as arguments.
set -euo pipefail

work=$1
shift
libraries=()
while (($#)); do
  libraries+=(--logic "$1=$2")
  shift 2
done
logic=(--logic-hashes "$LOGIC_HASHES" "${libraries[@]}")
mkdir -p "$work"

# Trial: time each step of the compiler.
export REAL_RATTLE=$(realpath "$RATTLE") TIMES=$(realpath "$work")/times
cat > "$TIMES.sh" << 'TIMER'
#!/bin/bash
begin=$EPOCHREALTIME status=0
/usr/bin/time -q -f '%e %U %S %M' -o "$TIMES.$$" "$REAL_RATTLE" "$@" || status=$?
output=-
for ((i = 1; i < $#; i++)); do [ "${!i}" != --output ] || { i=$((i + 1)); output=${!i}; }; done
echo "TIME $begin $(tail -n 1 "$TIMES.$$") $status $1 ${output#"${TIMES%/*}/"} at ${AT:-}" >> "$TIMES"
rm "$TIMES.$$"
exit $status
TIMER
chmod +x "$TIMES.sh"
RATTLE=$TIMES.sh
echo "TIME $EPOCHREALTIME begin" >> "$TIMES"
trap 'echo "ENDED with $? at $EPOCHREALTIME"; cat "$TIMES"; times; exit 1' EXIT

# step STEP CRATE ARGUMENT..., where $library names the crates that count as the library's.
step() {
  AT="${BASH_LINENO[*]}" "$RATTLE" "$1" --crate-name "$2" --proved --library-crates "$library" --threads 8 --output "$work/$2.$1" "${@:3}"
}

# fails COMMAND...: it has to exit with 1, and not for a fault of the compiler's. Its errors go to $work/errors.
fails() {
  local status=0
  "$@" 2> "$work/errors" || status=$?
  [ $status = 1 ] && ! grep -q "compiler bug." "$work/errors"
}
