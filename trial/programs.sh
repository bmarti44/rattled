#!/usr/bin/env bash
# programs.sh CHECKOUT TARGET FOLDER: runs pack-release's own function for AnTT's two programs, without the rest of that script.
set -euo pipefail
cd "$1"
to=$OLDPWD/$3
(cd antt && rustup toolchain install && rustup target add x86_64-unknown-linux-musl aarch64-unknown-linux-musl aarch64-apple-darwin)
eval "$(sed -n '/^triple() {/,/^}/p; /^programs() (/,/^)/p' tools/ci/pack-release)"
echo 'no compiler' > "$to.compiler"
programs "$2" "$to.compiler" "$to"
ls -l "$to"
if [ "$(uname -s)" = Darwin ]; then shasum -a 256 "$to"/antt*; else sha256sum "$to"/antt*; fi
