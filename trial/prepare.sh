# Sourced from the repository's root: unpacks stage 0 and defines what the trials share.
set -euo pipefail
export TRIAL=$PWD/trial OUT=$PWD/out
mkdir -p "$OUT"
[ ! -e state/stage0.tar.zst ] || tar -C rattle -I zstd -xf state/stage0.tar.zst
cd rattle
export ROOT=$PWD LC_ALL=C REAL_ANTT=$PWD/build/cargo/release/antt ANTT=$TRIAL/antt-timed ANTT_CACHE_DIR=$PWD/build/stage1/antt-cache
export PATH=$PWD/build/cargo/release:$PATH USAGE=$OUT/usage.txt JOBS=${JOBS:-3}
unset PERF
mark() { echo "== $(date -u +%T) $*"; }
stamp() { while IFS= read -r line; do printf '%(%T)T %s\n' -1 "$line"; done; }
sums() { python3 -I "$TRIAL/usage.py" "$USAGE"; }
