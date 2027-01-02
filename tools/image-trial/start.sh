#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
work=${RUNNER_TEMP:?}/images
out=$PWD/times/start
mkdir -p "$out"
ulimit -c 0
printf '%s\n' 'this program needs a processor with AVX2 and the rest of x86-64-v3, and a system that enables them' > "$out/expected"
if ! qemu=$(command -v qemu-x86_64-static); then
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
    qemu=$work/unpack/usr/bin/qemu-x86_64-static
fi
"$qemu" --version > "$out/version"
observe() (
    arm=$1
    exe=$work/$arm/rattle
    sha256sum "$exe" > "$out/$arm.sha"
    readelf -Wl "$exe" > "$out/$arm.elf"
    objdump -d --disassemble=memcpy "$exe" > "$out/$arm.memcpy"
    # Look for VEX in real AnTT code after whole-program optimization, separately from startup.
    objdump -d -j .text --no-show-raw-insn "$exe" |
        awk '/>:$/{fn=$0} /[[:space:]]v[a-z0-9]+[[:space:]]/ && fn ~ /antt_/ && n++ < 8 {print fn; print}' > "$out/$arm.libraries"
    static=0
    python3 -B tools/ci/image_start.py "$exe" > "$out/$arm.audit" 2>&1 || static=$?
    status=0
    "$qemu" -cpu Conroe -d in_asm -D "$out/$arm.trace" "$exe" --version > "$out/$arm.stdout" 2> "$out/$arm.stderr" || status=$?
    echo "$arm static=$static qemu=$status" | tee "$out/$arm.status"
    cat "$out/$arm.audit" "$out/$arm.stderr"
    if [[ $arm == C ]]; then
        # Positive evidence for the old failure needs the instruction, the static rejection and SIGILL.
        [[ $static == 1 && $status == 132 ]]
        grep -Eq 'ValueError: memcpy .*v[a-z]' "$out/$arm.audit"
        grep -Eq '[[:space:]]vmov[a-z]+' "$out/$arm.memcpy"
    else
        [[ $static == 0 && $status == 127 && ! -s $out/$arm.stdout ]]
        cmp "$out/expected" "$out/$arm.stderr"
        if [[ $arm == D ]]; then
            [[ -s $out/D.libraries ]]
            grep -Fx -- '-Ctarget-cpu=x86-64' times/D1/image.flags
            grep -Fx -- '-Ctarget-cpu=x86-64-v3' times/D1/antt_elab.flags
        fi
    fi
)
failed=0
for who in A C D; do
    # Each failure is recorded but cannot prevent testing the other binaries.
    set +e
    (set -e; observe "$who")
    code=$?
    set -e
    if ((code)); then failed=1; fi
done
exit "$failed"
