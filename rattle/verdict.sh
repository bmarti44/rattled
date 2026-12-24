#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# verdict.sh //PACKAGE[:NAME]: says whether a program or a library of this repository has a verdict that counts.
#
# It builds the target and all below it from the last commit, with a copy of build/rattle and nothing of any other
# build. Then both of AnTT's kernels check again each file that the proof rests on. It ends with status 0 only if it
# prints VERDICT, and then leaves the executable and the verdict's lists in build/verdicts. While it runs, it takes
# about 10 GB in $TMPDIR.

set -euo pipefail
shopt -s inherit_errexit
export LC_ALL=C
unset X86_MODEL # it would put another model in place of this tree's

if [ $# != 1 ] || [[ ! $1 =~ ^//([A-Za-z0-9_./-]+)(:([A-Za-z0-9_.-]+))?$ || /$1/ == */../* ]]; then
  echo "NO VERDICT: usage: verdict.sh //PACKAGE[:NAME]"
  exit 2
fi
package=${BASH_REMATCH[1]} name=${BASH_REMATCH[3]:-${BASH_REMATCH[1]##*/}}
target=//$package:$name

cd "$(dirname "$(realpath "$0")")"
kept=$PWD/build/verdicts/$package/$name.verdict
rm -rf "$kept"
work=$(realpath "$(mktemp -d)")
copy=$work/copy/rattle

# No file of options counts, nor any cache but that of downloads, whose hashes Bazel checks.
bazel=("$(command -v bazelisk || echo bazel)" --ignore_all_rc_files --output_base="$work/bazel")
common=(--lockfile_mode=error --repo_contents_cache=)
options=("${common[@]}" --disk_cache= --remote_cache= --define checked=off --//bazel:rattle=//:bootstrapped
  --@rules_rust//rust/toolchain/channel=nightly --incompatible_strict_action_env --sandbox_default_allow_network=false
  --experimental_convenience_symlinks=ignore)

why="a command failed, and said why above"
refuse() {
  why=$1
  exit 1
}
end() {
  local status=$?
  [ ! -d "$work/bazel" ] || "${bazel[@]}" shutdown &> /dev/null || true
  { chmod -R u+w "$work" && rm -rf "$work"; } || true
  [ $status != 0 ] || exit 0
  rm -rf "$kept"
  echo "NO VERDICT for $target: $why"
  exit 1
}
trap end EXIT
trap 'refuse "it was stopped"' INT TERM HUP

# The commit is what is built, so nothing that is saved in this folder meanwhile can get in.
commit=$(git rev-parse HEAD) || refuse "it needs a git repository with a commit"
changes=$(git status --porcelain --untracked-files=normal ..)
if [ -n "$changes" ]; then
  echo "$changes" >&2
  refuse "some changes aren't in a commit, so commit them first"
fi
mkdir "$work/copy"
git -C .. archive "$commit" | tar -x -C "$work/copy"
# Git's settings and attributes can leave a file out of an archive, or change its line ends.
[ "$(git -C .. ls-tree -r "$commit" | wc -l)" = "$(find "$work/copy" ! -type d | wc -l)" ] &&
  diff -q <(git -C .. --no-replace-objects ls-tree -r "$commit" | awk '$1 ~ /^100/ { print $3 }') \
    <(cd "$work/copy" && find . -type f | sort | git hash-object --no-filters --stdin-paths) > /dev/null ||
  refuse "git archive gives other files than the commit has"
mkdir "$copy/build"
cp -L build/rattle "$copy/build" || refuse "it needs the compiler in build/rattle"
cd "$copy"

kind=$("${bazel[@]}" query "${common[@]}" --output=label_kind "$target") || refuse "Bazel finds no such target"
case $kind in
  "_binary rule "* | "_conditional_binary rule "*) program=$name ;;
  "_library rule "*) program=${name}_verdict ;;
  *) refuse "it is a ${kind% rule *}, and not a rattle_binary or a rattle_library" ;;
esac
"${bazel[@]}" build "${options[@]}" --norun_validations --output_groups=+verdict --build_event_publish_all_actions \
  --build_event_json_file="$work/events" "//$package:$program" @antt_src//:antt-core ||
  refuse "it doesn't build, or a proof of it fails"

root=$("${bazel[@]}" info "${options[@]}" execution_root)
made=$("${bazel[@]}" info "${options[@]}" bazel-bin)/$package/$program
core=$root/$("${bazel[@]}" cquery "${options[@]}" --output=files @antt_src//:antt-core)
[ -f "$made.verdict.rests_on" ] || refuse "it is built with \`proved = False\`"
mapfile -t rests_on < "$made.verdict.rests_on"

# If a step needs another attempt, AnTT checks what that accepts once more in a folder run-N inside the step's own, and
# the compiler's yes rests on that. antt-core reads only a folder's own files and long/, so it would check others. In
# a logic with a base, AnTT also keeps records/ and carried/, for its later steps. They repeat parts of checked files.
unread=$(cd "$root" && find -L "${rests_on[@]:1}" -mindepth 1 -maxdepth 1 -type d \
  ! -name long ! -name records ! -name carried) ||
  refuse "a folder that the proof rests on can't be read"
if [ -n "$unread" ]; then
  echo "$unread" >&2
  echo "AnTT seems to have needed another attempt at a step. Run this again, which starts from empty caches, or report it." >&2
  refuse "a step has files that the kernels don't read"
fi

# The compiler's list has each axiom's name and type. Here each gets a definition of that type, which the kernels check.
listed=$work/listed.core.antt
touch "$listed" "$listed.names"
if [ -f "$made.verdict.axioms" ]; then
  awk -v names="$listed.names" '
    /^axiom [^ ]+, in / { if (name) exit 1; name = substr($2, 1, length($2) - 1); start = "    axiom \"" name "\""; next }
    !name { next }
    index($0, start) == 1 && !count[name]++ {
      text = substr($0, length(start) + 1)
      levels = match(text, /^ \{[^}]*\}/) ? substr(text, 3, RLENGTH - 3) : ""
      gsub(/ /, ", ", levels)
      print "\"Listed." ++last "\"" text
      next
    }
    count[name] == 1 && /^    / { print; next }
    count[name] == 1 && /^$/ { finish(); next }
    { exit 1 }
    END { if (name && count[name] == 1) finish(); if (name) exit 1 }
    function finish() {
      print "\"Listed." last "\" = \"" name "\"" (levels ? " {" levels "}" : "") "\n"
      print name > names
      name = ""
    }' "$made.verdict.axioms" > "$listed" || refuse "its list of axioms can't be read"
