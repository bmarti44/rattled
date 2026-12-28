#!/usr/bin/env bash
# TRIAL. build.sh RELEASE VARIANT [PROFILE]: the released compiler with another AnTT in it, as rattle/build/VARIANT.
# RELEASE is the rattle/ folder of the unpacked release. Everything but AnTT's part is the release's, byte for byte.
set -euo pipefail
release=$1 variant=$2 profile=${3:-}
cd "$(dirname "$0")/.."
git checkout -q HEAD -- antt rattle/compiler/antt-facade rattle/bootstrap/image
wanted=rattle-$(tools/ci/compiler-inputs)
cd rattle
mkdir -p build/{published,kept,last,stage2,stage4}
if [ ! -e build/last/rattle ]; then
  gh release download toolchain --repo "$GITHUB_REPOSITORY" --dir build/published --pattern "$wanted.*"
  zstd -qdf "build/published/$wanted.zst" -o build/last/rattle
  cmp build/last/rattle "$release/build/rattle"
  chmod +x build/last/rattle
  tar -C build/kept --zstd -xf "build/published/$wanted.kept.tar.zst"
fi
source bootstrap/steps.sh
export ANTT_CACHE_DIR=$PWD/build/antt-cache
if [ ! -e build/stage4/done ]; then
  install -D build/kept/antt build/cargo/release/antt
  cp build/kept/{antt.shims,rattle.imports} build/stage2
  generate_sources
  bootstrap/mounts/generate.sh
  optimize build/last/rattle build/stage4 -O3 --profile compiler/cli/rattle/profile.txt
  install -D build/kept/image "$image"
  link build/last/rattle build/stage4 rattle --image "$image"
  cmp build/stage4/rattle build/last/rattle
  echo "The objects are the release's: with its image they give its compiler, byte for byte."
  (cd ../antt && rustup toolchain install && rustup target add "$musl" && rustup component add llvm-tools && cargo fetch --locked)
  touch build/stage4/done
fi
stamp=$(grep -aohm1 'src-[0-9a-f]*' "$(find "$release/build/release/logic.checked" -name '*.oantt' | head -1)" | head -1)
(cd .. && python3 -I trial/patch.py "$variant" "${stamp#src-}")
case $variant in
  frames) RUSTFLAGS+=" -Cforce-frame-pointers=yes" ;;
  counting) RUSTFLAGS+=" -Cprofile-generate=/tmp/counts" ;;
  counted) RUSTFLAGS+=" -Cprofile-use=$profile -Cllvm-args=-pgso=false" ;;
esac
export RUSTFLAGS
SECONDS=0
build_image
echo "The image for $variant took $SECONDS s"
link build/last/rattle build/stage4 rattle --image "$image"
python3 -I ../trial/same_id.py "$release/build/rattle" build/stage4/rattle "build/$variant"
ls -l build/last/rattle "build/$variant"
cd ..
git checkout -q HEAD -- antt rattle/compiler/antt-facade rattle/bootstrap/image
