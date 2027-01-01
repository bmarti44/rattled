# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# shellcheck shell=bash

# What the longest tests here share: a clone of this repository, whose ../../verdict.sh they run, and what they expect of
# it. They are more than one, so that they can run side by side.

tree=$(realpath "$(dirname "$(realpath "$0")")/../../..")
work=$(realpath "$(mktemp -d "${TEST_TMPDIR:-${TMPDIR:-/tmp}}/verdict.XXXXXX")")
trap 'chmod -R u+w "$work"; rm -rf "$work"' EXIT
export HOME=${HOME:-$work} TMPDIR=$work

mkdir "$work/bin"
git clone -q "$tree" "$work/copy"
mkdir "$work/copy/rattle/build"
cp -L "$tree/rattle/build/rattle" "$work/copy/rattle/build"
[ ! -f "$tree/rattle/build/rattle.ordered" ] || cp -L "$tree/rattle/build/rattle.ordered" "$work/copy/rattle/build"
cd "$work/copy/rattle"
git config user.name "The verdict's test"
git config user.email test@example.invalid

own=$work # the folder with the copy and the output of the case that runs

# What the script has to know of the compiler's target.
compiled_for=$(build/rattle --version | sed -nE 's/^[^,]* for ([a-z0-9_]+-[a-z0-9]+),.*/\1/p')
about=targets/$compiled_for/verdict.txt
of_target() { sed -nE "s/^$1: ?//p" "$about"; }

# This stands in front of Bazel. It adds a cache, so that only the first run takes long, and after the build it does
# what FAULT says, in the folder of the program's outputs.
cache=$work/cache
startup=
modules=
if [[ ${part:-all} != all ]]; then
  # Each server lives for only a few commands. Have HotSpot use its quick compiler for them.
  startup=--host_jvm_args=-XX:TieredStopAtLevel=1
  cache=$verdict_cache
  if [[ $cache == "$VERDICT_TEST_CACHE/ours" && -d $VERDICT_TEST_CACHE/modules ]]; then
    modules=$VERDICT_TEST_CACHE/modules
  fi
fi
cat > "$work/bin/bazelisk" << END
#!/bin/bash
set -euo pipefail
built=\${*: -1}
[[ " \$* " != *" build "* ]] || set -- "\$@" --disk_cache="$cache"
# Only the final in-tree build sees the independently compared archives. The input
# key and the check with both kernels in verdict.sh remain the same.
if [[ -n "$modules" && " \$* " == *" --output_groups=+verdict "* ]]; then
  ln -s "$modules" build/run-steps
  set -- "\$@" --define=checked=run --define=shared=//library/core:core,//library/std:std --define=verdict_modules=yes
  [[ ! -e "$modules/../timed" ]] || set -- "\$@" --define=proof_times=on
fi
"$(command -v bazelisk)" $startup "\$@"
if [[ -n "$modules" && " \$* " == *" --output_groups=+verdict "* ]]; then
  for entry in "\${2#*=}"/execroot/_main/bazel-out/*/bin/library/{core,std}/*.record/*.{tar,taken}; do
    [[ ! -f \$entry ]] || printf '%s\n' "\${entry#*/bin/library/}" >> "$modules/../used"
  done
fi
if [ -n "\${FAULT:-}" ] && [[ " \$* " == *" --output_groups=+verdict "* ]]; then
  built=\${built#//}
  cd "\${2#*=}"/execroot/_main/bazel-out/*/bin/"\${built%:*}"
  chmod -R u+w ..
  eval "\$FAULT"
fi
END
chmod +x "$work/bin/bazelisk"
export PATH=$work/bin:$PATH

# gives TARGET WORDS: there is a verdict, whose statement has these words.
gives() {
  echo "== a verdict for $1"
  "$work/copy/rattle/verdict.sh" "$1" > "$work/output" 2> "$work/errors" || { cat "$work/errors" "$work/output"; exit 1; }
  cat "$work/output"
  head -n 1 "$work/output" | grep -qF "VERDICT for $1" && grep -qF -- "$2" "$work/output"
}

# refused WHY WORDS [FAULT]: there is no verdict, for this reason, after an error with these words. Nothing is left of
# the last one.
refused() {
  local name=${package##*/}
  echo "== no verdict: $1 ($2)"
  if FAULT=${3:-} "$own/copy/rattle/verdict.sh" "//$package" > "$own/output" 2> "$own/errors"; then
    echo "expected a refusal"
    cat "$own/output"
    exit 1
  fi
  tail -n 5 "$own/errors" | cut -c 1-1000
  cat "$own/output"
  tail -n 1 "$own/output" | grep "^NO VERDICT for //$package:$name: " | grep -qF -- "$1"
  if grep '^VERDICT' "$own/output"; then exit 1; fi
  [ -z "$2" ] || grep -qF -- "$2" "$own/errors"
  [ ! -e "build/verdicts/$package/$name.verdict" ]
}

# beside COMMAND...: runs a case beside others, in a copy of its own of the last commit. all_passed has to follow. Each run
# of the script has its own Bazel, so all that they share is the cache.
cases=0
at_once=$(($(nproc) < 16 ? 2 : 4))
beside() {
  while [ "$(jobs -rp | wc -l)" -ge $at_once ]; do wait -n || true; done
  cases=$((cases + 1))
  (
    own=$work/case-$cases
    git clone -q "$work/copy" "$own/copy"
    mkdir "$own/copy/rattle/build"
    cp "$work"/copy/rattle/build/rattle* "$own/copy/rattle/build"
    cd "$own/copy/rattle"
    "$@"
    rm -rf "$own/copy"
    touch "$own/passed"
  ) > "$work/said-$cases" 2>&1 &
}

# all_passed COUNT: so many cases ran beside each other, and each came to its end.
all_passed() {
  local it failed=
  wait
  for ((it = 1; it <= cases; it++)); do
    cat "$work/said-$it"
    [ -e "$work/case-$it/passed" ] || { echo "case $it of $cases failed" && failed=1; }
  done
  [ "$cases" = "$1" ] || { echo "$cases cases ran, and not $1" && failed=1; }
  [ -z "$failed" ]
}
