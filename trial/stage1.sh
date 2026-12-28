#!/bin/bash
# stage1.sh VARIANT: the whole evaluation by AnTT, as bootstrap.sh runs it.
source trial/common.sh
use "$1"
folder=build/trial/$1
say "stage 1 with $1"
time compile_with_antt "$folder/by-antt" 2>&1 | grep -v '^not compiled\|^skipped' | while IFS= read -r line; do echo "$(date +%T) $line"; done
sha256sum "$folder/by-antt"
python3 -I "$TRIAL/usage.py" "$USAGE" | tee "$OUT/usage-$1.md"
du -sh "$folder"/* | tee "$OUT/sizes-$1.txt"
df -h .
mkdir -p "$OUT/seed-$1" # to compare
cp "$folder/by-antt" "$OUT/seed-$1/"
(cd "$folder/by-antt.work" && tar -c items stubs Layout statics skipped batches uncompiled) | zstd -q -9 > "$OUT/lists-$1.tar.zst"
