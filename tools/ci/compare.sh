#!/usr/bin/env bash
# Throwaway: one compiler builds the same programs and itself with two sources of std, and every object is compared.
set -euo pipefail
mkdir -p difference
report=$PWD/difference/summary.txt
cd rattle
tar -C build/kept --zstd -xf build/published/kept.tar.zst
source bootstrap/steps.sh
export ANTT_CACHE_DIR=$PWD/build/antt-cache
install -D build/kept/antt build/cargo/release/antt
install -D build/kept/image "$image"
[ -e build/compiler/cli/source-hash/src/lib.rt ] || { generate_sources; bootstrap/mounts/generate.sh; }
cp build/rattle build/compiler-used
sha256sum build/compiler-used | tee "$report"
mv library build/library-as_is
cp -a ../main/rattle/library build/library-old
for it in later last inner; do cp -a build/library-as_is build/library-$it; done
file=third_party/rust/std/src/fs/file.rt calls=std/src/fs/file/other_calls.rt
# Right before `other_calls`, right after it, and inside it.
sed -i '/^mod listing;$/d; s/^mod other_calls;$/mod listing;\nmod other_calls;/' build/library-later/$file
sed -i '/^mod listing;$/d; s/^mod other_calls;$/mod other_calls;\nmod listing;/' build/library-last/$file
sed -i '/^mod listing;$/d' build/library-inner/$file
mkdir -p build/library-inner/std/src/fs/file/other_calls
mv build/library-inner/std/src/fs/file/listing.rt build/library-inner/std/src/fs/file/other_calls/listing.rt
sed -i 's/pub(super) fn call_read_entries/pub(crate) fn call_read_entries/' build/library-inner/std/src/fs/file/other_calls/listing.rt
sed -i '0,/^use crate::fs::File;$/s//mod listing;\n\nuse crate::fs::File;/' build/library-inner/$calls
grep -n '^mod\|^pub(crate) mod' build/library-{later,last}/$file build/library-inner/$calls | tee -a "$report"
mkdir -p build/one/directories
cp -a tests/files/directories/src build/one/directories/src
echo 'deps = ["//library/std"],' > build/one/directories/BUILD.bazel
for side in old as_is later last inner; do
  ln -sfn "build/library-$side" library
  mkdir -p "build/bytes/$side"
  if (compile build/compiler-used "build/bytes/$side" build/one/directories && link build/compiler-used "build/bytes/$side" directories) > build/log 2>&1; then
    sha256sum "build/bytes/$side/directories" | tee -a "$report"
    cp "build/bytes/$side/directories" "../difference/$side"
    (nm -n "build/bytes/$side/directories" || true) > "../difference/$side.names" 2>&1
  else
    echo "$side doesn't build: $(tail -n 5 build/log | tr '\n' ' ' | cut -c 1-900)" | tee -a "$report"
  fi
done
exit 0
