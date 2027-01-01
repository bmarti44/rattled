# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# shellcheck shell=bash

# With a private disk cache for this invocation of Bazel, the shards can share exactly what the cases of one test
# did. A direct run and the scripts for the other processors still run the whole test in one place.
part=all
if [[ -v TEST_TOTAL_SHARDS || -v TEST_SHARD_INDEX ]]; then
  case $1:${TEST_TOTAL_SHARDS-}:${TEST_SHARD_INDEX-} in
    *:1:0) ;;
    3:3:[012]|2:2:[01])
      if [[ -n ${VERDICT_TEST_CACHE:-} && $(uname -m) == x86_64 ]]; then
        part=$TEST_SHARD_INDEX
        # The guide always has its own cold start, even on a machine running all three tests.
        verdict_cache=$VERDICT_TEST_CACHE/$2
        [[ $verdict_cache == /* && -d $verdict_cache ]] || { echo "no cache for the verdict tests" >&2; exit 1; }
      elif [[ $TEST_SHARD_INDEX != 0 ]]; then
        touch "$TEST_SHARD_STATUS_FILE"
        exit 0
      fi ;;
    *) echo "expected one run or $1 shards" >&2; exit 1 ;;
  esac
fi
if [[ -n ${TEST_SHARD_STATUS_FILE:-} ]]; then touch "$TEST_SHARD_STATUS_FILE"; fi
