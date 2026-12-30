#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# for-target.sh TARGET LIBRARY FOLDER [plain|ordered]: lays out in FOLDER/rattle this tree as a compiler for that target has it, for the
# scripts here, which know only the shared folders. LIBRARY is the system that the code runs on, linux or macos. FOLDER has
# to be new or empty. Only ARM64 has a choice of load order. The default is plain.
#
# Each crate gets the files that bazel/instead.bzl would give it, `targets/chosen` leads to the target, and the BUILD files
# name what the crates need there.

set -euo pipefail
shopt -s inherit_errexit
target=$1 library=$2 loads=${4-plain}
case "$target/$loads" in
  */plain) ;;
  aarch64-linux/ordered | aarch64-macos/ordered) ;;
  *) echo "error: no load order $loads for $target" >&2; exit 1 ;;
esac
mkdir -p "$3"
out=$(realpath "$3")
cd "$(dirname "$0")/../.."
[ -e "targets/$target/src/Target.antt" ] || { echo "error: there is no target $target" >&2; exit 1; }

# What the target has of its own, and before it what its processor has (targets/table.bzl). x86-64 Linux has no table.
tables=()
if [ "$target" != x86_64-linux ]; then
  tables=("$PWD/targets/$target/table.bzl")
  while read -r processor; do tables=("$PWD/targets/$processor" "${tables[@]}"); done < <(
    sed -En 's|^load\("//targets:(cpu/[^"]*)".*|\1|p' "${tables[0]}")
  system=$(sed -En 's/^    system = "([^"]*)",$/\1/p' "${tables[-1]}")
fi
[ "$library" = linux ] || [ "$library" = "${system:-}" ] ||
  { echo "error: nothing runs on $library for $target" >&2; exit 1; }

[ -z "$(ls -A "$out")" ] || { echo "error: $out is not empty" >&2; exit 1; }
mkdir "$out/rattle"
for it in * .[!.]*; do
  case $it in
    bazel-* | build | '.[!.]*') ;;
    *) cp -RP "$it" "$out/rattle" ;;
  esac
done
for beside in antt x86-model; do ln -s "$(realpath "../$beside")" "$out/$beside"; done
cd "$out/rattle"
ln -sfn "$target" targets/chosen
# The library of the system's calls is written to stand in the place of Linux's.
if [ "$library" != linux ]; then
  rm -r logic/system/{src,antt-project.json}
  cp -R "targets/os/$library/calls"/{src,antt-project.json} logic/system
fi

folder() { sed 's|^//||; s|:.*||' <<< "$1"; }

# value NAME FILE: that attribute's string, if a line has it.
value() { sed -En "s/^ *$1 = \"([^\"]*)\".*/\1/p" "$2" | head -n 1; }

# strings NAME FILE: those of a list, which may take one line or many.
strings() { tr '\n' ' ' < "$2" | grep -oE "\b$1 = \[[^]]*\]" | grep -oE '"[^"]*"' | tr -d '"' || :; }

# entries PART: for each crate in that part of the tables, a line with the crate and what stands there for it.
entries() {
  local table
  for table in "${tables[@]}"; do
    sed -E 's/(^| )#.*//' "$table" | tr '\n' ' ' | { grep -oE "\b$1 = \{[^}]*\}" || :; } |
      { grep -oE '"[^"]*": *("[^"]*"|\[[^]]*\])' || :; } | sed -E 's/": */ /; s/[]",[]+/ /g'
  done
}

# lay PACKAGE FOLDER: does there what that package's `files_instead` says.
lay() {
  local rule=$1/BUILD.bazel over file
  # A generated file lies in no folder here. The end of this script makes the sources that a compiler's recheck reads.
  if grep -qE '^ *generated = ' "$rule" && ! grep -qE '"generated/src/[^"]*\.rt"' "$rule"; then
    echo "error: $1 has generated files that aren't sources, and this doesn't make them" >&2
    exit 1
  fi
  over=$(value over "$rule")
  [ -z "$over" ] || lay "$(folder "$over")" "$2"
  if grep -qE '^ *only = ' "$rule"; then
    (cd "$2" && find src specs lemmas proofs -type f 2> /dev/null || :) | grep -vxFf <(strings only "$rule") |
      while read -r file; do rm "$2/$file"; done
  fi
  strings without "$rule" | while read -r file; do rm "$2/$file"; done
  # A shared file may be a link to another project's, which has to stay as it is.
  (cd "$1" && find -L src specs lemmas proofs -type f 2> /dev/null || :) | while read -r file; do
    mkdir -p "$2/${file%/*}"
    rm -f "$2/$file"
    cp -L "$1/$file" "$2/$file"
  done
}

