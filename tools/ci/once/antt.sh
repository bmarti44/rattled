#!/usr/bin/env bash
# A trial. BASE is batch 29, and the commit under test is the one below this one.
set -uo pipefail
BASE=4967c00641 HEAD_=$(git rev-parse HEAD~1) out=/tmp/out
mkdir -p $out
echo "PROCESSOR $(lscpu | sed -n 's/^Model name: *//p'), $(nproc)"
(cd antt && rustup toolchain install) || exit 1
git worktree add -q --detach /tmp/base $BASE && git worktree add -q --detach /tmp/head "$HEAD_" || exit 1
cpu() { awk '/^cpu /{print ($2+$3+$4)/100}' /proc/stat; }
in_side() { local side=$1; shift; (cd "/tmp/$side/antt" && CARGO_TARGET_DIR=/tmp/target-$side "$@"); }
timed() { # NAME COMMAND...: clock and processor seconds of the whole machine
  local name=$1 before start status=0
  shift
  before=$(cpu) start=$(date +%s.%N)
  "$@" || status=$?
  echo "TIMED $name: status $status, clock $(echo "$(date +%s.%N) - $start" | bc | cut -c1-7) s, processor $(echo "$(cpu) - $before" | bc) s" | tee -a $out/times.txt
}
oracle() { in_side "$1" cargo test -q -p antt --test incremental_oracle -- --nocapture "${@:3}" > "$out/$2.log" 2>&1; }
for side in base head; do
  in_side $side cargo test -p antt --test incremental_oracle --no-run > $out/build-$side.log 2>&1 || { tail -60 $out/build-$side.log; exit 1; }
  in_side $side cargo build --release --locked --bin antt --bin antt-core > $out/release-$side.log 2>&1 || { tail -60 $out/release-$side.log; exit 1; }
done

# Order 21
for round in 1 2 3 4; do
  side=base; case $round in 2 | 3) side=head ;; esac
  timed "oracle $side $round" oracle $side oracle-$round-$side
  grep -a "^test result\|INCREMENTAL-ORACLE\|^ORDER-ORACLE" $out/oracle-$round-$side.log | cut -c1-200
  # All that the tests did, without the threads' order: each scenario and each pair of orders.
  grep -aE " (ok|FAIL)$|^ORDER-ORACLE|^test " $out/oracle-$round-$side.log | sort > $out/did-$round-$side.txt
done
wc -l $out/did-*.txt
for other in 2-head 3-head 4-base; do
  if cmp $out/did-1-base.txt $out/did-$other.txt; then echo "SAME scenarios: 1-base $other"; else echo "OTHER scenarios: 1-base $other"; diff $out/did-1-base.txt $out/did-$other.txt | head -20; fi
done
for test in incremental_oracle_every_edit_of_the_fixture incremental_oracle_edits_behind_a_broken_proof incremental_oracle_every_edit_of_the_axioms_fixture the_order_in_which_modules_are_loaded_moves_nothing; do
  for side in base head head base; do timed "$test $side" oracle $side one-$side --exact $test; done
done

# Order 22
echo "ANTT-CORE's own tests"; in_side head cargo test -q -p antt-core 2>&1 | grep -a "^test result\|FAILED\|panicked"
sudo apt-get install -y -q strace > /dev/null 2>&1
mkdir -p /tmp/all
in_side head env ANTT_CACHE_DIR=/tmp/all /tmp/target-head/release/antt check lib > $out/check.log 2>&1 || tail -5 $out/check.log
find /tmp/all -name '*.oantt' | wc -l
one=$(find /tmp/all -name '*.oantt' -path '*Path*' | sort | head -1); one=${one:-$(find /tmp/all -name '*.oantt' | sort | head -1)}
mkdir -p /tmp/one; cp "$one" /tmp/one/; echo "one file: $one"
for files in /tmp/one /tmp/all; do
  for side in base head; do
    checker=/tmp/target-$side/release/antt-core
    strace -f -qq -e trace=clone,clone3 -o $out/clones-$side.txt $checker $files > $out/said-$side.txt 2>&1
    echo "THREADS $side $files: $(grep -c 'clone' $out/clones-$side.txt), status $($checker $files > /dev/null 2>&1; echo $?), $(tail -1 $out/said-$side.txt | cut -c1-200)"
  done
  cmp $out/said-base.txt $out/said-head.txt && echo "SAME words of antt-core on $files"
  for side in base head head base; do timed "antt-core $side $files, 20 times" bash -c "for _ in \$(seq 20); do /tmp/target-$side/release/antt-core $files > /dev/null 2>&1; done"; done
done
mkdir -p /tmp/bad; python3 - "$one" <<'P'
import sys
b = bytearray(open(sys.argv[1], "rb").read()); b[-20] ^= 1
open("/tmp/bad/A.oantt", "wb").write(b)
P
/tmp/target-head/release/antt-core /tmp/bad > $out/bad.txt 2>&1; echo "PLANTED a damaged file: status $?, $(tail -1 $out/bad.txt | cut -c1-250)"

# Faults planted into the test of order 21
file=/tmp/head/antt/crates/antt/tests/incremental_oracle.rs
plant() { # NAME WORDS SED TEST...
  cp $file /tmp/good.rs; sed -i "$3" $file
  if cmp -s $file /tmp/good.rs; then echo "PLANTED $1: NOTHING CHANGED"; else
    if oracle head planted "${@:4}"; then echo "PLANTED $1: NOT NOTICED"
    elif grep -aqE -- "$2" $out/planted.log; then echo "PLANTED $1: noticed: $(grep -aE -m 2 -- "$2" $out/planted.log | cut -c1-250)"
    else echo "PLANTED $1: FAILED FOR ANOTHER REASON"; tail -30 $out/planted.log; fi
  fi
  cp /tmp/good.rs $file
}
plant "the same order twice" "no pair changed order" '/^ *named\.\(sort\|reverse\)();$/d' the_order_in_which
plant "the last edit is lost" "panicked|differ" '/fn every_edit(/,/^    }/s/^        out$/        out.pop(); out/'
plant "an edit in another thread's copy" "not in this copy" 's/edit.file = self.scratch.join(&edit.file);/edit.file = self.scratch.join("x").join(\&edit.file);/' incremental_oracle_every_edit_of_the_axioms_fixture
echo END
