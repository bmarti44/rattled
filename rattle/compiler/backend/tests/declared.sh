#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: nothing proves the `core` that it builds.

# Checks that a dev build declares copies of the callees that it exposes. It runs no code.
set -euo pipefail

rattle=$(realpath -s "$RATTLE")
here=$(realpath -s "$(dirname "$0")")
mkdir -p "$1"
cd "$1"

# Nothing proves `core` here, and this copy of it says so.
cp -rL "$here/../../../library/core/src" core_source
sed -i '1s/^/#![allow(unproved_code)] /' core_source/lib.rt

"$rattle" build --unproved --crate-name app --library-crates core --output app \
    core=core_source/lib.rt "app=$here/declared.rt,core" 2> notes

# Only pointers lead to this function, at eight types. The shared body and eight copies are named, and five thunks.
(($(grep -aoF app::second app | wc -l) >= 14))