# Of several packages for a crate, the last one counts. A label may name the crate's folder alone.
{
  entries files
  [ "$library" = linux ] || entries files_where_it_runs
} | awk '{ sub(/:.*/, "", $1); last[$1] = $2 } END { for (crate in last) print crate, last[crate] }' | sort > laid-out
while read -r crate package; do lay "$(folder "$package")" "$(folder "$crate")"; done < laid-out
rm laid-out

# files_instead also takes one file by choice, by the target the compiler writes for even when it runs on Linux.
if [[ $target == aarch64-* ]]; then
  assembler=compiler/backend/x86/assembler
  orders=false
  if [ "$loads" = ordered ]; then
    orders=true
    case $target in
      aarch64-linux) lay targets/cpu/arm64/assembler/ordered "$assembler" ;;
      aarch64-macos) lay targets/cpu/arm64/assembler/barriers "$assembler" ;;
    esac
    sed -i '/^from std.Bool use Bool, false$/s/false/true/; /^fields-order-ORDERS_LOADS = false$/s/false/true/' \
      bootstrap/recheck/types/assembler-types.antt
  fi
  if ! grep -Fxq "pub const ORDERS_LOADS: bool = $orders;" "$assembler/src/fields/order.rt" ||
    ! grep -Fxq "fields-order-ORDERS_LOADS = $orders" bootstrap/recheck/types/assembler-types.antt; then
    echo "error: the assembler and the recheck disagree about load order for $target" >&2
    exit 1
  fi
fi

# A program of the target's own has only those files that differ from the shared program's.
{ grep -rl '^rattle_binary' --include=BUILD.bazel "targets/$target" || :; } | while read -r rule; do
  shared=$(folder "$(sed -En 's/^files_instead\(crate = "([^"]*)"\)$/\1/p' "$rule")")
  [ "$shared" ] || continue
  mv "${rule%/*}" own
  cp -RL "$shared" "${rule%/*}"
  lay own "${rule%/*}"
  cp own/BUILD.bazel "$rule"
  rm -r own
done

# steps.sh takes each line that begins with a label for a dependency.
# `on_x86` has some for x86-64 alone, and only another processor has a table.
holds=0
[ "${#tables[@]}" -gt 1 ] || holds=1
grep -rlE '\bon_x86\(\[' --include=BUILD.bazel library compiler targets | while read -r rule; do
  awk -v holds="$holds" '
    { text = text $0 "\n" }
    END {
      while (match(text, /on_x86\(\[[^]]*\]\)/)) {
        found = substr(text, RSTART, RLENGTH); before = substr(text, 1, RSTART - 1); after = substr(text, RSTART + RLENGTH)
        sub(/^[^[]*\[/, "", found); sub(/\]\)$/, "", found); gsub(/, */, ",\n", found)
        text = before "[\n" (holds ? found "\n" : "") "]" after
      }
      printf "%s", text
    }' "$rule" > rewritten
  cat rewritten > "$rule"
done
# Labels stand in other lists too, such as those of who may see a crate, and of a logic's libraries.
grep -rlE '^ *"//' --include=BUILD.bazel library compiler targets | while read -r rule; do
  awk '
    /^ *deps = / { inside = 1 }
    inside || !/^ *"\/\// { print }
    /\][^][]*$/ { inside = 0 }' "$rule" > rewritten
  cat rewritten > "$rule"
done
rm -f rewritten
# What a table adds goes to the end, where steps.sh finds it as well.
entries deps | while read -ra found; do
  printf '    "%s",\n' "${found[@]:1}" >> "$(folder "${found[0]}")/BUILD.bazel"
done

# The table of system calls is generated, as ../mounts/generate.sh does it.
(
  source bootstrap/steps.sh
  write_call_table build/call-table/src
)

# With this, `plain_build` names the calls that a proved program may make. Bazel has the same script make it.
if [ "$target" = aarch64-linux ]; then
  mkdir -p compiler/backend/build/plain/src/calls
  "targets/$target/plain-build/names.sh" targets/os/linux/calls/src/Table.antt > compiler/backend/build/plain/src/calls/names.rt
fi
