#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# The second part of a pilot: compilers with the images that its first run made, in which AnTT was optimized as a unit of its own
# or as two. Nothing that this makes may be published or kept for another run. The steps run on machines of GitHub's that nobody
# uses afterwards.
#
#   job.sh base [timed]       the ordinary compiler, and all that three theorems need
#   job.sh times ARM..        links a compiler with each of these images, and times the theorems in turn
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
musl=x86_64-unknown-linux-musl last=rattle-dcb64ea5484a4558
# What run 53007340395 made, from 95d57bb4e7. The one of today has the same bytes as the image of an ordinary compiler.
images=53007340395
declare -A sum=(
  [today]=25741f796fd054ae9fe6d6cccc19eb16ddef0e516ae1c5c9a4e02e3618aa1430
  [whole-4]=e0a280e965ba0bf4ece154c33b7185b5cead6324013094ad0e1a23d53602d4d1
  [one]=b21c54cfa016b54676e0854292ef21c3e9281e5699b9a438f52a90bb17a2b180
  [one-4]=43a58385faac90a4b4870edc4ff7c9c4a1daf0e4ac51bb0536eae63b1386f1ce
  [two]=d9574d47cb30f147181ee54b41f3568a5a5602724a2012b6d48464f436412ef8
  [two-4]=61fb8a4dbb2824b6eff0726e4f25f6bd058161d15f6db11011d58079633940e0
)
mkdir -p "$out" "$work"

take() { # take ARM
  gh run download "$images" --repo "$GITHUB_REPOSITORY" --name "image-$1" --dir "$work/images/$1"
  echo "${sum[$1]}  $work/images/$1/image" | sha256sum --check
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
  (cd "$work/state/theorem.cache" && find . -type f -print0 | sort -z | xargs -0 sha256sum) > "$dir/outputs"
  [[ $(wc -l < "$dir/outputs") -gt 10 ]]
  echo "$1 $2 $name $(cut -d , -f 1,2 "$dir/time") $(sha256sum < "$dir/outputs" | cut -c 1-16) $(cat "$dir/check")"
}

case $1 in
base)
  tools/ci/make-room 32
  (cd antt && rustup toolchain install && rustup target add "$musl" && cargo fetch --locked)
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
  for arm in "${arms[@]}"; do take "$arm"; done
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
  take "$2"
  unset GH_TOKEN
  with "$2"
  install -m 700 "base/rattle/build/$2/rattle" base/rattle/build/next
  mv -T base/rattle/build/next base/rattle/build/rattle
  mkdir -p "$out/refused"
  status=0 log=$out/refused/$2.log # not in $work, where Bazel's folder has this name
  bazel refused test "${common[@]}" --nocache_test_results --test_output=errors \
    //tests/prover:refusals_test //tests/prover:refused_records_test //tests/prover/axioms:refusals_test \
    //tests/prover:cutoff_test //tests/prover:unmet_test //tests/config:checked_test 2>&1 | tee "$log" || status=$?
  grep -E '^//\S+ .*(PASSED|FAILED|FLAKY|NO STATUS|TIMEOUT)' "$log" | sort > "$out/refused/$2"
  [[ $status == 0 && $(grep -c ' PASSED' "$out/refused/$2") == 6 ]]
  ;;
*) exit 2 ;;
esac
