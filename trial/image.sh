#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Only on trial/twenty-gate-cold. Never pass these images to another job.
set -euo pipefail
export LC_ALL=C
root=$PWD out=$PWD/out work=${RUNNER_TEMP:?}/cold
musl=x86_64-unknown-linux-musl
base=51d203163d8ddfee8e1acf7bab4550d4b9fff04a
manifest=rattle/bootstrap/image/Cargo.toml
wrapper=rattle/bootstrap/for-musl.sh
ordinary=(tools/ci/get-compiler rattle/bootstrap/image.sh "$wrapper")
arms=(today fat4 thin4 thin16 off16)
mkdir -p "$work/images" "$out"
fetch() {
  local last
  gh release view toolchain --repo "$GITHUB_REPOSITORY" --json assets \
    --jq '.assets | sort_by(.createdAt)[].name | select(endswith(".sha256")) | rtrimstr(".sha256")' > "$work/published"
  last=$(tail -1 "$work/published")
  [[ $last =~ ^rattle-[0-9a-f]{16}$ ]]
  for suffix in zst sha256 kept.tar.zst; do
    gh release download toolchain --repo "$GITHUB_REPOSITORY" --dir "$work" --pattern "$last.$suffix"
  done
  echo "$last" | tee "$out/builder"
}
inputs() {
  # Use the same published bytes each time, and a cold miss for artifacts. No token in the build or the theorem runs.
  mkdir "$work/bin"
  cat > "$work/bin/gh" <<'END'
#!/usr/bin/env bash
set -euo pipefail
store=$(dirname "$(dirname "$0")")
case "$1 $2" in
  'release view') cat "$store/published" ;;
  'release download') cp "$store/${@: -1}" "${@: -3:1}" ;;
  'api repos/'*/actions/artifacts\?name=parts-*) echo '{"total_count":0,"artifacts":[]}' ;;
  *) echo "unexpected gh invocation" >&2; exit 1 ;;
