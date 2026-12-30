#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
#
# Time the library in a clean Bazel tree. These records are only for this trial,
# made on this machine from its checkout. Nothing is uploaded for reuse.
set -euo pipefail
export LC_ALL=C
lscpu | grep -E 'Model name|^CPU\(s\):'
cd rattle
sha256sum build/rattle
mkdir -p build/checked
test -z "$(ls -A build/checked)"
work=$(mktemp -d)

# Hash the files that the next steps read, including the theorems. Each
# comparison is between steps in the same configuration, after a clean.
answers() {
  (
    cd bazel-bin
    find -L library -type f ! -path '*.cache/*' ! -path '*.record/*' \
      \( -name '*.theorem' -o -name '*.records' -o -name '*.contracts' -o -name '*.below' -o -name '*.axioms' \
         -o -name '*.bodies' -o -name '*.rmeta' -o -name '*.o' -o -name '*.left_out' -o -name '*.interface' \) -print0 |
      sort -z | xargs -r0 sha256sum
  ) > "$work/$1.answers"
  grep -F '.theorem' "$work/$1.answers" | tail -4
  wc -l "$work/$1.answers"
}

build() {
  local name=$1 loads=$2 mode=$3
  echo "### $name with $loads loads and checked=$mode"
  bazelisk clean >/dev/null
  /usr/bin/time -f "BUILD $name %e elapsed, %U user, %S system" \
    bazelisk build --noshow_progress --define=target=aarch64-macos "--define=loads=$loads" "--define=checked=$mode" //library/std
  answers "$name"
  find -L bazel-bin -path '*.record/*.taken' -printf '%f\n' | sort > "$work/$name.taken"
  find -L bazel-bin -path '*.record/*.tar' -printf '%f\n' | sort > "$work/$name.made"
  echo "COUNTS $name $(wc -l < "$work/$name.taken") taken and $(wc -l < "$work/$name.made") made"
  du -sh build/checked
}

build original plain keep
test -s "$work/original.made"
test ! -s "$work/original.taken"
# Include the cost of compression and unpacking separately from the proof steps.
echo '{}' > build/checked-makers.json
/usr/bin/time -f 'PACK %e elapsed' ../tools/ci/kept_proofs.py pack
ls -l build/checked-proofs/checked.tar.zst
/usr/bin/time -f 'UNPACK %e elapsed' tar --zstd -xf build/checked-proofs/checked.tar.zst -C build/checked
build again plain keep
diff -u "$work"/{original,again}.answers
test -s "$work/again.taken"
build changed ordered keep
build fresh ordered off
diff -u "$work"/{fresh,changed}.answers
build first plain off
diff -u "$work"/{first,original}.answers
echo "All compared files agree with clean builds."

