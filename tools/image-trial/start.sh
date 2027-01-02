#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
work=${RUNNER_TEMP:?}/images
out=$PWD/times
ulimit -c 0
if ! command -v qemu-x86_64-static >/dev/null; then
    (
        cd "$work"
        if ! apt-get download qemu-user-static; then
            mkdir -p lists/partial
            options=(-o "Dir::State::Lists=$work/lists" -o Dir::Cache::pkgcache= -o Dir::Cache::srcpkgcache=)
            apt-get "${options[@]}" update
            apt-get "${options[@]}" download qemu-user-static
        fi
        dpkg-deb -x qemu-user-static_*.deb unpack
    )
    export PATH="$work/unpack/usr/bin:$PATH"
fi
qemu-x86_64-static --version > "$out/emulator"
cd tools/ci
for arm in A B; do
    export RATTLED_TEST_COMPILER=$work/$arm/rattle
    # Preserve startup code even if the audit rejects a split or an unfamiliar branch.
    objdump -d "$RATTLED_TEST_COMPILER" |
        awk '/^[0-9a-f]+ <.*>:/ {want = /<(memcpy|__memcpy|_start|__init_tls|__copy_tls|__libc_start_main|__init_libc)[^>]*>:/} want' > "$out/$arm.start"
    [[ -s $out/$arm.start ]]
    python3 -B image_start.py "$RATTLED_TEST_COMPILER" | tee "$out/$arm.audit"
    python3 -B -m unittest -v test_image_start 2>&1 | tee "$out/$arm.start-tests"
    grep -qE '^Ran [1-9]' "$out/$arm.start-tests"
done
