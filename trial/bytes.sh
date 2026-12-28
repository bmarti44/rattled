#!/usr/bin/env bash
# TRIAL. tools/ci/get-compiler, but it builds the compiler of a published name with the one before it, at O3 in one stage and
# in two, and says which of them has the published bytes: bytes.sh CHECKOUT NAME LAST
# get-compiler CHECKOUT [release|trial|finished] [LAST]: puts the compiler for a checkout's sources where its Bazel rules
# look for it, in rattle/build/rattle. It needs GH_TOKEN and GITHUB_REPOSITORY.
#
# If the workflow Compiler has published one for the same sources, this downloads it. If not, the newest published one
# builds it, by stages 2 and 3 of rattle/bootstrap.sh. They end with a dev build, which is enough to test a change.
# A release is always built. It has stages 4 and 5 too, which are O3 builds and have to be equal, byte for byte. In each
# case the last line has the compiler's SHA-256.
#
# What Cargo builds, the proof checker and the image that has it for the linker, takes 20 minutes and all else about 2.
# So both are published with each compiler, and serve again as long as nothing that they are made of has changed.
#
# A trial also takes what an earlier run of ours built from the same sources, the compiler or those two. Nothing goes into
# main for a trial. A trial takes AnTT as Bazel built it too, in rattle/build/antt, if there is one. The tests need that for
# libraries written in AnTT alone.
#
# The run of all tests that has to pass for main calls this with `finished`. That takes the finished compiler of an earlier
# run if there is one, and nothing else, and doesn't run it. Another job makes the compiler again without `finished`, and the
# run passes only if both have the same SHA-256. The bytes depend on the published compiler that built it, whose name is in
# rattle/build/built-with, so that job names it as LAST. For both jobs it has to be one of the last two published, since an
# older one may have a fault that has been mended.

# shellcheck disable=SC2154 # steps.sh sets image and musl

set -euo pipefail

tools=$(realpath "$1/tools/ci") mode= name=$2 last=$3 # its own, whose hash is in what was kept with a compiler
cd "$1/rattle"
mkdir -p build/{kept,published,stage2,stage3,stage4,stage5}

# download NAME
download() {
  gh release download toolchain --repo "$GITHUB_REPOSITORY" --dir build/published --pattern "$1"
}

# fetch NAME FILE
fetch() {
  download "$1.zst"
  download "$1.sha256"
  zstd -qdf "build/published/$1.zst" -o "$2"
  echo "$(cut -d ' ' -f 1 "build/published/$1.sha256")  $2" | sha256sum --check
  chmod +x "$2"
}

# earlier NAME FOLDER: puts what earlier.py finds into the folder, if this is a trial.
earlier() {
  [ "$mode" = trial ] && "$tools/earlier.py" "$1" "$2"
}

# recent NAME: whether this is one of the last two that were published.
recent() {
  [[ $1 != *$'\n'* ]] && grep -qxF -- "$1" < <(tail -n 2 <<< "$published")
}

# finished: takes the compiler that an earlier run made, only as bytes, and the name of the published one that built it.
finished() {
  local with
  "$tools/earlier.py" "$wanted" build rattle built-with || return
  with=$(< build/built-with)
  recent "$with" && touch build/taken
}

earlier "antt-$("$tools/compiler-inputs" image)" build || true

# The checksum is uploaded last, so a compiler that has one is complete.
published=$(gh release view toolchain --repo "$GITHUB_REPOSITORY" --json assets \
  --jq '.assets | sort_by(.createdAt)[].name | select(endswith(".sha256")) | rtrimstr(".sha256")')
wanted=rattle-$("$tools/compiler-inputs")
[ "$last" ] || last=$(tail -n 1 <<< "$published")
echo "$last" > build/built-with
echo "Building $wanted with $last"
fetch "$last" build/last
"$tools/compiler-inputs" image > build/inputs
if ! earlier "parts-$(< build/inputs)" build/kept && download "$last.kept.tar.zst"; then
  tar -C build/kept --zstd -xf "build/published/$last.kept.tar.zst"
fi

# shellcheck source=/dev/null # the checkout has it
source bootstrap/steps.sh
export ANTT_CACHE_DIR=$PWD/build/antt-cache

same() {
  cmp "build/kept/$(basename "$1")" "$1"
}

# The program of the proof checker writes one table here, so what counts is how soon it is built. A release publishes it.
quick=(--config profile.release.opt-level=0)
[ "$mode" != release ] || quick=()

cargo_builds_antt() {
  (cd ../antt && rustup toolchain install && rustup target add "$musl")
  build_antt --config profile.release.lto=false --config profile.release.codegen-units=16 "${quick[@]}"
}

# The image for the two files that a compiler has just written to build/stage2. Cargo builds it, unless what is kept
# was made from the same.
make_image() {
  if ! { same build/inputs && same build/stage2/antt.shims && same build/stage2/rattle.imports; }; then
    cargo_builds_antt
    build_image
    cp build/inputs build/stage2/{antt.shims,rattle.imports} build/cargo/release/antt "$image" build/kept
  fi
  install -D build/kept/image "$image"
}

echo "== the proof checker"
if same build/inputs; then
  install -D build/kept/antt build/cargo/release/antt
else
  cargo_builds_antt
fi
generate_sources
bootstrap/mounts/generate.sh

echo "Stage 2"
compile_with_prover build/last build/stage2

echo "== the image"
make_image

# stage NUMBER BUILDER OPTION...
stage() {
  echo "Stage $1"
  optimize "$2" "build/stage$1" "${@:3}"
  link "$2" "build/stage$1" rattle --image "$image"
  cp "build/stage$1/rattle" build/rattle
}

o3=(-O3 --profile compiler/cli/rattle/profile.txt)
download "$name.sha256"
published=$(cut -d ' ' -f 1 "build/published/$name.sha256")
timed() {
  local start=$EPOCHREALTIME
  "${@:2}"
  echo "RESULT $name $1: $(bc <<< "scale=1; ($EPOCHREALTIME - $start) / 1") s, $([ "$(sha256sum < build/rattle)" = "$published  -" ] && echo THE PUBLISHED BYTES || echo other bytes)"
}
timed "a dev build by the last" stage 3 build/last
timed "O3 by the last" stage 3 build/last "${o3[@]}"
echo "== the image as the new one writes its files"
compile_with_prover build/stage3/rattle build/stage2
if same build/stage2/antt.shims && same build/stage2/rattle.imports; then echo "RESULT $name the image: from the same two files"; else echo "RESULT $name the image: from other files"; fi
make_image
timed "O3 by that one" stage 4 build/stage3/rattle "${o3[@]}"
exit
if [ "$mode" = release ]; then
  # From here on this compiler builds itself, and it may write the image's two files in another way than the last did.
  echo "== the image for a release"
  compile_with_prover build/stage3/rattle build/stage2
  make_image
  o3=(-O3 --profile compiler/cli/rattle/profile.txt)
  stage 4 build/stage3/rattle "${o3[@]}"
  stage 5 build/stage4/rattle "${o3[@]}"
  diff --recursive --brief build/stage4 build/stage5
fi
sha256sum build/rattle
