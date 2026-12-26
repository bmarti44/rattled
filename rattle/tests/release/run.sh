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

cat > hello.rt << 'END'
#[unconfined]
fn main() {
    println!("hello");
}
END
runs 0 hello "" rattle-run hello.rt
note="note: this build checks no proof, so no theorem covers it"
runs 0 hello "$note" rattle-run --unproved hello.rt

# It gives the program that Bazel's rules give, with specs/ and proofs/.
rattle-run --output copy programs/cat
cmp copy "$top/tests/programs/cat/cat" || failed=1
runs 0 "two words" "" rattle-run programs/cat <<< "two words"
runs 0 "" "" rattle-run programs/cat <&-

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
runs 133 "" "rattle-run: deep ended with status 133, as a proved program does if it runs out of stack or memory" rattle-run deep.rt

# The shell adds no line of its own to the message.
echo 'fn main() { panic!("on purpose") }' > panics.rs
status=0
rattle-run panics.rs > out 2> err || status=$?
if [ "$status $(wc -l < err) $(head -1 err | cut -c 1-12) $(tail -1 err)" != "132 2 panicked at  on purpose" ]; then
  fails "panics.rs: status $status"
fi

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
[ -z "$failed" ]
echo passed
