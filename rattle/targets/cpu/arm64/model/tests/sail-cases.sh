#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Replay cases from the two ARM64 machines on a fresh x86-64 Linux runner.
# The reference model and its runtime are only for this test. No build of Rattled takes them.
set -euo pipefail
export LC_ALL=C
if (( $# == 0 )); then
  echo "Usage: $0 RECORD..." >&2
  exit 2
fi
for record in "$@"; do
  if [[ ! -f "$record" || ! -r "$record" ]]; then
    echo "Cannot read $record" >&2
    exit 2
  fi
done
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
(
  cd "$work"
  # The model's snapshots/c/README.md identifies Sail 0.17.1 as the generator.
  snapshot=329d5009fe33afcf6fa2cda0e52c1c1ed3d8a1d8
  runtime=8217b279ef55b3c32e792b9683a75f2ce0cfad29
  base=https://raw.githubusercontent.com/rems-project
  fetch() {
    curl --fail --silent --show-error --location --retry 3 --max-time 120 "$base/$1" -o "$2"
  }
  fetch "sail-arm/$snapshot/arm-v9.4-a/snapshots/c/armv9.c.gz" armv9.c.gz
  echo '44b10531cb18ebbaebf8ac63f1b7a2f73950e693aeef874f216e759f31463d6e  armv9.c.gz' | sha256sum -c
  for file in elf.c elf.h rts.c rts.h sail.c sail.h sail_coverage.h sail_failure.c sail_failure.h sail_state.h; do
    fetch "sail/$runtime/lib/$file" "$file"
  done
  sha256sum -- *.c *.h | sort -k2 > runtime-files
  echo '1b9e520f59d48775d5b704225b1cc8dc6b176193151788905ccd6660633114aa  runtime-files' | sha256sum -c
  gzip -d armv9.c.gz
  # The snapshot is over five million lines. The test needs only a few thousand instructions.
  gcc -O0 -DHAVE_SETCONFIG -I. "$here/sail-cases.c" elf.c rts.c sail.c sail_failure.c -lgmp -lz -o replay
)
python3 -B "$here/sail_cases.py" check "$work/replay" "$@"
