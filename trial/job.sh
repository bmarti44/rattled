#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# A pilot: AnTT optimized as a unit of its own, or as two, in place of the whole image as one. Nothing that this makes may be
# published or kept for another run. The steps run on machines of GitHub's that nobody uses afterwards.
#
#   job.sh prepare            the toolchain, and what an earlier run made from the same sources
#   job.sh apart              gives the image's allocator a crate of its own, so that it can go into AnTT's unit
#   job.sh build STAGE ARM..  makes these images. STAGE is `fresh`, `facade` or `elaborator`: what was edited since the last one
#   job.sh base [timed]       the ordinary compiler, and all that three theorems need
#   job.sh times ARM..        waits for these images, links a compiler with each, and times the theorems in turn
#   job.sh refuse ARM         all that has to be refused is, with a compiler that has this image
#
# today      rustc optimizes all crates as one, as image.sh has it
# whole-4    the linker does that, and four threads make the machine code
# one        all of AnTT is one object, with the allocator, and the facade is linked to it
# two        the elaborator is an object apart from what is below it
# one-4, two-4   the same, with each object's machine code divided among four threads
set -euo pipefail
export LC_ALL=C
root=$PWD out=$PWD/out work=${RUNNER_TEMP:?}/unit
musl=${TRIAL_TARGET:-x86_64-unknown-linux-musl} # another only where this script is tried out
# Made by run 52908090395 from the sources of 5453f242cd. Only how the image is built differs, since this branch has put the one
# file of AnTT back that has changed since: a unit test, of which AnTT holds a hash.
kept=parts-44f43a813c1ac678 last=rattle-dcb64ea5484a4558
mkdir -p "$out" "$work"

settings() { # settings ARM TIMES
  local units='' partitions=1
  case $1 in today) ;; *-4) units=${1%-4} partitions=4 ;; *) units=$1 ;; esac
  local linker=${TRIAL_LLD:-$(cd antt && rustc --print sysroot)/lib/rustlib/$(cd antt && rustc -vV | sed -n 's/^host: //p')/bin/rust-lld}
  printf 'export UNITS=%q PARTITIONS=%q UNIT_CACHE=%q UNIT_TIMES=%q RUST_LLD=%q TRIAL_TARGET=%q LLVM_ARGS=%q\n' \
    "$units" "$partitions" "$work/units" "$2" "$linker" "$musl" \
    "$(grep -o -- '-Cllvm-args=[^"]*' rattle/bazel/rust.bzl | sed 's/^-Cllvm-args=//' | xargs)"
}

toolchain() {
  (cd antt && rustup toolchain install && rustup target add "$musl" && cargo fetch --locked)
  local host
  host=$(cd antt && rustc -vV | sed -n 's/^host: //p')
  [[ -x $(cd antt && rustc --print sysroot)/lib/rustlib/$host/bin/rust-objcopy ]] # bin/rust-lld needs it
}

build() { # build STAGE ARM
  local dir=$out/$2/$1 family=units image
  [[ $2 != today && $2 != whole-4 ]] || family=$2 # the others are linked from the same crates
  mkdir -p "$dir" "$work/units"
  settings "$2" "$dir/steps" > trial/settings
  touch rattle/bootstrap/image/main.rs # or Cargo wouldn't link again if only the arm differs
  image=$work/target-$family/$musl/release/image
  (
    cd rattle
    # shellcheck disable=SC2016
    /usr/bin/time -o "$dir/time" -f %e,%U,%S,%M,%x bash -euo pipefail -c 'source bootstrap/steps.sh
      export RUSTC_WRAPPER=$1 CARGO_TARGET_DIR=$2; musl=$3; build_image' - "$root/trial/rustc" "$work/target-$family" "$musl"
  ) > "$dir/log" 2>&1 || { tail -40 "$dir/log"; exit 1; }
  sha256sum < "$image" | cut -d ' ' -f 1 > "$dir/sha256"
  stat -c %s "$image" > "$dir/bytes"
  [[ $1 != fresh ]] || { mkdir -p "$work/images/$2"; cp "$image" "$work/images/$2/image"; }
  echo "$2 after $1: $(cut -d , -f 1 "$dir/time") s, $(< "$dir/bytes") bytes, $(cut -c 1-16 "$dir/sha256")"
  cat "$dir/steps"
}

