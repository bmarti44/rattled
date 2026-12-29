#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# One Linux worker, in a fresh source tree. Nothing of the planted changes can affect a later build.
set -euo pipefail
test "$(uname -s)" = Linux || { echo 'Copies of a process need Linux.' >&2; exit 1; }
cd "$(git rev-parse --show-toplevel)"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
git archive HEAD antt rattle/compiler/antt-facade rattle/bootstrap/image trial/red.py | tar -x -C "$work"
cd "$work"
mkdir image
ln -s "$work/antt" image/antt
ln -s "$work/rattle/compiler/antt-facade" image/facade
cp antt/rust-toolchain.toml .
cp antt/Cargo.lock image/
# Leave out the compiler image and the dynamic library. This test's thread has to be the process's first.
python3 -I - <<'PY'
from pathlib import Path
manifest = Path("rattle/bootstrap/image/Cargo.toml").read_text()
before, after = manifest.index("[[bin]]"), manifest.index("[dependencies]")
test = """[[test]]
name = "held"
path = "facade/tests/held.rs"
harness = false

"""
Path("image/Cargo.toml").write_text(manifest[:before] + test + manifest[after:])
PY
unset HELD_TEST_CASE HELD_TEST_FOLDER
python3 -I -u trial/red.py "$work/image"
