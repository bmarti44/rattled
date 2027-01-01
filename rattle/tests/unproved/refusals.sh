#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: more outputs that would overwrite an input, and no edition before 2021 is
# taken, nothing proves the `core` that it builds, `--version`, values after an equals sign, and `--disk-cache`.

# Checks that no step but the verdict writes an executable, unless it is given --unproved.
set -euo pipefail

rattle=$(realpath -s "$RATTLE")
here=$(realpath -s "$(dirname "$0")")
mkdir -p "$1"
cd "$1"

# Nothing proves `core` here, and this copy of it says so.
cp -rL "$here/../../library/core/src" core_source
sed -i '1s/^/#![allow(unproved_code)] /' core_source/lib.rt
core=core_source/lib.rt

# step STEP CRATE ARGUMENT...
step() {
    "$rattle" "$1" --crate-name "$2" --library-crates core --output "$2.$1" "${@:3}"
}

# refuses MESSAGE STEP ARGUMENT...
refuses() {
    ! step "$2" app "${@:3}" 2> errors && grep -qF "$1" errors || { echo "$2 should say: $1"; cat errors; exit 1; }
    [[ ! -e app.$2 ]]
}

# needs_flag STEP ARGUMENT...
needs_flag() {
    refuses 'needs `--unproved`' "$@"
    step "$1" app --unproved "${@:2}"
    [[ -x app.$1 ]]
}

echo 'fn main() -> u8 { 7 }' > app.rt
step interface core "$core"
step codegen-interface core "$core"
step object core --baseline "$core"
step object app --baseline --interface core.interface --codegen-interface core.codegen-interface app.rt

needs_flag build "core=$core" app=app.rt,core
needs_flag link {core,app}.object

# A value may follow an equals sign, and have more of them.
rm app.build
refuses "isn't a positive number" build --unproved --threads= "core=$core" app=app.rt,core
refuses 'unknown option `--thread`' build --unproved --thread=1 "core=$core" app=app.rt,core
refuses '`--unproved` takes no value' build --unproved=yes "core=$core" app=app.rt,core
refuses '`--watch` takes no value' build --unproved --watch=no "core=$core" app=app.rt,core
refuses '`--keeps-proofs` takes no value' theorem --keeps-proofs=yes app.rt
refuses '`--baseline` takes no value' build --unproved --baseline=yes "core=$core" app=app.rt,core
refuses '`--help` takes no value' build --help=yes
echo 'fn main() -> u8 { if env!("NAME") == "a=b" { 7 } else { 1 } }' > named.rt
step build app --unproved --threads=1 --env=app/NAME=a=b "core=$core" app=named.rt,core
./app.build || [[ $? == 7 ]]

# Only the build says which crates are the library's.
echo '#[lang = "prelude"] mod prelude {}' > prelude.rt
refuses 'only a crate in `--library-crates`' interface prelude.rt
rm app.build
for name in core os access heap global alloc std; do
    refuses 'only a crate in `--library-crates`' build --unproved --library-crates other "$name=app.rt" app=app.rt,$name
    refuses 'only a crate in `--library-crates`' interface --library-crates other --crate-name $name app.rt
done

# The flag can't skip a verdict.
refuses 'takes `--unproved`' verdict --unproved

# No verdict rests on what an earlier build left in memory.
refuses 'needs `--unproved`' build --incremental
refuses 'takes `--incremental`' verdict --incremental
for session in --incremental --watch; do
    refuses 'an incremental build takes no `--if-io-tests`' build --unproved "$session" --if-io-tests absent
done

# Only the step whose proofs are kept makes them for a function that may move.
refuses 'takes `--keeps-proofs`' verdict --keeps-proofs
refuses 'takes `--keeps-proofs`' interface --keeps-proofs app.rt
refuses 'takes `--keeps-proofs`' theorem --trial --keeps-proofs app.rt
refuses '`--no-module-files` takes no value' theorem --no-module-files=yes app.rt
for step in verdict 'interface app.rt' 'contracts app.rt' 'typing app.theorem' 'theorem --trial app.rt' \
    'theorem --incremental app.rt' 'theorem --keeps-proofs app.rt' 'theorem --incremental --holds-library app.rt'; do
    # shellcheck disable=SC2086 # each is a step and its words
    refuses 'takes `--no-module-files`, and not with `--trial`, `--incremental` or `--keeps-proofs`' $step --no-module-files
