#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# verdict.sh //PACKAGE[:NAME], or //:NAME: says whether a program or a library has a verdict that counts.
#
# The target is in the Bazel module that you call this from, or else in this one. It builds the target and all below it
# from the last commit, with a copy of build/rattle and nothing of any other build. Then both of AnTT's kernels check
# again each file that the proof rests on. It ends with status 0 only if it prints VERDICT, and then leaves the
# executable and the verdict's lists in the module's build/verdicts. While it runs, it takes about 10 GB in $TMPDIR.

set -euo pipefail
if [ "$(uname -s)" = Darwin ]; then # its bash knows no inherit_errexit, and one of AnTT's kernels doesn't run there
  echo "NO VERDICT: a Mac can't give one. On x86-64 Linux this script does, also for a program for macOS"
  exit 1
fi
shopt -s inherit_errexit
export LC_ALL=C
unset X86_MODEL # it would put another model in place of this tree's
export BAZELISK_SKIP_WRAPPER=true # a module's own tools/bazel could add options

if [ $# != 1 ] || [[ ! $1 =~ ^//([A-Za-z0-9_./-]*)(:([A-Za-z0-9_.-]+))?$ || $1 == // || /${1/:/\/}/ == */../* ]]; then
  echo "NO VERDICT: usage: verdict.sh //PACKAGE[:NAME], or //:NAME"
  exit 2
fi
package=${BASH_REMATCH[1]} name=${BASH_REMATCH[3]:-${BASH_REMATCH[1]##*/}}
target=//$package:$name

here=$(dirname "$(realpath "$0")")
module=$(realpath .)
until [ -f "$module/MODULE.bazel" ] || [ "$module" = / ]; do module=$(dirname "$module"); done
[ "$module" != / ] || module=$here
kept=$module/build/verdicts/${package:+$package/}$name.verdict
rm -rf "$kept"
work=$(realpath "$(mktemp -d)") beside=

# No file of options counts, nor any cache but that of downloads, whose hashes Bazel checks.
start=("$(command -v bazelisk || echo bazel)" --ignore_all_rc_files)
bazel=("${start[@]}" --output_base="$work/bazel") checker=("${start[@]}" --output_base="$work/checker")
common=(--lockfile_mode=error --repo_contents_cache=)
options=("${common[@]}" --disk_cache= --remote_cache= --incompatible_strict_action_env
  --sandbox_default_allow_network=false --experimental_convenience_symlinks=ignore)

why="a command failed, and said why above"
refuse() {
  why=$1
  exit 1
}
end() {
  local status=$?
  [ ! -d "$work/bazel" ] || "${bazel[@]}" shutdown &> /dev/null || true
  [ ! -d "$work/checker" ] || "${checker[@]}" shutdown &> /dev/null || true
  { chmod -R u+w "$work" && rm -rf "$work"; } || true
  [ $status != 0 ] || exit 0
  rm -rf "$kept" ${beside:+"$beside"}
  echo "NO VERDICT for $target: $why"
  exit 1
}
trap end EXIT
trap 'refuse "it was stopped"' INT TERM HUP

# leads_out FOLDER TOP [OPTION...]: the links in the folder that lead out of TOP. The options are find's.
leads_out() {
  local it
  find "$1" "${@:3}" -type l -print0 | while IFS= read -rd '' it; do
    [[ $(realpath -m "$it") == "$2"/* ]] || echo "${it#"$1/"}"
  done | sort | paste -sd' '
}

# take FOLDER TO: copies the last commit of the folder's repository, and sets `top` and `commit`. The copy is what is
# built, so nothing that is saved meanwhile can get in.
take() {
  local changes files links
  mkdir "$2"
  if [ "$1" = "$here" ] && [ -f "$1/build/files" ]; then
    # A release has no repository, but what `git ls-tree` printed for its commit.
    top=$(dirname "$1") commit=$(sed 's/.*, commit //' "$1/build/VERSION") files=$1/build/files
    tar -c -C "$top" --exclude=./rattle/build . | tar -x -C "$2"
  else
    top=$(git -C "$1" rev-parse --show-toplevel) && commit=$(git -C "$top" rev-parse HEAD) ||
      refuse "it needs a git repository with a commit"
    changes=$(git -C "$top" status --porcelain --untracked-files=normal)
    if [ -n "$changes" ]; then
      echo "$changes" >&2
      refuse "some changes aren't in a commit, so commit them first"
    fi
    git -C "$top" archive "$commit" | tar -x -C "$2"
    files=$work/files
    git -C "$top" --no-replace-objects ls-tree -r "$commit" > "$files"
  fi
  # Git's settings and attributes can leave a file out of an archive, or change its line ends.
  [ "$(wc -l < "$files")" = "$(find "$2" ! -type d | wc -l)" ] &&
    diff -q <(awk '$1 ~ /^100/ { print $3 }' "$files") \
      <(cd "$2" && find . -type f | sort | git hash-object --no-filters --stdin-paths) > /dev/null ||
    refuse "a copy has other files than the commit"
  links=$(leads_out "$2" "$2")
  [ -z "$links" ] || refuse "a link in the commit leads to files that aren't: $links"
}

take "$here" "$work/rattled"
rattled=$work/rattled/rattle ours=$commit
mkdir "$rattled/build"
cp -L "$here/build/rattle" "$rattled/build" || refuse "it needs the compiler in build/rattle"

# What differs by target is in a file of its own, and only the compiler says which target it is.
target_of() { "$1" --version | sed -nE 's/^[^,]* for ([a-z0-9_]+-[a-z0-9]+),.*/\1/p'; }
compiled_for=$(target_of "$rattled/build/rattle")
[ -n "$compiled_for" ] || refuse "the compiler doesn't say which target it is for"
about=$rattled/targets/$compiled_for/verdict.txt
[ -f "$about" ] || refuse "the compiler is for $compiled_for, where this gives no verdict yet"
for key in file options processor system "starts programs"; do
  [ "$(grep -c "^$key:" "$about")" = 1 ] || refuse "targets/$compiled_for/verdict.txt has to say once: $key"
done
of_target() { sed -nE "s/^$1: ?//p" "$about"; }

cd "$rattled"
nightly=--@rules_rust//rust/toolchain/channel=nightly
of_checker=("${options[@]}" "$nightly")

# Another module's own rules and versions count, but not which Rattled it names.
if [ "$module" = "$here" ]; then
  options+=(--//bazel:rattle=//:bootstrapped "$nightly")
else
  take "$module" "$work/copy"
  cd "$work/copy${module#"$top"}"
  [ -f MODULE.bazel.lock ] || refuse "the commit has no MODULE.bazel.lock, which holds other modules to their versions"
  common+=(--override_module=rattle="$rattled")
  options+=(--override_module=rattle="$rattled" --@rattle//bazel:rattle=@rattle//:bootstrapped)
fi
read -ra for_target <<< "$(of_target options)"
options+=(--define checked=off "${for_target[@]}")
copy=$PWD in_order=

kind=$("${bazel[@]}" query "${common[@]}" --output=label_kind "$target") || refuse "Bazel finds no such target"
case $kind in
  "_binary rule "* | "_conditional_binary rule "*) program=$name ;;
  "_library rule "*)
    # The rules write this program for a proved library. Another one of that name would only speak for itself.
    program=${name}_verdict
    linked="$target intersect deps(attr(whole_crates, 1, //$package:$program), 1)"
    [ "$("${bazel[@]}" query "${common[@]}" "$linked" || true)" = "$target" ] ||
      refuse "no program links all of it, which takes a proved library without a dot in its name"
    ;;
  *) refuse "it is a ${kind% rule *}, and not a rattle_binary or a rattle_library" ;;
esac

# Bazel takes a module or a repository with a local path as it is there, and the lock file has no hash of it. It has
# loaded those of the crates by now, and the build may load more. Bazel's own tools and Java are the machine's.
all_from_commit() {
  local outside
  outside=$(leads_out "$work/bazel/external" "$work" ! -name bazel_tools ! -path '*/rules_java++toolchains+local_jdk/*')
  [ -z "$outside" ] || refuse "these come from a local path outside of the commit: $outside"
}
all_from_commit

# On ARM64 only a compiler whose programs load in order gives a verdict to one that can start a thread, and those
# are slower, so it is another compiler. The usual one says before any proof whether the program needs that. A wrong answer
# here can't give a wrong verdict: the last step of the build tests it again, and says which kind of program it made.
read -ra for_threads <<< "$(of_target "options with ordered loads")"
if [ "${#for_threads[@]}" != 0 ]; then
  "${bazel[@]}" build "${options[@]}" --norun_validations --output_groups=mir "//$package:$program" ||
    refuse "it doesn't build, or a proof of it fails"
  listed=$("${bazel[@]}" cquery "${options[@]}" --output=files --output_groups=mir "//$package:$program") ||
    refuse "Bazel doesn't say where the program's MIR is"
  mapfile -t mir <<< "$listed"
  (cd "$("${bazel[@]}" info "${options[@]}" execution_root)" &&
    "$rattled/build/rattle" refused --crate-name "${program%%.*}" --output "$work/refused" "${mir[@]}") ||
    refuse "the compiler doesn't say whether the program can start a thread"
  if grep -q " starts a thread, which a verdict by this compiler doesn't allow" "$work/refused"; then
    [ -f "$here/build/rattle.ordered" ] ||
      refuse "it can start a thread, which takes the compiler build/rattle.ordered, and there is none. No release has it. \
In a checkout, targets/$compiled_for/tests/whole.sh says how to make it"
    cp -L "$here/build/rattle.ordered" "$rattled/build/rattle"
    options+=("${for_threads[@]}")
  fi
fi

"${bazel[@]}" build "${options[@]}" --norun_validations --output_groups=+verdict --build_event_publish_all_actions \
  --build_event_json_file="$work/events" "//$package:$program" ||
  refuse "it doesn't build, or a proof of it fails"
all_from_commit

root=$("${bazel[@]}" info "${options[@]}" execution_root)
made=$("${bazel[@]}" info "${options[@]}" bazel-bin)/${package:+$package/}$program
[ -f "$made.verdict.rests_on" ] || refuse "it is built with \`proved = False\`"
# A compiler for another target proves less.
read -r at bytes <<< "$(of_target file)"
[ "$(od -An -v -tx1 -j"$at" -N$((${#bytes} / 2)) "$made" | tr -d ' \n')" = "$bytes" ] ||
  refuse "its executable isn't one for $compiled_for"
# A compiler can be built in a way that no theorem covers, and then its last step says so. Bazel's event of a step names a
# file of messages exactly if there were some. Another program that wrote a part of the source has such a step too.
step=$(grep '"type":"RattleVerdict"' "$work/events" | grep -F "\"primaryOutput\":\"${made#"$root/"}.verdict\"") ||
  refuse "Bazel doesn't say that the step for the verdict ran"
notes=
if [[ $step == *'"stderr":'* ]]; then
  notes=$(sed -nE 's|.*"stderr":\{[^}]*"uri":"file://([^"]*)".*|\1|p' <<< "$step")
  [ -r "$notes" ] || refuse "what the compiler said can't be read"
  ! grep -q "^note: this is no verdict" "$notes" || refuse "the compiler says that this is no verdict"
  ! grep -q "^note: the program loads in order, " "$notes" || in_order=" with ordered loads"
fi
mapfile -t rests_on < "$made.verdict.rests_on"
# What the rules of the program and of the crates in it chose. No option can, since this command takes none.
settings=$(sed 's/^/  /' "$made.verdict.settings") || refuse "the rules don't say which settings the crates have"
[ "$module" = "$here" ] || [[ ${rests_on[0]} == */external/rattle+/rattle ]] || refuse "its rules are of another Rattled"
[ "$(target_of "$root/${rests_on[0]}")" = "$compiled_for" ] || refuse "another compiler built it"

# If a step needs another attempt, AnTT checks what that accepts once more in a folder run-N inside the step's own, and
# the compiler's yes rests on that. antt-core reads only a folder's own files and long/, so it would check others. In
# a logic with a base, AnTT also keeps records/ and carried/, for its later steps. They repeat parts of checked files.
unread=$(cd "$root" && find -L "${rests_on[@]:1}" -mindepth 1 -maxdepth 1 -type d \
  ! -name long ! -name records ! -name carried) ||
  refuse "a folder that the proof rests on can't be read"
if [ -n "$unread" ]; then
  echo "$unread" >&2
  echo "AnTT seems to have needed another attempt at a step. Please report it." >&2
  refuse "a step has files that the kernels don't read"
fi

# A step can be told to leave no files of the modules that it checked, and then its folder says so.
unfiled=$(cd "$root" && find -L "${rests_on[@]:1}" -mindepth 1 -maxdepth 1 -name no-module-files) ||
  refuse "a folder that the proof rests on can't be read"
[ -z "$unfiled" ] || refuse "a step left no module files, so the kernels have nothing to check: ${unfiled//$'\n'/ }"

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
# The checker is built in our own module, which chooses its Rust compiler. All that can be refused without it already is. A
# second try helps if a download failed, and the program's proofs would be lost with it.
"${bazel[@]}" shutdown
cd "$rattled"
"${checker[@]}" build "${of_checker[@]}" @antt_src//:antt-core ||
  "${checker[@]}" build "${of_checker[@]}" @antt_src//:antt-core || refuse "antt-core doesn't build"
core=$("${checker[@]}" info "${of_checker[@]}" execution_root)/$("${checker[@]}" cquery "${of_checker[@]}" \
  --output=files @antt_src//:antt-core)
"${checker[@]}" shutdown

cd "$root"
# A large proof is divided into pieces, and then one of those has the theorem. A wrong name would be refused.
theorem=$(grep -rahoE "Program\.piece'[0-9]+\.theorem" "${rests_on[-1]}" | sort -u || true)
status=0
"$core" --kernel both -j "$(nproc)" --step-limit 400000000000 --memory-limit 256GiB --arena-nodes 4000000000 \
  --allow-native-ext nat,char,string --allow-axioms "$allowed" --show "${theorem:-Program.theorem}" "${inputs[@]}" \
  > "$work/checked" 2> "$work/said" || status=$?
cat "$work/said" >&2
if [ $status = 3 ] && grep -q '^antt-core: all was accepted, but these are too large to print, so their content hashes' "$work/said"; then
  echo passed >> "$work/checked" # a large table, for example
elif [ $status != 0 ]; then
  refuse "the kernels don't accept all that the proof rests on"
fi
cd "$copy"
[ "$(grep -xE 'kernel: (new|proved)|passed' "$work/checked" | paste -sd,)" = "kernel: new,kernel: proved,passed" ] ||
  refuse "antt-core doesn't say that both kernels have passed"
used=$(sed -n 's/^-- it rests on .*; axioms: //p' "$work/checked" | tr -d '" ' | tr , '\n')
[ -n "$used" ] || refuse "antt-core doesn't say which axioms the proof rests on"
unlisted=$(grep -vxF -e none -f "$listed.names" <<< "$used" | paste -sd' ' || true)
[ -z "$unlisted" ] || refuse "the proof rests on axioms that aren't listed: $unlisted"

# The theorem's statement, with each definition that it goes through, as the kernels have it. The logic's own are as
# hashes, by name, but for the record of the target. The program's code isn't there: the promise is about it, so a change
# to it alone changes at most the list of crates in the last definition.
mkdir "$work/kept" "$work/parts"
claim=$work/kept/$program.verdict.claim
awk -v RS= -v parts="$work/parts/" -v names="$work/names" '
  /^native extensions enabled: / { reading = 1; next }
  !reading { next }
  { sub(/\n-- it rests on .*/, ""); match($0, /"[^"]*"/); name = substr($0, RSTART, RLENGTH) }
  name ~ /^"Quoted-/ { next }
  index($0, name " : \"RattleLanguage.Target.Target\"\n") == 1 { print $0 "\n"; next }
  name ~ /^"(Prim|native|std|Rattle[A-Z][A-Za-z]*)\./ {
    file = parts sprintf("%06d", ++last)
    print > file
    close(file)
    print name > names
    next
  }
  { print $0 "\n" }' "$work/checked" > "$claim"
paste -d' ' <(cd "$work/parts" && sha256sum ./* | cut -d' ' -f1) "$work/names" | sort -k2 >> "$claim"
grep -q '^"[^"]*" : "RattleLanguage\.Target\.Target"$' "$claim" || refuse "the theorem names no target"

promised="no undefined behavior" open="a wrong answer"
main=$(grep -E "^\"Rattle-${name%%.*}-contracts\.main-guarantee(\.@abbrev)?\" = .* record \{always = " "$claim" || true)
io=
if [[ $main == *'{always = "RattleGuarantees.Guarantee.NoIo"'* ]]; then io=", no input or output"; fi
if [[ $main == *'; may_panic = "std.Bool.false"'* ]]; then
  promised+="$io, no panic"
else
  promised+=${io:+$io but what a panic prints} open+=", a panic"
fi
if [[ $main == *'; total = "std.Option.some"'* ]]; then
  promised+=", an end if each thread gets its turns, every write is eventually seen and the calls do what its contract assumes"
else
  open+=", a run without an end"
fi

# All that the command claims is here.
hash_of() { sha256sum "$1" | cut -d' ' -f1; }
foreign=
for list in "$made".verdict.{axioms,left_out}; do
  [ ! -f "$list" ] || cp "$list" "$work/kept"
done
[ ! -f "$made.verdict.axioms" ] ||
  foreign=$(sed -n 's/^axiom \([^ ]*\), of the symbol .*/\1/p' "$made.verdict.axioms" | paste -sd' ')
of=", if the machine does what docs/THREAT_MODEL.md assumes"
[ -z "$foreign" ] || of=" of its intermediate code (MIR), if the foreign code does what its contracts say"
{
  echo "VERDICT for $target"
  echo "source: commit $commit"
  [ "$module" = "$here" ] || echo "library, logic and rules: Rattled's, commit $ours"
  echo "compiler: SHA-256 $(hash_of "$root/${rests_on[0]}"), which may be of another commit, and isn't itself verified"
  echo "target: $compiled_for, as the compiler says, and the formal claim has its record"
  if [ "$program" = "$name" ]; then
    cp "$made" "$work/kept/$name"
    echo "executable: $kept/$name, SHA-256 $(hash_of "$work/kept/$name")"
    echo "promised of each run$of: $promised, and what \`main\`'s contract says"
    echo "  $kept/$program.verdict.claim is the formal claim, with shared definitions as hashes and without the program's code."
    echo "  What it leaves open can happen, such as $open or a full stack."
    [ -n "$foreign" ] || {
      echo "  A run that can't go on for lack of stack or memory ends with status 133 and no message, or $(of_target system) kills it (status 137). Then \`ensures\` promises nothing."
    }
    # Each start is a system call. The code can't tell, as an optimized program has the routines of all calls.
    [ -n "$io" ] || [ "$(of_target "starts programs")" = no ] || {
      echo "other programs: it may start some, unless \`main\`'s contract rules that out. Nothing is promised of those, and we"
      echo "  assume that they don't harm this one."
    }
    of_target page
    [ -z "$in_order" ] || of_target "page$in_order"
  else
    echo "executable: none, since the proof is of an empty program that links all of the library"
    echo "  Some of its contracts may be false for some callers. Only rely on them from a program with its own verdict."
  fi
  echo "proof: accepted by the compiler with its copy of AnTT, and then by both kernels of antt-core, with all"
  echo "  $(sed -n 's/^checked: //p' "$work/checked") of the files that it rests on. That it says what the source does is the compiler's word."
  echo "settings: $(of_target "processor$in_order"), no crate's tests, and the default features, edition, debug assertions and \`env!\` values${settings:+, but for}"
  [ -z "$settings" ] || echo "$settings"
  axioms=$({ cat "$listed.names"; [ -z "$foreign" ] || echo "$foreign"; } | paste -sd' ')
  echo "axioms: ${axioms:-none}"
  [ -z "$foreign" ] || {
    echo "  Those with \`::\` are the contracts of foreign code, which the kernels didn't compare with the proof. It is only of"
    echo "  the program's MIR, so nothing is proved of the executable."
  }
  [ ! -f "$work/kept/$program.verdict.axioms" ] || echo "  $kept/$program.verdict.axioms says what is assumed"
  if [ -f "$work/kept/$program.verdict.left_out" ]; then
    echo "left out: what the crates' own proofs don't cover, in $kept/$program.verdict.left_out. It lists no constants."
  else
    echo "covered: at least what the program reaches of each crate. The rest may have no proof, and no list says so."
  fi
  [ -z "$notes" ] || sed -n '/^note: this verdict is conditional/d; /^note: /p' "$notes"
  echo "docs/THREAT_MODEL.md says what this means, and what it trusts."
} > "$work/kept/$program.verdict.statement"
statement=$(cat "$work/kept/$program.verdict.statement")
# First a copy beside it, since only a rename within one file system is all or nothing. Without the file .gitignore, the
# next run would find a change.
{
  mkdir -p "$(dirname "$kept")" &&
    echo '*' > "$module/build/verdicts/.gitignore" &&
    beside=$(mktemp -d "$(dirname "$kept")/.new.XXXXXX") &&
    cp -R "$work/kept" "$beside/kept"
} || refuse "it can't be written to $module/build/verdicts"
mv -T "$beside/kept" "$kept" || refuse "another run for it ended meanwhile"
rmdir "$beside"
echo "$statement"