edit() { # another function, which nobody calls, but which has its own machine code
  local file=antt/crates/antt-elab/src/lib.rs
  [[ $1 != facade ]] || file=rattle/compiler/antt-facade/src/lib.rs
  printf '\n/// Only the pilot has this.\n#[inline(never)]\npub fn edited_by_the_pilot(it: u64) -> u64 {\n    it.rotate_left(7) ^ 368\n}\n' >> $file
}

wait_for() { # wait_for ARM
  for _ in $(seq 200); do
    rm -rf "$work/images/$1"
    if gh run download "$GITHUB_RUN_ID" --repo "$GITHUB_REPOSITORY" --name "image-$1" --dir "$work/images/$1" 2> /dev/null; then
      (cd "$work/images/$1" && sha256sum --check sum)
      return
    fi
    sleep 15
  done
  echo "No image of $1 has come" >&2
  exit 1
}

with() ( # with ARM: base/rattle/build/ARM/rattle is the compiler with this image
  audit() { python3 -IB "$root/trial/audit.py" "$@"; }
  cd "$root/base/rattle"
  mkdir -p "build/$1"
  cp "$work/images/$1/image" "$work/$1.image"
  # AnTT writes the build ID of its image into its files. With one ID for all, their bytes can be compared.
  cmp -s build/kept/image "$work/$1.image" || audit rename build/kept/image "$work/images/$1/image" "$work/$1.image"
  # shellcheck source=/dev/null
  source bootstrap/steps.sh
  ln -f build/stage3/*.object "build/$1/"
  link build/last "build/$1" rattle --image "$work/$1.image"
  "build/$1/rattle" --version
  stat -c '%s %n' "build/$1/rattle"
)

common=(--lockfile_mode=error --incompatible_strict_action_env --sandbox_default_allow_network=false --jobs=4
  --@rules_rust//rust/toolchain/channel=nightly --//bazel:rattle=//:bootstrapped --define=checked=off
  --noshow_loading_progress --noshow_progress)
theorems=(//compiler/types:types //compiler/syntax:syntax //compiler/traits:traits)
bazel() { (cd base/rattle && bazelisk --ignore_all_rc_files --batch --output_base="$work/$1" "${@:2}"); }

theorem() { # theorem ARM ROUND LABEL
  local name=${3#*:} package=${3%:*} dir script
  dir=$out/times/$1-$2-$name script=$root/base/rattle/bazel-bin/${package#//}/$name.dev
  [[ $(grep -cE '^\./\S+ theorem --threads "\$\(nproc\)" ' "$script") == 1 ]]
  mkdir -p "$dir"
  rm -rf "$work/state"
  sed -E "s|^\./\S+ theorem |$root/base/rattle/build/$1/rattle theorem |" "$script" > "$work/run"
  (cd "$script.runfiles/_main" && RATTLE_DEV_STATE=$work/state RATTLED_PROOF_TIMES=1 \
    /usr/bin/time -o "$dir/time" -f %e,%U,%S,%M,%x bash "$work/run") > "$dir/log" 2>&1 || { tail -40 "$dir/log"; exit 1; }
  grep -E '^antt-time-v1 [0-9]+ check ' "$dir/log" > "$dir/check"
  (cd "$work/state/theorem.cache" && find . -type f | sort | xargs sha256sum) > "$dir/outputs"
  [[ $(wc -l < "$dir/outputs") -gt 10 ]]
  echo "$1 $2 $name $(cut -d , -f 1,2 "$dir/time") $(sha256sum < "$dir/outputs" | cut -c 1-16) $(cat "$dir/check")"
}

case $1 in
prepare)
  tools/ci/make-room 16
  toolchain
  mkdir -p "$work/kept" rattle/build/stage2
  tools/ci/earlier.py "$kept" "$work/kept" image inputs antt.shims rattle.imports
  [[ $(< "$work/kept/inputs") == "${kept#parts-}" ]]
  cp "$work"/kept/{antt.shims,rattle.imports} rattle/build/stage2
  ;;
apart)
  cd rattle/bootstrap/image
  mkdir allocator-crate
  { cat allocator.rs; printf '\n#[global_allocator]\nstatic ALLOCATOR: Allocator = Allocator;\n'; } > allocator-crate/lib.rs
  printf '[package]\nname = "image-allocator"\nedition = "2024"\n\n[lib]\npath = "lib.rs"\n' > allocator-crate/Cargo.toml
  python3 -IB - <<'END'
from pathlib import Path
def edit(file, *pairs):
    text = Path(file).read_text()
    for old, new in pairs:
        assert text.count(old) == 1, (file, old)
        text = text.replace(old, new)
    Path(file).write_text(text)
edit("sources", ("rattle/bootstrap/image/allocator.rs    allocator.rs\n", "rattle/bootstrap/image/allocator-crate allocator-crate\n"))
edit("Cargo.toml", ("[dependencies]\n", '[dependencies]\nimage-allocator = { path = "allocator-crate" }\n'))
edit("main.rs", ("mod allocator;\n", "use image_allocator as _;\n"),
     ("\n#[global_allocator]\nstatic ALLOCATOR: allocator::Allocator = allocator::Allocator;\n", ""))
END
  ;;
build)
  [[ $2 == fresh ]] || edit "$2"
  for arm in "${@:3}"; do build "$2" "$arm"; done
  if [[ " ${*:3} " == *" today "* && $2 == fresh ]]; then
    if cmp "$work/images/today/image" "$work/kept/image"; then echo same; else echo differs; fi | tee "$out/today/as-with-links"
  fi
  if [[ $2 == fresh ]]; then for arm in "${@:3}"; do (cd "$work/images/$arm" && sha256sum image > sum); done; fi
  ;;
base)
  tools/ci/make-room 32
  toolchain
  (
    cd base
    # With a third word this makes stage 3 even if there is a finished compiler.
    tools/ci/get-compiler . trial "$last"
    cmp rattle/build/stage3/rattle rattle/build/rattle
    cmp "rattle/build/cargo/$musl/release/image" rattle/build/kept/image
  )
  unset GH_TOKEN
  [[ ${2:-} != timed ]] || bazel timed build "${common[@]}" "${theorems[@]/%/.dev}"
  ;;
times)
  arms=("${@:2}")
  for arm in "${arms[@]}"; do wait_for "$arm"; done
  unset GH_TOKEN
  lscpu > "$out/lscpu"
  for arm in "${arms[@]}"; do with "$arm"; done
  bazel timed build "${common[@]}" "${theorems[@]/%/.dev}" # nothing to do, but its links are there again
  for round in 1 2; do
    for label in "${theorems[@]}"; do for arm in "${arms[@]}"; do theorem "$arm" "$round" "$label"; done; done
    mapfile -t arms < <(printf '%s\n' "${arms[@]}" | tac)
  done
  ;;
refuse)
  wait_for "$2"
  unset GH_TOKEN
  with "$2"
  install -m 700 "base/rattle/build/$2/rattle" base/rattle/build/next
  mv -T base/rattle/build/next base/rattle/build/rattle
  bazel refused test "${common[@]}" --nocache_test_results --test_output=errors \
    //tests/prover:refusals_test //tests/prover:refused_records_test //tests/prover/axioms:refusals_test \
    //tests/prover:cutoff_test //tests/prover:unmet_test //tests/config:checked_test 2>&1 | tee "$work/refused"
  mkdir -p "$out/refused"
  grep -E ' (PASSED|FAILED|NO STATUS|TIMEOUT)' "$work/refused" | sort > "$out/refused/$2"
  [[ $(grep -c PASSED "$out/refused/$2") == 6 ]]
  ;;
*) exit 2 ;;
esac
