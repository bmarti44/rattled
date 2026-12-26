# Sourced from the repository's root: names the folders of a trial, and goes to rattle/ with the steps of the bootstrap.
set -euo pipefail
export TRIAL=$PWD/trial OUT=$PWD/out
export PERF_DIR=$OUT/perf USAGE=$OUT/usage.txt
mkdir -p "$PERF_DIR"
cd rattle
source bootstrap/steps.sh
RUSTFLAGS+=" -Cforce-frame-pointers=yes" # so that perf sees who calls whom
mkdir -p build/stage1 build/trial
export ANTT_CACHE_DIR=$PWD/build/stage1/antt-cache

# stage_0 OPTION...: AnTT and what it writes, as bootstrap.sh makes them.
stage_0() {
  (cd ../antt && rustup toolchain install > /dev/null 2>&1 && rustup target add "$musl" > /dev/null 2>&1)
  local began=$SECONDS
  build_antt "$@" 2>&1 | tail -n 3
  echo "stage 0: Cargo took $((SECONDS - began)) s"
  began=$SECONDS
  generate_sources
  echo "stage 0: generated sources took $((SECONDS - began)) s"
  bootstrap/mounts/generate.sh
}

# From here on every call of antt is noted.
timed_antt() {
  export REAL_ANTT=$PWD/build/cargo/release/antt ANTT=$TRIAL/antt-timed
}

report() {
  python3 -I "$TRIAL/usage.py" "$USAGE"
}