done
refuses 'takes `--disk-cache`' verdict --disk-cache=on
refuses 'takes `--disk-cache`' interface --disk-cache=auto app.rt
refuses 'takes `auto`, `on` or `off`' build --unproved --disk-cache=yes "core=$core" app=app.rt,core
refuses 'takes `--session-memory`' build --unproved --session-memory=1 "core=$core" app=app.rt,core
refuses 'takes `--session-memory`' theorem --incremental --session-memory=1 app.rt
refuses "isn't a number of bytes" build --unproved --watch --session-memory=1GiB "core=$core" app=app.rt,core
refuses 'and `--for-session`' build --unproved --for-session=save:x "core=$core" app=app.rt,core
refuses 'no session gives `load:x`' build --unproved --watch --for-session=load:x "core=$core" app=app.rt,core

# The usage is no error, if it is asked for.
"$rattle" --help > help 2> errors
grep -q '^usage' help
[[ ! -s errors ]]

# A release has a file beside the compiler that names it. On a Mac this one is a script that starts it elsewhere, so there
# only the workflow Release sees that.
if [[ $(uname) != Darwin ]]; then
  mkdir release
  cp -L "$rattle" release/rattle
  [[ $(release/rattle --version) == "rattle for $(uname -m)-linux, a development build" ]]
  echo "rattled 0.0.1" > release/VERSION
  [[ $(release/rattle --version) == "rattled 0.0.1" ]]
  rm -r release
fi

# An option that would do nothing is refused.
for option in --sliced '--axiom Prim.Axiom.lem' '--interface core.interface' '--antt Lib.antt=x'; do
    refuses "doesn't take" build --unproved $option "core=$core" app=app.rt,core
done
for option in '--feature ap/x' '--env ap/X=1' '--no-debug-assertions ap' '--edition ap/2021'; do
    refuses "isn't a crate of this build" build --unproved $option "core=$core" app=app.rt,core
done
refuses "expected CRATE/YEAR" build --unproved --edition app/2016 "core=$core" app=app.rt,core
for year in 2015 2018; do
    refuses 'run `cargo fix --edition` on `app`' build --unproved --edition app/$year "core=$core" app=app.rt,core
done

# Before 2024 the guard outlasts the variable that it borrows.
cat > late.rs << 'END'
struct Guard<'a>(&'a u8);
impl Drop for Guard<'_> {
    fn drop(&mut self) {}
}
fn main() -> u8 {
    let variable = 7;
    *Guard(&variable).0
}
END
refuses "doesn't live long enough" build --unproved --edition app/2021 "core=$core" app=late.rs,core
step build late --unproved --edition late/2024 "core=$core" late=late.rs,core

for name in '' _ 1a self crate super extern; do
    refuses 'crate' build --unproved "core=$core" "$name=app.rt,core" app=app.rt,core
done

# An output that names another file of the step is left alone.
cp core.codegen-interface core.rtc
refuses 'would overwrite' interface --codegen-interface core.rtc --codegen-output core.rtc app.rt
refuses 'would overwrite' logic --logic-hashes core.rtc --output core.rtc
refuses 'both outputs' interface --codegen-output core.rtc --output core.rtc app.rt
refuses 'both outputs' bodies --export-output app.rtg --output app.rtg app.rt
refuses 'would overwrite' bodies --interface app.rtg --export-output app.rtg app.rt
rm app.object
refuses 'would overwrite' object -O3 --profile core.rtc --output core.rtc app.rt
cmp core.rtc core.codegen-interface

# So are the files that an option gives a name, and a build's roots, whatever they end in.
echo kept > input
refuses 'would overwrite' theorem --spec Lib.antt=input --output input app.rt
refuses 'would overwrite' theorem --antt Lib.antt=input --output input app.rt
refuses 'would overwrite' theorem --checked-logic input --output input app.rt
refuses 'would overwrite' logic --logic-hashes hashes --logic App=input --output input
refuses 'would overwrite' build --unproved "core=$core" app=input,core --output input
[[ $(cat input) == kept ]]

