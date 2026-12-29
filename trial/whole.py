"""whole.py SEED: builds the compiler from an earlier commit's whole compiler, at O3, as the one pinned file. Throwaway.

Run it in rattle/. It goes as the build from a published compiler goes in tools/ci/get-compiler, but AnTT and the image are
built too, and nothing else is fetched:
  A     a dev build of these sources by the seed. It only has to compile.
  4     an O3 build by A
  5     an O3 build by 4, which has to be equal in each file
The image's Cargo build starts at once. Only its last step reads the two files that A writes for it, so that one waits.
"""
import os, sys
from pathlib import Path

import new
from new import *

HERE = Path.cwd()
WAITS = """#!/bin/bash
# The last step of the image reads two files that the compiler of stage A writes.
here=%s
crate=
for ((i = 1; i < $#; i++)); do [ "${!i}" != --crate-name ] || { next=$((i + 1)); crate=${!next}; break; }; done
echo "$EPOCHREALTIME begins $crate" >> $here/build/image-steps
[ "$crate" != image ] || until [ -e $here/build/ready ]; do sleep 0.1; done
[ "$crate" != image ] || echo "$EPOCHREALTIME ready $crate" >> $here/build/image-steps
status=0
if [ "$crate" ] && grep -qsx "$crate" $here/build/pin; then
  # Its own core, both threads of it. The scheduler moves all else away while build/alone is there.
  : > $here/build/alone
  taskset -c "$(cat /sys/devices/system/cpu/cpu0/topology/thread_siblings_list)" $here/bootstrap/for-musl.sh "$@" || status=$?
  rm $here/build/alone
else
  $here/bootstrap/for-musl.sh "$@" || status=$?
fi
echo "$EPOCHREALTIME ends $crate" >> $here/build/image-steps
exit $status
"""
IMAGE = """lay_out_image
rm -f $workspace/{antt.shims,rattle.imports}
env -i -C ../antt PATH="$PATH" HOME="$HOME" RUSTFLAGS="$RUSTFLAGS" RUSTC_WRAPPER="$PWD/build/waits.sh" \
  cargo rustc --profile release --offline --target $musl --target-dir "$CARGO_TARGET_DIR" \
  ${UNITS:+--config "profile.release.codegen-units=$UNITS"} \
  --manifest-path "$PWD/$workspace/Cargo.toml" --bin image -- -Lnative=. -Clink-arg=--build-id=sha1
require_same_crates $workspace/Cargo.lock"""
# Two Cargos can't share a folder, so this one has its own.
ANTT = """folder=$(cd ../antt && pwd -P) lock=$PWD/build/cargo-antt/Cargo.lock
mkdir -p build/cargo-antt build/cargo/release "$folder/target"
install -m 644 ../antt/Cargo.lock "$lock"
ln -sfn "$PWD/bootstrap/image/for-antt" "$folder/target/for-antt"
(cd "$folder" && cargo build --release --package antt --target $musl --target-dir "$OLDPWD/build/cargo-antt" -Z trim-paths \
  --config 'profile.release.trim-paths="all"' --config "resolver.lockfile-path='$lock'" --config "patch.crates-io.mimalloc.path='$folder/target/for-antt'" \
  --config profile.release.lto=false --config profile.release.codegen-units=16 --config profile.release.opt-level=0)
require_same_crates "$lock"
install build/cargo-antt/$musl/release/antt build/cargo/release/antt"""


def give_the_two_files():
    for it in ("antt.shims", "rattle.imports"):
        Path("build/cargo/image", it).write_bytes(Path("build/stageF", it).read_bytes())
    Path("build/ready").touch()


def plan(seed):
    add("antt", shell(ANTT, "antt"), seconds=120, slots=0)
    listing = "build/compiler/backend/abi/tables/listings/src"
    add("listing", shell(f"mkdir -p {listing}; {{ cat compiler/backend/abi/tables/listings/line.rt; antt nf --whole --no-cache compiler/backend/abi/tables/assembly/src/Print.antt text | tr -d '\"'; }} > {listing}/lib.rt", "listing"), ["antt"], 35)
    hashes = "build/compiler/proving/logic-hashes/src"
    add("logic hashes", shell(f"mkdir -p {hashes}; hash_logic | compiler/proving/logic-hashes/quote.sh > {hashes}/lib.rt", "logic-hashes"), [], 5)
    own = "build/compiler/cli/source-hash/src"
    add("source hash", shell(f"mkdir -p {own}; hash_compiler | compiler/cli/source-hash/quote.sh > {own}/lib.rt", "source-hash"), ["listing", "logic hashes"], 5)
    add("image", shell(IMAGE, "optimized-image"), [], 900, slots=0)

    # A, by the seed. Its image's foreign functions only abort.
    objects = optimizing_stage("A", seed, [], [], dropped)
    add("A shims", lambda: source_step(seed, "build/stageA", PROVER, "shims", without=dropped), after_interfaces("A", PROVER, dropped), 3)
    add("A imports", lambda: step(seed, "build/stageA", "rattle", "imports", "build/stageA/antt.object"), ["A object antt"], 5)
    add("stub", lambda: write_stub("A"), ["A shims", "A imports"], 3)
    stub = "build/stub/image"
    add("A link", lambda: link_step(seed, "build/stageA", "rattle", "--image", stub), [*objects, "stub"], 5, after=finish_link("build/stageA", "rattle"))

    # The image's two files come from these sources' own compiler. Only the crate antt has foreign functions.
    first = "build/stageA/rattle"
    interfaces("F", first, "build/stageF", [it for it in crates(PROVER) if it not in dropped], ["A link"], dropped)
    ready = after_interfaces("F", PROVER, dropped)
    add("F object antt", lambda: source_step(first, "build/stageF", PROVER, "object", without=dropped), ["A link", *ready], 900)
    add("F shims", lambda: source_step(first, "build/stageF", PROVER, "shims", without=dropped), ["A link", *ready], 900)
    add("F imports", lambda: step(first, "build/stageF", "rattle", "imports", "build/stageF/antt.object"), ["F object antt"], 900)
    add("two files", lambda: ["true"], ["F shims", "F imports"], 900, after=give_the_two_files)

    objects = optimizing_stage(4, first, O3, ["A link"], set())
    add("4 link", lambda: link_step(first, "build/stage4", "rattle", "--image", stub), objects, 2, after=finish_link("build/stage4", "rattle"))
    four = "build/stage4/rattle"
    objects = optimizing_stage(5, four, O3, ["4 link"], set())
    best = "build/cargo/x86_64-unknown-linux-musl/release/image"
    add("4 last link", lambda: link_step(first, "build/stage4", "rattle", "--image", best), [*objects, "image"], 2, after=finish_link("build/stage4", "rattle"))
    add("5 last link", lambda: link_step(four, "build/stage5", "rattle", "--image", best), ["4 last link"], 2, after=finish_link("build/stage5", "rattle"))
    add("compare", lambda: ["bash", "-c", "diff --recursive --brief build/stage4 build/stage5 && install build/stage5/rattle build/rattle"], ["5 last link"], 1)


if __name__ == "__main__":
    print(f"{len(dropped)} crates have only proofs", flush=True)
    for stage in ("A", "F", "4", "5"):
        Path(f"build/stage{stage}").mkdir(parents=True, exist_ok=True)
    Path("build/waits.sh").write_text(WAITS % HERE)
    os.chmod("build/waits.sh", 0o755)
    print("Stage 0", flush=True)
    plan(sys.argv[1])
    run()
