#!/bin/bash
# The optimized image: how long its last step takes, and whether huge pages make it faster without a change of its bytes.
set -euo pipefail
top=$PWD
grep -m1 'model name' /proc/cpuinfo
lscpu | grep -E 'Thread|Core|L2|L3|NUMA|Hyper' || true
cat /sys/devices/system/cpu/cpu*/topology/thread_siblings_list | sort -u
echo "huge pages: $(cat /sys/kernel/mm/transparent_hugepage/enabled), $(cat /sys/kernel/mm/transparent_hugepage/defrag)"
mkdir -p out bin variants earlier
gcc -O2 -o bin/trace src/trial/trace.c
sed "s|@TOP@|$top|g" src/trial/note.sh > bin/note.sh
chmod +x bin/note.sh
tar --zstd -xf kept/kept.tar.zst -C earlier
(cd src/antt && rustup toolchain install && rustup target add x86_64-unknown-linux-musl && cargo fetch --quiet)
cd src/rattle
source bootstrap/steps.sh
mkdir -p build/stage2
cp "$top"/earlier/stage2/{antt.shims,rattle.imports} build/stage2/
TIMEFORMAT='TIME %R s on the clock, %U s of user, %S s of system'
RUSTC_WRAPPER=$top/bin/note.sh

echo "#### the image, its last step four times"
time build_image 2>&1 | tail -3
cat "$top/out/variants.txt"
sha256sum "$image" "$top/earlier/$(sed 's|^build/||' <<< "$image")" "$top"/variants/*/image*
grep -h -i -E 'warning|error|jemalloc|conf' "$top"/variants/*.log | sort | uniq -c | head || true

echo "#### its other crates, with a parallel front end"
touch "$top/parallel"
mv "$CARGO_TARGET_DIR" "$CARGO_TARGET_DIR.one"
mkdir -p "$CARGO_TARGET_DIR"
cp -a "$CARGO_TARGET_DIR.one/image" "$CARGO_TARGET_DIR/"
time build_image > "$top/out/parallel.log" 2>&1 || true
tail -2 "$top/out/parallel.log"
rm "$top/parallel"
same=0 other=0
while read -r file; do
  if cmp -s "$CARGO_TARGET_DIR.one/$file" "$CARGO_TARGET_DIR/$file"; then same=$((same + 1)); else other=$((other + 1)); echo "  differs: $file"; fi
done < <(cd "$CARGO_TARGET_DIR.one" && find . \( -name '*.rlib' -o -name '*.rmeta' \) | sort)
echo "of the crates' files $same are the same and $other differ"

echo "#### the longest steps"
sort -k1,1n "$top/out/image.trace" | awk '{ printf "%7.1f s on the clock, %7.1f of user, %5.1f of system, %5.2f GiB, %9d faults: %s %s %s\n", $2 - $1, $3, $4, $5 / 1048576, $6, $9, $10, $11 }' | sort -rn | head -40
