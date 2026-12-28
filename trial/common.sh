# Sourced from the repository's root, by each part of the trial.
set -euo pipefail
export TRIAL=$PWD/trial OUT=$PWD/out
mkdir -p "$OUT"
cd rattle
source bootstrap/steps.sh
export ANTT_HUGE_PAGES=1 ANTT_CACHE_DIR=$PWD/build/trial/cache
TIMEFORMAT='TIME %R s on the clock, %U s of the processor, %S s of the system'
say() { echo "$(date +%T) ######## $*"; }

# use VARIANT: from here on each call of antt is that one's, with a cache of its own, and is noted.
use() {
  export REAL_ANTT=$PWD/build/trial/$1/antt ANTT=$TRIAL/antt-timed USAGE=$OUT/usage-$1.txt
  export ANTT_CACHE_DIR=$PWD/build/trial/$1/cache
}
