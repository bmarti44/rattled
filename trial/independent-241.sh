#!/usr/bin/env bash
# By the Rattled project. Recheck the program from the exact builds and compare all three copies.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
target=$1
system=${target#*-}
case "$target" in aarch64-linux|aarch64-macos) ;; *) exit 2;; esac
export LC_ALL=C
# Match the hashes printed by the compiler recheck and the program build.
case "$system" in
  linux)
    echo '55df77b241b9129af8ccec4b1d95a83f9db3cd8ea30efcd3287aa1f3ccce2f6d  compiler/verified' | sha256sum -c
    sha256sum -c <<'SUMS'
a97b910bd3ec6952092f9d49a1f8fee5d386e897f3c227fce48304d41b037016  packed/proofs.tar.zst
6c48a5b4403adc8e5b0316e359b7985441966c42c2841212fd4e08819330f18d  packed/antt
2ec952e54afd04e7bcca0fab52dd80f2b279200be3c19e6ad6e0dd4b0512968b  packed/antt-core
a4f48f641baffa78be14f7e59aaeafcf36f3acf823a5449cce94d9e950a34f83  packed/listing
SUMS
    pinned=e68bedd0aba4da7279ce1420cabc5df0526aba25589be64f0ac46122073c47a3 ;;
  macos)
    echo 'b5c9861177075b3c09da513f21a6e9f473b84e3e3eb4f2345ffbe0d2459f5e0e  compiler/verified' | sha256sum -c
    sha256sum -c <<'SUMS'
4af747ee02b1648180e6e12af0648a1f6f71fb5ca92e225ea3299200252a636a  packed/proofs.tar.zst
6c48a5b4403adc8e5b0316e359b7985441966c42c2841212fd4e08819330f18d  packed/antt
2ec952e54afd04e7bcca0fab52dd80f2b279200be3c19e6ad6e0dd4b0512968b  packed/antt-core
a4f48f641baffa78be14f7e59aaeafcf36f3acf823a5449cce94d9e950a34f83  packed/listing
SUMS
    pinned=cbfa6b4233280bc9face80919a7eec49450992708607c172c4d2c712e03cfcb7 ;;
esac
(cd packed && sha256sum --check --strict sums)
(cd compiler && sha256sum --check --strict verified.sha256)
test -s compiler/verified.compiles
chmod +x compiler/verified packed/{antt,antt-core,listing}
mkdir proof compare
tar -C proof --zstd -xf packed/proofs.tar.zst
rm packed/proofs.tar.zst
export BIN=$PWD/proof ANTT=$PWD/packed/antt ANTT_CORE=$PWD/packed/antt-core LISTING=$PWD/packed/listing
export RUN_UNDER='' KERNEL=both JOBS=4 PROCESS_MEMORY=60GiB COMPILER=$PWD/compiler
out=$RUNNER_TEMP/independent
folder=tests/programs/counter
export SAME_AS=$BIN/$folder/counter MIR=$out/counter.mir
mkdir "$out"
cp packed/counter.txt compare/
grep -qxF 'VERDICT for //tests/programs/counter:counter' compare/counter.txt
grep -qF "target: $target, as the compiler says" compare/counter.txt
grep -qxF 'axioms: none' compare/counter.txt
grep -xFf packed/ordered.txt compare/counter.txt | cmp packed/ordered.txt -
hash=$(sha256sum < "$SAME_AS" | cut -d' ' -f1)
test "$hash" = "$pinned"
grep '^executable:' compare/counter.txt | grep -F "SHA-256 $hash"
rattle/bootstrap/recheck/for-target.sh "$target" "$system" "$out/laid" ordered
"$out/laid/rattle/bootstrap/recheck/caches.sh" "$folder" > "$out/listed"
wc -l "$out/listed"
mapfile -t caches < "$out/listed"
"$out/laid/rattle/bootstrap/recheck/mir.sh" "$LISTING" "$folder" > "$MIR"
test -s "$MIR"
sha256sum "$MIR"
WORK=$out/work tools/ci/measure.py independent rattle/bootstrap/recheck/by-compiler/recheck.sh \
  --ordered "$target" counter "$out/counter" "${caches[@]}"
test -x "$out/counter"
cmp "$out/counter" "$SAME_AS"
echo "$hash  $out/counter" | sha256sum -c
cp "$out/counter" compare/
echo "Independent executable, program build, and verdict agree on $hash"