fi

# AnTT's own library declares excluded middle and choice, so the files may have them. But the proof may rest on them
# only if they are listed.
allowed=$(printf 'Prim.Axiom.ac\nPrim.Axiom.lem\n' | sort -u - "$listed.names" | paste -sd,)
inputs=("${rests_on[@]:1}")
[ ! -s "$listed" ] || inputs+=("$listed")
cd "$root"
# A large proof is divided into pieces, and then one of those has the theorem. A wrong name would be refused.
theorem=$(grep -rahoE "Program\.piece'[0-9]+\.theorem" "${rests_on[-1]}" | sort -u || true)
"$core" --kernel both -j "$(nproc)" --step-limit 400000000000 --memory-limit 256GiB --arena-nodes 4000000000 \
  --allow-native-ext nat,char,string --allow-axioms "$allowed" --hashes --show "${theorem:-Program.theorem}" "${inputs[@]}" \
  > "$work/checked" || refuse "the kernels don't accept all that the proof rests on"
cd "$copy"
[ "$(grep -xE 'kernel: (new|proved)|passed' "$work/checked" | paste -sd,)" = "kernel: new,kernel: proved,passed" ] ||
  refuse "antt-core doesn't say that both kernels have passed"
used=$(sed -n 's/^-- it rests on .*; axioms: //p' "$work/checked" | tr -d '" ' | tr , '\n')
[ -n "$used" ] || refuse "antt-core doesn't say which axioms the proof rests on"
unlisted=$(grep -vxF -e none -f "$listed.names" <<< "$used" | paste -sd' ' || true)
[ -z "$unlisted" ] || refuse "the proof rests on axioms that aren't listed: $unlisted"

# All that the command claims is here.
hash_of() { sha256sum "$1" | cut -d' ' -f1; }
mkdir "$work/kept"
foreign=
for list in "$made".verdict.{axioms,left_out}; do
  [ ! -f "$list" ] || cp "$list" "$work/kept"
done
[ ! -f "$made.verdict.axioms" ] ||
  foreign=$(sed -n 's/^axiom \([^ ]*\), of the symbol .*/\1/p' "$made.verdict.axioms" | paste -sd' ')
notes=$(sed -nE '/"type":"RattleVerdict"/s|.*"stderr":\{[^}]*"uri":"file://([^"]*)".*|\1|p' "$work/events")
{
  echo "VERDICT for $target"
  echo "source: commit $commit"
  echo "compiler: SHA-256 $(hash_of "$root/${rests_on[0]}"), which may be of another commit, and isn't itself verified"
  if [ "$program" = "$name" ]; then
    cp "$made" "$work/kept/$name"
    echo "executable: $kept/$name, SHA-256 $(hash_of "$work/kept/$name")"
  else
    echo "executable: none, since the proof is of an empty program that links all of the library"
    echo "  Some of its contracts may be false for some callers. Only rely on them from a program with its own verdict."
  fi
  echo "proof: accepted by the compiler with its copy of AnTT, and then by both kernels of antt-core, with all"
  echo "  $(sed -n 's/^checked: //p' "$work/checked") of the files that it rests on. What it states is the compiler's word."
  axioms=$({ cat "$listed.names"; [ -z "$foreign" ] || echo "$foreign"; } | paste -sd' ')
  echo "axioms: ${axioms:-none}"
  [ -z "$foreign" ] || {
    echo "  Those with \`::\` are the contracts of foreign code, which the kernels didn't compare with the proof. It is only of"
    echo "  the program's MIR, so nothing is proved of the executable."
  }
  [ ! -f "$work/kept/$program.verdict.axioms" ] || echo "  $kept/$program.verdict.axioms says what is assumed"
  [ ! -f "$work/kept/$program.verdict.left_out" ] ||
    echo "left out: what the crates' own proofs don't cover, in $kept/$program.verdict.left_out"
  [ -z "$notes" ] || sed -n '/^note: this verdict is conditional/d; /^note: /p' "$notes"
  echo "docs/THREAT_MODEL.md says what this means, and what it trusts."
} > "$work/kept/$program.verdict.statement"
mkdir -p "$(dirname "$kept")"
statement=$(cat "$work/kept/$program.verdict.statement")
mv -T "$work/kept" "$kept" || refuse "another run for it ended meanwhile"
echo "$statement"
