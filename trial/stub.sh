#!/bin/bash
# stub.sh COMPILER STATUS TEXT: this compiler checks the logic, which needs AnTT. It has to end so and say that.
set -euo pipefail
compiler=$(realpath "$1") status=$2 text=$3
cd src/rattle
source bootstrap/steps.sh
hash_logic > build/logic.hashes
# The same libraries in the same order as hash_logic takes them.
options=()
while read -r folder library; do options+=(--logic "$library=$PWD/$folder/src"); done < <(
  sed -En '/name = "(compiler|stated)_logic"/,/^\)/ s|.*"//(.*)": "(.*)",|\1 \2|p' bazel/BUILD.bazel | grep . |
    sed 's|^antt:std|antt/lib|; s|^antt:native|antt/lib/native|; s|^antt:reals|antt/lib/reals|; s|^antt:|antt/port/|' |
    sed 's|^logic/linux/table|build/call-table|'
)
echo "$(wc -l < build/logic.hashes) libraries, ${#options[@]} words"
ended=0
timeout 60 "$compiler" logic --crate-name app --threads 4 --output build/logic.checked --logic-hashes build/logic.hashes "${options[@]}" > said 2>&1 || ended=$?
echo "it ended with $ended and said:"
head -c 2000 said
if [ "$ended" != "$status" ]; then echo "THAT ISN'T $status" >&2; exit 1; fi
if ! grep -qF "$text" said; then echo "IT DIDN'T SAY: $text" >&2; exit 1; fi
echo "AS EXPECTED"
