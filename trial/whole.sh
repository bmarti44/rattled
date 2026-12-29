#!/bin/bash
# whole.sh NAME [UNITS [CRATE...]]: the build with trial/whole.py, from a published compiler of an earlier commit. The
# image's crates have that many codegen units each, and these of its CRATEs get a core of their own.
set -euo pipefail
top=$PWD name=rattle-06ce59436f537a0a trace=$1
echo "The seed: $(cat "earlier/$name.sha256")"
export TRACER=$top/bin/trace TRACE=$top/out/$trace.trace ANTT_HUGE_PAGES=1
cd whole/rattle
export ANTT_CACHE_DIR=$PWD/build/antt-cache
rm -rf build
mkdir -p build/cargo/image
export UNITS=${2:-}
[ $# -lt 3 ] || printf '%s\n' "${@:3}" > build/pin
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
cat build/image-steps | awk '$2 == "ready" { ready[$3] = $1 } $2 == "begins" { a[$3] = $1; if (!first) first = $1 } $2 == "ends" && $1 - a[$3] > 5 { printf "  %6.0f to %6.0f: %s, %.0f s%s\n", a[$3] - first, $1 - first, $3, $1 - a[$3], ($3 in ready) ? sprintf(", of them %.0f waiting for the two files", ready[$3] - a[$3]) : "" }'
mkdir -p "$top/compilers"
cp build/rattle "$top/compilers/$trace"