# A file can have several names, and a step writes some beside its output.
ln -s input link
ln input hard
for name in ./input "$PWD/input" link hard; do
    refuses 'would overwrite' object -O3 --profile "$name" --output input app.rt
    refuses 'would overwrite' object -O3 --profile input --output "$name" app.rt
done
refuses 'would overwrite' verdict --image ./input --output input app.rt
refuses 'both outputs' bodies --export-output ./app.rtg --output app.rtg app.rt
for list in app.verdict.{axioms,left_out}; do
    cp input $list
    refuses 'would overwrite' verdict --image $list app.rt
done
cp input app.partial
refuses 'would overwrite' build --unproved --incremental --output app "core=$core" app=./app.partial,core
[[ $(cat input link hard app.verdict.{axioms,left_out} app.partial | sort -u) == kept ]]

# No option names the files that a source does. So a step only replaces what begins as an output, or is empty. The other steps are in
# somebodys_files.sh.
echo kept > notes.txt
echo 'pub const TEXT: &str = include_str!("notes.txt");' > part.inc
cp part.inc part.before
printf '#[path = "part.inc"]\nmod part;\nfn main() -> u8 { part::TEXT.len() as u8 }\n' > includes.rs
step build includes --unproved "core=$core" includes=includes.rs,core
gives_5() {
    local status=0
    "$1" || status=$?
    [[ $status == 5 ]] || { echo "$1 ends with $status"; exit 1; }
}
gives_5 ./includes.build
others=(notes.txt ./part.inc)
if [[ -e NOTES.txt ]]; then others+=(NOTES.txt); fi
for name in "${others[@]}"; do
    refuses "writing $name would overwrite" build --unproved --output "$name" "core=$core" app=includes.rs,core
    refuses "writing $name would overwrite" build --unproved --incremental --output "$name" "core=$core" app=includes.rs,core
    refuses "writing $name would overwrite" interface --interface core.interface --output "$name" includes.rs
    refuses "writing $name would overwrite" mir --interface core.interface --codegen-interface core.codegen-interface --output "$name" includes.rs
    refuses "writing $name would overwrite" theorem --interface core.interface --output "$name" includes.rs
done
tee other.partial other.rtc < notes.txt > other.rtg
refuses 'this session needs other.partial for' build --unproved --incremental --output other "core=$core" app=includes.rs,core
refuses 'writing other.rtc would overwrite' interface --interface core.interface --codegen-output other.rtc includes.rs
refuses 'writing other.rtg would overwrite' bodies --interface core.interface --export-output other.rtg includes.rs
for name in notes.txt other.{partial,rtc,rtg}; do
    printf 'kept\n' | cmp -s - $name || { echo "$name isn't as it was"; exit 1; }
done
cmp part.inc part.before
: > empty
"$rattle" build --crate-name includes --library-crates core --unproved --output empty "core=$core" includes=includes.rs,core
gives_5 ./empty
step build includes --unproved "core=$core" includes=includes.rs,core
step interface core "$core"

# On a Mac, each of these can be a source. Elsewhere only the spelling tells.
for name in part.RT part.Rs $'part.r\305\277' ./Lib.ANTT; do
    refuses 'would overwrite' build --unproved --output "$name" "core=$core" app=app.rt,core
    refuses 'would overwrite' verdict --output "$name" app.rt
done

# The first crate with an error is the one that is reported, on any number of threads.
echo 'pub fn f() -> u8 { in_a_body }' > a.rt
echo 'pub fn g() -> InAnInterface { 2 }' > b.rt
echo 'mod missing;' > c.rt
for threads in 1 4; do
    refuses 'in_a_body' build --unproved --threads $threads "core=$core" a=a.rt,core b=b.rt,core c=c.rt,core app=app.rt,core,a,b,c
    refuses 'InAnInterface' build --unproved --threads $threads "core=$core" b=b.rt,core c=c.rt,core a=a.rt,core app=app.rt,core,a,b,c
done
