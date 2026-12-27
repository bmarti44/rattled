#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# for-target.sh TARGET LIBRARY FOLDER: lays out in FOLDER/rattle this tree as a compiler for that target has it, for the
# scripts here, which know only the shared folders. LIBRARY is the system that the code runs on, linux or macos. FOLDER has
# to be new or empty.
#
# Each crate gets the files that bazel/instead.bzl would give it, `targets/chosen` leads to the target, and the BUILD files
# name what the crates need there.

set -euo pipefail
shopt -s inherit_errexit
target=$1 library=$2
mkdir -p "$3"
out=$(realpath "$3")
cd "$(dirname "$0")/../.."
[ -e "targets/$target/src/Target.antt" ] || { echo "error: there is no target $target" >&2; exit 1; }
case $target-$library in
  *-linux-linux | *-macos-linux | *-macos-macos) ;;
  *) echo "error: nothing runs on $library for $target" >&2; exit 1 ;;
esac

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

grep -rlE '^ *(arm64|macos) = "' --include=BUILD.bazel library compiler | sort > laid-out
while read -r rule; do
  package=
  [[ $target != aarch64-* ]] || package=$(value arm64 "$rule")
  if [[ $target = *-macos ]] && { [ "$library" = macos ] || ! grep -q 'macos_by = "library"' "$rule"; }; then
    own=$(value macos "$rule")
    package=${own:-$package}
  fi
  [ -z "$package" ] || lay "$(folder "$package")" "${rule%/*}"
done < laid-out
rm laid-out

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
case $target in
  aarch64-linux) holds='arm64 linux' ;;
  aarch64-macos) holds='arm64 macos' ;;
  *) holds='x86 linux' ;;
esac
grep -rlE '\bon_(x86|arm64|linux|macos)\(\[' --include=BUILD.bazel library compiler targets | while read -r rule; do
  awk -v is="$holds" '
    BEGIN { count = split(is, all, " "); for (i = 1; i <= count; i++) holds[all[i]] = 1 }
    { text = text $0 "\n" }
    END {
      while (match(text, /on_(x86|arm64|linux|macos)\(\[[^]]*\]\)/)) {
        found = substr(text, RSTART, RLENGTH); before = substr(text, 1, RSTART - 1); after = substr(text, RSTART + RLENGTH)
        name = found; sub(/^on_/, "", name); sub(/\(.*/, "", name)
        sub(/^[^[]*\[/, "", found); sub(/\]\)$/, "", found); gsub(/, */, ",\n", found)
        text = before "[\n" (name in holds ? found "\n" : "") "]" after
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
