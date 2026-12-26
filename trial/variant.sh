#!/usr/bin/env bash
# variant.sh NAME: has ARM64 Linux's compiler use macOS's convention, or that with one mistake.
set -euo pipefail
from=rattle/targets/aarch64-macos/adapters/src/convention.rt
to=rattle/targets/aarch64-linux/adapters/src/convention.rt
[ "$1" = linux ] && exit 0
cp "$from" "$to"
case $1 in
  macos) ;;
  unnamed) sed -i 's/    if is_unnamed {/    if is_unnamed \&\& value.size > 8 {/' "$to" ;;       # `...` like other arguments
  structs) sed -i 's/    if value.is_struct {/    if value.is_struct \&\& value.size > 8 {/' "$to" ;;  # packs small structs
  wide) sed -i 's/Some(Slot::Part(start, size)), None)/Some(Slot::Stack(start)), None)/' "$to" ;;       # stores eight bytes
  *) exit 1 ;;
esac
if [ "$1" != macos ] && cmp -s "$from" "$to"; then echo "the mistake wasn't planted"; exit 1; fi
diff "$from" "$to" || true
