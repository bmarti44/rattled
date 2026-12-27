#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Checks ../../rattle-run in a folder that has only what a release has, so neither Bazel nor a network helps it.
set -euo pipefail

top=$PWD rattle=$(realpath -s "$RATTLE")
mkdir -p "$1/release/build" "$1/programs"
cd "$1"
cp -L "$top/rattle-run" release
ln -s "$rattle" release/build/rattle
ln -s "$top/bazel/release" release/build/release
cp -RL "$top/tests/programs/cat" programs/cat
export PATH=$PWD/release:$PATH

# Each check says what went wrong, and the others still run.
failed=
fails() {
  echo "$*"
  cat out err
  failed=1
}

# runs STATUS OUT ERR COMMAND...: it ends with this status, and prints just these texts.
runs() {
  local status=0
  "${@:4}" > out 2> err || status=$?
  if [ "$status" != "$1" ] || [ "$(cat out)" != "$2" ] || [ "$(cat err)" != "$3" ]; then
    fails "$*: status $status"
  fi
}

# refuses WORDS COMMAND...: it gives no program, and says why.
refuses() {
  if "${@:2}" > out 2> err; then
    fails "$*: it should have failed"
  elif [ -s out ] || ! grep -qF -- "$1" err; then
    fails "$*: it failed with other words"
  fi
}

# proved NAME: what it says of a program that it proved. On ARM64 the compiler notes two things first.
library="note: this target has no optimizing generator yet, so only the library's intermediate code is optimized"
all="note: this target has no optimizing generator yet, so \`-O3\` optimizes only the intermediate code"
proved() {
  if [ "$(uname -m)" = aarch64 ]; then
    echo "note: this is no verdict: on this target no theorem covers an executable yet, and only the proofs about the program's MIR were checked"
    echo "${2:-$library}"
  fi
  echo "rattle-run: proved that each function of $1 is safe and keeps its contract, in a development build. Only verdict.sh gives a verdict that counts."
}

cat > hello.rt << 'END'
#[unconfined]
fn main() {
    println!("hello");
}
END
runs 0 hello "$(proved hello)" rattle-run hello.rt
note="note: this build checks no proof, so no theorem covers it"
runs 0 hello "$note" rattle-run --unproved hello.rt

# It gives the program that Bazel's rules give, with specs/ and proofs/.
rattle-run --output copy programs/cat
cmp copy "$top/tests/programs/cat/cat" || failed=1
runs 0 "two words" "$(proved cat)" rattle-run programs/cat <<< "two words"
runs 0 "" "$(proved cat)" rattle-run programs/cat <&-

cat > double.rt << 'END'
fn main() -> u8 {
    let mut n: u8 = 1;
    for _ in 0..9 {
        n += n;
    }
    n
}
END
refuses "goal overflow_add-n, line 4" rattle-run double.rt
refuses "goal overflow_add-n, line 4" rattle-run --output double double.rt
if [ -e double ]; then fails "double: it was written without a proof"; fi
runs 132 "" "$note
panicked at double.rt:4:9:
attempt to add with overflow" rattle-run --unproved double.rt

# A proved program says nothing itself when it ends so.
cat > deep.rt << 'END'
fn descend(above: &u8) -> u8 {
    let here = above.wrapping_add(1);
    descend(&here) ^ *above
}
fn main() -> u8 { descend(&0) }
END
runs 133 "" "$(proved deep)
rattle-run: deep ended with status 133, as a proved program does if it runs out of stack or memory" rattle-run deep.rt

# The shell adds no line of its own to the message.
echo 'fn main() { panic!("on purpose") }' > panics.rs
status=0
rattle-run panics.rs > out 2> err || status=$?
said=$(tail -n 2 err | cut -c 1-12 | paste -sd'|')
if [ "$status $said" != "132 panicked at |on purpose" ] || [ "$(head -n -2 err)" != "$(proved panics)" ]; then
  fails "panics.rs: status $status"
fi

# An optimized program does the same, with and without a proof.
runs 0 "two words" "$(proved cat "$all")" rattle-run -O3 programs/cat <<< "two words"
if [ "$(uname -m)" = aarch64 ]; then optimized="$all"$'\n'$note; else optimized=$note; fi
runs 0 hello "$optimized" rattle-run --unproved -O3 hello.rt