esac
END
  chmod 755 "$work/bin/gh"
  export PATH=$work/bin:$PATH
  lscpu > "$out/lscpu"
  (cd antt && rustup toolchain install && rustup target add "$musl" && cargo fetch --locked)
  [[ ! -e rattle/build ]]
}
record() {
  # Record only the crate's name, which build, elapsed, user, system, peak RSS and exit code. Mark a wait separately.
  python3 -IB trial/trace.py "$wrapper" "$root/out/$1"
  date +%s.%N > "$out/$1/start"
}
restore() {
  local file
  for file in "$manifest" "${ordinary[@]}"; do
    git show "HEAD:$file" > "$file"
  done
}
save() {
  local arm=$1 file=$2
  sha256sum "$file" | tee "$out/$3/sha256"
  if [[ -e $work/images/$arm/image ]]; then
    cmp "$work/images/$arm/image" "$file"
  else
    mkdir "$work/images/$arm"
    cp "$file" "$work/images/$arm/image"
  fi
}
compiler() {
  local version=$1 tag=$1-$2 file
  mkdir "$out/$tag"
  restore
  if [[ $version == serial ]]; then
    for file in "${ordinary[@]}"; do git show "$base:$file" > "$file"; done
  fi
  record "$tag"
  /usr/bin/time -o "$out/$tag/time" -f '%e,%U,%S,%M,%x' \
    tools/ci/get-compiler . finished "$(< "$out/builder")" 2>&1 | tee "$out/$tag/log"
  if [[ $version == early ]]; then grep -q 'The fresh AnTT reproduced' "$out/$tag/log"; fi
  grep -q ' image ' "$out/$tag/rustc"
  cmp rattle/build/stage3/rattle rattle/build/rattle
  cmp "rattle/build/cargo/$musl/release/image" rattle/build/kept/image
  save today rattle/build/kept/image "$tag"
  for file in rattle stage2/antt.shims stage2/rattle.imports cargo/release/antt; do
    if [[ $tag == serial-1 ]]; then install -D "rattle/build/$file" "$work/check/$file"; fi
    cmp "$work/check/$file" "rattle/build/$file"
  done
  cat "$out/$tag/time"
  restore
  if [[ $tag != serial-2 ]]; then rm -rf rattle/build; fi
}
variant() (
  local arm=$1 tag=$1-$2 num lto
  num=${arm//[!0-9]/}
  lto=${arm//[0-9]/}
  mkdir "$out/$tag"
  restore
  sed -i -e "s/^codegen-units = 1$/codegen-units = $num/" -e "s/^lto = \"fat\"$/lto = \"$lto\"/" "$manifest"
  cp "$manifest" "$out/$tag/manifest"
  record "$tag"
  # Use the same workspace and the very same fresh shims/imports each time. An empty target, even on the second pass.
  # shellcheck disable=SC2016 # $1 belongs to the timed shell.
  /usr/bin/time -o "$out/$tag/time" -f '%e,%U,%S,%M,%x' bash -euo pipefail -c '
    cd rattle
    source bootstrap/steps.sh
    export CARGO_TARGET_DIR=$1
    build_image
  ' bash "$work/target" 2>&1 | tee "$out/$tag/log"
  grep -q ' image ' "$out/$tag/rustc"
  save "$arm" "$work/target/$musl/release/image" "$tag"
  cat "$out/$tag/time"
  rm -rf "$work/target"
  restore
)
with() ( # with ARM: rattle/build/ARM/rattle is the compiler with this image
  audit() { python3 -IB "$root/trial/audit.py" "$@"; }
  cd "$root/rattle"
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
bazel() { (cd rattle && bazelisk --ignore_all_rc_files --batch --output_base="$work/$1" "${@:2}"); }

theorem() { # theorem ARM ROUND LABEL
  local name=${3#*:} package=${3%:*} dir script
  dir=$out/times/$1-$2-$name script=$root/rattle/bazel-bin/${package#//}/$name.dev
  [[ $(grep -cE '^\./\S+ theorem --threads "\$\(nproc\)" ' "$script") == 1 ]]
  mkdir -p "$dir"
  rm -rf "$work/state"
  sed -E "s|^\./\S+ theorem |$root/rattle/build/$1/rattle theorem |" "$script" > "$work/run"
  (cd "$script.runfiles/_main" && RATTLE_DEV_STATE=$work/state RATTLED_PROOF_TIMES=1 \
    /usr/bin/time -o "$dir/time" -f %e,%U,%S,%M,%x bash "$work/run") > "$dir/log" 2>&1 || { tail -40 "$dir/log"; exit 1; }
  grep -E '^antt-time-v1 [0-9]+ check ' "$dir/log" > "$dir/check"
  (cd "$work/state/theorem.cache" && find . -type f -print0 | sort -z | xargs -0 sha256sum) > "$dir/outputs"
  [[ $(wc -l < "$dir/outputs") -gt 10 ]]
  echo "$1 $2 $name $(cut -d , -f 1,2 "$dir/time") $(sha256sum < "$dir/outputs" | cut -c 1-16) $(cat "$dir/check")"
}


case $1 in
  fetch) fetch ;;
  builds)
    inputs
    compiler serial 1
    compiler early 1
    compiler early 2
    compiler serial 2
    # Isolate the image cost with no second build beside it.
    for round in 1 2; do
      for arm in "${arms[@]}"; do
        if [[ $arm == today ]]; then variant fat1 "$round"; else variant "$arm" "$round"; fi
      done
      mapfile -t arms < <(printf '%s\n' "${arms[@]}" | tac)
    done
    cmp "$work/images/fat1/image" "$work/images/today/image"
    git diff --exit-code -- "$manifest" "${ordinary[@]}"
    ;;
  times)
    for arm in "${arms[@]}"; do with "$arm"; done
    bazel timed build "${common[@]}" "${theorems[@]/%/.dev}"
    result=0
    for round in 1 2; do
      for label in "${theorems[@]}"; do
        for arm in "${arms[@]}"; do
          theorem "$arm" "$round" "$label"
          cmp "$out/times/today-1-${label#*:}/outputs" "$out/times/$arm-$round-${label#*:}/outputs" || result=1
        done
      done
      mapfile -t arms < <(printf '%s\n' "${arms[@]}" | tac)
    done
    exit "$result"
    ;;
  *) exit 2 ;;
esac
