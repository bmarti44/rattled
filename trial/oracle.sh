#!/usr/bin/env bash
# oracle.sh OUT: the oracle's longest tests, alone on this machine, with every kept report compared, with one in ten, and on fewer threads.
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
out=$1 root=$PWD red=0
mkdir -p "$out"
cd antt
cargo test --locked -p antt --test incremental_oracle --no-run --message-format=json-render-diagnostics > "$out/messages.json"
program=$(jq -r 'select(.executable and .profile.test).executable' "$out/messages.json" | tail -n 1)
cd crates/antt
one() { # NAME TEST VARIABLES...
  local name=$1 test=$2
  shift 2
  python3 "$root/trial/timed.py" "$name" "$out/$name.log" env "$@" "$program" --exact "$test" --nocapture | tee -a "$out/times.md" || red=1
  # Exactly this one test has to have run, or a wrong name would look like a fast test.
  grep -q '^test result: ok. 1 passed; 0 failed' "$out/$name.log" || { echo "$name: not one test that passed"; tail -n 40 "$out/$name.log"; red=1; }
}
printf '| test | status | clock (s) | processor (s) | memory (GiB) |\n|---|---|---|---|---|\n' > "$out/times.md"
fixture=incremental_oracle_every_edit_of_the_fixture
one all-compared $fixture ANTT_ORACLE_KEPT_EVERY=1
one one-in-ten $fixture ANTT_ORACLE_KEPT_EVERY=10
one one-in-ten-8-threads $fixture ANTT_ORACLE_THREADS=8
one one-in-ten-4-threads $fixture ANTT_ORACLE_THREADS=4
one broken-proof-all-compared incremental_oracle_edits_behind_a_broken_proof ANTT_ORACLE_KEPT_EVERY=1
one broken-proof incremental_oracle_edits_behind_a_broken_proof
one broken-proof-8-threads incremental_oracle_edits_behind_a_broken_proof ANTT_ORACLE_THREADS=8
one axioms-all-compared incremental_oracle_every_edit_of_the_axioms_fixture ANTT_ORACLE_KEPT_EVERY=1
one axioms incremental_oracle_every_edit_of_the_axioms_fixture
{
  cat "$out/times.md"
  echo
  grep -H 'INCREMENTAL-ORACLE: of the reports' "$out"/*.log | sed "s|$out/|- |"
} >> "$GITHUB_STEP_SUMMARY"
grep -q 'INCREMENTAL-ORACLE: of the reports' "$out/all-compared.log" || { echo "all-compared doesn't say what it compared"; red=1; }
exit $red
