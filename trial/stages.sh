#!/bin/bash
# Stages 2 to 4 with and without the system's setting at `always`. No AnTT runs in them.
set -euo pipefail
export TRIAL=$PWD/trial OUT=$PWD/out
mkdir -p "$OUT"
tar --zstd -xf stage0/stage0.tar.zst -C rattle # has the generated sources
cd rattle
source bootstrap/steps.sh
source "$TRIAL/measured.sh"
(cd ../antt && rustup toolchain install > /dev/null 2>&1 && rustup target add "$musl" > /dev/null 2>&1 && cargo fetch --locked > /dev/null 2>&1)
last=$(gh release view toolchain --repo "$GITHUB_REPOSITORY" --json assets --jq '.assets | sort_by(.createdAt)[].name | select(endswith(".sha256")) | rtrimstr(".sha256")' | tail -n 1)
echo "the last compiler: $last"
gh release download toolchain --repo "$GITHUB_REPOSITORY" --dir build/published --pattern "$last.*"
zstd -qdf "build/published/$last.zst" -o build/last
echo "$(cut -d ' ' -f 1 "build/published/$last.sha256")  build/last" | sha256sum --check
chmod +x build/last
mkdir -p build/stage1
compile build/last build/stage1 compiler/cli/bootstrap
link build/last build/stage1 bootstrap

fresh() { rm -rf "build/$1"; mkdir -p "build/$1"; }
two() { fresh "$1-stage2"; compile_with_prover build/stage1/bootstrap "build/$1-stage2" > /dev/null; }
three() { fresh "$1-stage3"; optimize build/last "build/$1-stage3"; }
four() { fresh "$1-stage4"; optimize build/last "build/$1-stage4" -O3 --profile compiler/cli/rattle/profile.txt; }
image() { rm -rf build/cargo; build_image 2>&1 | tail -n 1; cp $image "$OUT/../image-$1"; }
for round in 1 2; do for a in off on; do
  measured stage2 $a two $a
  measured stage3 $a three $a
  measured stage4 $a four $a
done; done
for n in 2 3 4; do diff -r build/off-stage$n build/on-stage$n && echo "stage $n is the same, $(ls build/on-stage$n | wc -l) files"; done
fresh stage2
cp build/on-stage2/{antt.shims,rattle.imports} build/stage2
measured image on image on
measured image off image off
cmp ../image-on ../image-off && echo "the image is the same"
