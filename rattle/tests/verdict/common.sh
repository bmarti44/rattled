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

# What the script has to know of the compiler's target.
compiled_for=$(build/rattle --version | sed -nE 's/^[^,]* for ([a-z0-9_]+-[a-z0-9]+),.*/\1/p')
about=targets/$compiled_for/verdict.txt
of_target() { sed -nE "s/^$1: ?//p" "$about"; }

# This stands in front of Bazel. It adds a cache, so that only the first run takes long, and after the build it does
# what FAULT says, in the folder of the program's outputs.
cat > "$work/bin/bazelisk" << END
#!/bin/bash
set -euo pipefail
built=\${*: -1}
[[ " \$* " != *" build "* ]] || set -- "\$@" --disk_cache="$work/cache"
"$(command -v bazelisk)" "\$@"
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
  if FAULT=${3:-} "$work/copy/rattle/verdict.sh" "//$package" > "$work/output" 2> "$work/errors"; then
    echo "expected a refusal"
    cat "$work/output"
    exit 1
  fi
  tail -n 5 "$work/errors" | cut -c 1-1000
  cat "$work/output"
  tail -n 1 "$work/output" | grep "^NO VERDICT for //$package:$name: " | grep -qF -- "$1"
  if grep '^VERDICT' "$work/output"; then exit 1; fi
  [ -z "$2" ] || grep -qF -- "$2" "$work/errors"
  [ ! -e "build/verdicts/$package/$name.verdict" ]
}
