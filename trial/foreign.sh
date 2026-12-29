#!/bin/bash
# TRIAL. A program with C code, built over the cache on the disk: foreign.sh COMPILER FOLDER. The image is what the system's
# linker makes of the imports and the C code. The imports come from the files that a first build leaves, which can't link.
set -euo pipefail
tried=$(realpath "$1")
mkdir -p "$2"
cd "$2"
rattle=$tried/build/rattle library=$tried/build/release/library
read -ra names < "$tried/build/release/crates"
given=() objects=()
for it in "${names[@]}"; do given+=("$it=$library/$it.rti") objects+=("$library/$it.rts"); done
listed=$(IFS=,; echo "${names[*]}")

cat > ffi.rt << 'END'
#![allow(unproved_code)]
unsafe extern "C" { safe fn getpid() -> i32; safe fn doubled(n: i32) -> i32; }
fn offset() -> u8 { 0 }
pub fn checked(n: u8) -> u8 { if getpid() > 0 && doubled(21) == 42 { n + offset() } else { 0 } }
END
echo 'pub fn through(n: u8) -> u8 { ffi::checked(n) }' > mid.rt
echo 'fn main() -> u8 { mid::through(7) }' > app.rt
echo 'int doubled(int n) { return 2 * n; }' > shim.c
cc -c shim.c

build() {
    HOME=$PWD/home "$rattle" build --unproved --library-crates "$listed" "$@" --crate-name app "${given[@]}" \
        ffi=ffi.rt,core mid=mid.rt,core,ffi app=app.rt,core,mid
}
runs() { local status=0; "./$1" || status=$?; [[ $status == "$2" ]] || { echo "!! $1 gives $status, and not $2"; exit 1; }; }
kept() { cat home/.cache/rattled/crates/*/list | sha256sum; }

mkdir home
if build --disk-cache=on --output none 2> said; then echo '!! it links without an image'; exit 1; fi
cat said
"$rattle" imports --crate-name app --output imports.o home/.cache/rattled/crates/*/*.rts "${objects[@]}"
cc -o image imports.o shim.o
before=$(kept)
build --disk-cache=on --image image --output with
build --disk-cache=off --image image --output without
runs with 7
runs without 7
[[ $(kept) == "$before" ]] || { echo '!! another image made a crate anew'; exit 1; }
sed -i 's/{ 0 }$/{ 1 }/' ffi.rt
build --disk-cache=on --image image --output with 2> said
cat said
runs with 8
! grep -q 'this build ran' said || exit 1
echo 'a program with C code: fine over the cache'