# It can try some of the functions, and says what their clauses mean.
mkdir -p halves/{src,specs,proofs}
cat > halves/src/main.rt << 'END'
mod parts;
fn main() { parts::half(3); }
END
cat > halves/src/parts.rt << 'END'
pub fn half(n: u8) -> u8
    ensures { result ≡ specs.halved n }
{
    n / 2
}
pub fn wrong(n: u8) -> u8 { n + 1 }
END
cat > halves/specs/Lib.antt << 'END'
from RattleGenerated.Prelude use ℕ, ◌/◌
abbrev pub halved : ℕ → ℕ
halved n = n / 2
END
cat > halves/proofs/Lib.antt << 'END'
from RattleGenerated.Prelude use ThisTarget
mod proofs ⦃this_target : ThisTarget⦄ where
from Rattle.halves.specs use halved
END
passes="halves passes its trial, given --only parts-half. Only a run without --only checks the rest."
runs 0 "" "rattle-run: $passes" rattle-run --only parts-half halves
refuses "goal overflow_add-result, line 6" rattle-run --only parts-half --only parts-wrong halves
refuses "goal overflow_add-result, line 6" rattle-run halves
refuses "no function's name starts with" rattle-run --only none halves
if ! rattle-run --only parts-half --explain halves > out 2> err || ! grep -q halved out || [ -s err ]; then
  fails "--explain: it should print the clause"
fi
refuses "--explain needs --only" rattle-run --explain halves
for it in --unproved -O3 "--output half"; do
  # shellcheck disable=SC2086 # the option and its value
  refuses "--only makes no program" rattle-run --only parts-half $it halves
done
refuses "--only makes no program" rattle-run --only parts-half halves argument

# The folder's name is the crate's, so a copy under another name can't find its own modules.
cp -R halves copied
refuses "this crate's name is copied, after its folder, but its files name Rattle.halves" rattle-run copied
if rattle-run --only parts-wrong halves 2> err > out || grep -q "after its folder" err; then
  fails "halves: its name isn't what is wrong"
fi

# The example does what docs/RELEASE_ALONE.md says of it, and without its proofs it asks for the permission first.
cp -RL "$top/examples/store" store
runs 0 "$(< store/expected.txt)" "$(proved store)" rattle-run store
passes="store passes its trial, given --only command-parse --only store-impl-Store-set. Only a run without --only checks the rest."
runs 0 "" "rattle-run: $passes" rattle-run --only command-parse --only store-impl-Store-set store
refuses "its unsafe code and contracts need \`#[allow(unproved_code)]\`" rattle-run --unproved store
sed -i '1i #![allow(unproved_code)]' store/src/main.rt
runs 0 "$(< store/expected.txt)" "$note" rattle-run --unproved store

cat > sleeps.rt << 'END'
#[unconfined]
fn main() { rest(); }
#[unconfined]
#[never_panics]
fn rest() { std::thread::sleep(std::time::Duration::from_millis(1)); }
END
refuses "call \`try_sleep\` instead, which never panics" rattle-run sleeps.rt

refuses "there is no file none.rt" rattle-run none.rt
# It writes over no source, also one that the program doesn't name.
echo kept | tee other.rt other.rs other.antt > /dev/null
cp hello.rt linked.rt
ln linked.rt same
for it in ./hello.rt other.rt other.rs other.antt programs; do
  refuses "$it is a folder or has the name of a source" rattle-run --output "$it" hello.rt
done
refuses "same is a folder or has the name of a source" rattle-run --output same linked.rt
grep -q println hello.rt || failed=1
[ "$(cat other.*)" = "$(printf 'kept\nkept\nkept')" ] || failed=1
rattle-run --output -named hello.rt
runs 0 hello "" ./-named
refuses "usage: rattle-run" rattle-run
refuses "usage: rattle-run" rattle-run --output
refuses "usage: rattle-run" rattle-run --output "" hello.rt
refuses "usage: rattle-run" rattle-run --other hello.rt
refuses "usage: rattle-run" rattle-run --only
refuses "usage: rattle-run" rattle-run -O2 hello.rt
[ -z "$failed" ]
echo passed
