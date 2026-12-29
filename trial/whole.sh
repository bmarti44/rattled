#!/bin/bash
# whole.sh NAME [PIN]: the build with trial/whole.py, from a published compiler of an earlier commit. With PIN the image's
# last step has a core of its own.
set -euo pipefail
top=$PWD name=rattle-06ce59436f537a0a trace=$1
echo "The seed: $(cat "earlier/$name.sha256")"
export TRACER=$top/bin/trace TRACE=$top/out/$trace.trace ANTT_HUGE_PAGES=1
cd whole/rattle
export ANTT_CACHE_DIR=$PWD/build/antt-cache
rm -rf build
mkdir -p build/cargo/image
[ -z "${2:-}" ] || touch build/pin
zstd -q -d "$top/earlier/$name.zst" -o build/seed
echo "$(cut -d ' ' -f 1 "$top/earlier/$name.sha256")  build/seed" | sha256sum --check
chmod +x build/seed
python3 -I "$top/src/trial/sample.py" "$top/out/$trace.samples" &
sampler=$!
trap 'kill $sampler' EXIT
../tools/ci/measure.py "$trace" python3 -B ../trial/whole.py build/seed 2>&1 | python3 -I "$top/src/trial/stamp.py" "$top/out/$trace.log"
find build -type f -printf '%s %p\n' > "$top/out/$trace.sizes"
grep -m1 "model name" /proc/cpuinfo
sha256sum build/rattle build/stageA/rattle
