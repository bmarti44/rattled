#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Exercise the recheck's types without a program. This trial does not recheck any executable.
set -euo pipefail
shopt -s inherit_errexit
root=$PWD/rattle
here=$root/bootstrap/recheck
source "$here/session.sh"
limits=(--step-limit 400000000000 --memory-limit 256GiB)
export JOBS=4 LC_ALL=C
"$root/bootstrap/mounts/generate.sh"
for system in linux macos; do
  target_name=aarch64-$system
  for loads in plain ordered; do
    echo "Checking $system $loads"
    work=$RUNNER_TEMP/$system-$loads
    "$here/for-target.sh" "$target_name" "$system" "$work/laid" "$loads"
    tree=$work/laid/rattle
    session "$work/relation"
    bash -n "$here/by-compiler/recheck.sh"
    sed -n '/^mkdir compiler$/,/^cp .* src\/Result.antt$/p' "$here/by-compiler/recheck.sh" > select
    source ./select
    for name in Crates Main Execution Result All; do echo "pub mod $name";done > src/Lib.antt
    cat > src/Crates.antt <<'END'
from RattleGuarantees.Crates use CrateCode
from std.List use List, []

abbrev pub value : List CrateCode
value = []
END
    cat > src/Main.antt <<'END'
from Prim.Native.Nat use ℕ
from RattleLanguage.Limits use CompilationConfig

abbrev pub limits : CompilationConfig
limits = record { max_type_depth = 128 }

abbrev pub main : ℕ
main = 0
END
    echo 'use Build.Result' > src/All.antt
    check build.cache src/All.antt
    echo "READ $system $loads"
    other=plain
    if [ "$loads" = plain ]; then other=ordered; fi
    cp "$here/by-compiler/$target_name.$other.antt" src/Execution.antt
    if ANTT_CACHE_DIR=$PWD/other.cache "$ANTT" check "${limits[@]}" src/All.antt > refused.log 2>&1; then
      echo "error: $system accepted $other in place of $loads" >&2
      exit 1
    fi
    head -c 600 < refused.log
    grep -Fq 'Result.antt' refused.log
    echo "REFUSED $system $other in place of $loads"
  done
done
