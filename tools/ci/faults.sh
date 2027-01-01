#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# faults.sh VERSION FOLDER [PART...]: installs the release whose files are in FOLDER, and then kills it, fills its disk and
# its memory, and damages its files. Each time there has to be an error or the right result: no broken installation that
# is in use, no old or cut program under the name of a new one. It goes on after a failure, and ends with status 1.
#
# It is for a machine of GitHub's: it mounts small disks with sudo, and takes 12 GB of disk and most of an hour.

set -euo pipefail

version=$1 files=$(realpath "$2")
parts=("${@:3}")
[ ${#parts[@]} != 0 ] || parts=(install build disk damage cache memory)
work=$(realpath "$(mktemp -d)")
export HOME=$work/home RATTLED_URL=file://$files
unset XDG_DATA_HOME
export XDG_CACHE_HOME=none # so rattle-run keeps no proofs, or each build but the first would take some. 0.2 has no option
store=$HOME/.local/share/rattled bin=$HOME/.local/bin
archive=$files/rattled-$version-$(uname -m)-linux.tar.zst
failed=0
mkdir -p "$HOME" "$work/small"
cd "$work"
trap 'sudo umount -q "$work/small" || true; rm -rf "${work:?}"' EXIT

wrong() {
  echo "WRONG: $*"
  failed=1
}

# from_nothing: the last build took no proofs of an earlier one.
from_nothing() { ! grep -q 'takes the proofs of an earlier run' said || wrong "a build took kept proofs"; }

# try COMMAND...: runs it, keeps what it says in `said` and its status in $status.
try() {
  status=0
  "$@" > said 2>&1 || status=$?
  from_nothing
}

# killed SECONDS COMMAND...: kills it, and all that it started, after this time.
killed() {
  local job
  setsid "${@:2}" > said 2>&1 &
  job=$!
  sleep "$1"
  kill -KILL -- "-$job" 2> /dev/null || true
  wait "$job" 2> /dev/null || true
  from_nothing
}

# moments COUNT SECONDS: so many moments, spread over this time.
moments() { awk -v n="$1" -v all="$2" 'BEGIN { for (i = 1; i <= n; i++) printf "%.3f\n", all * i / n }'; }

# flip FILE PLACE: changes one bit.
flip() {
  python3 -I -c '
import sys
with open(sys.argv[1], "r+b") as file:
    file.seek(int(sys.argv[2])); byte = file.read(1)[0]
    file.seek(int(sys.argv[2])); file.write(bytes([byte ^ 1]))' "$1" "$2"
}

# small SIZE: an empty disk of this size, in the folder `small`.
small() {
  sudo umount -q "$work/small" || true
  sudo mount -t tmpfs -o "size=$1,mode=777" none "$work/small"
}

# use VERSION
use() { bash "$files/install.sh" --use "$1"; }

# Takes the release away, with what a killed installation left.
forget() { rm -rf "${store:?}/${version:?}" "${store:?}"/.new.*; }

# The old release is in use, and nothing else is there, whatever went wrong before.
begin_anew() {
  forget
  use 0.0.0 > /dev/null
}

# A release that is there already, with just enough in it for the installer.
old_release() {
  local build=$store/0.0.0/rattle/build
  mkdir -p "$build/release" "$bin"
  touch "$store/0.0.0/rattle/rattle-run" "$build"/{antt,antt-core,release/crates}
  echo "rattled 0.0.0 for $(uname -m)-linux, commit 0" > "$build/VERSION"
  printf '#!/bin/sh\necho "rattled 0.0.0 for %s-linux, commit 0"\n' "$(uname -m)" > "$build/rattle"
  chmod +x "$build/rattle"
  (cd "$store/0.0.0" && find . -type f -exec sha256sum {} + > "$work/sums" && mv "$work/sums" rattle/build/sums)
  use 0.0.0
}

# in_use VERSION...: one of these is in use, and works.
in_use() {
  local now
  now=$("$bin/rattle" --version | cut -d ' ' -f 2) || now=nothing
  [[ " $* " == *" $now "* ]] || wrong "$now is in use, after: $(tail -n 3 said)"
}

# Whatever is there under the release's name has all of its files.
whole_or_none() {
  [ ! -e "$store/$version" ] || diff -r "$store/$version" whole > differs 2>&1 || wrong "a broken installation: $(head -n 3 differs)"
}

# refused WORDS COMMAND...: it fails and says so, and the old release stays in use.
refused() {
  try "${@:2}"
  [ $status != 0 ] || wrong "it took it: ${*:2}"
  grep -qF -- "$1" said || wrong "no word of \"$1\": $(tail -n 3 said)"
  in_use 0.0.0
  [ ! -e "$store/$version" ] || wrong "$version is there"
  begin_anew
}

part_install() {
  local it size took start at compiler=$store/$version/rattle/build/rattle
  echo "== an archive that is cut or changed, and an installer that is cut"
  mkdir bad
  cp "$files/install.sh" bad
  size=$(stat -c %s "$archive")
  head -c $((size / 2)) "$archive" > "bad/${archive##*/}"
  refused "the download isn't the file that was released" env RATTLED_URL="file://$work/bad" bash bad/install.sh
  cp "$archive" bad
  flip "bad/${archive##*/}" $((size / 2))
  refused "the download isn't the file that was released" env RATTLED_URL="file://$work/bad" bash bad/install.sh
  size=$(stat -c %s "$files/install.sh")
  for it in $(seq 1 12); do
    head -c $((size * it / 13)) "$files/install.sh" > bad/install.sh
    try bash bad/install.sh
    in_use 0.0.0
    [ ! -e "$store/$version" ] || wrong "an installer cut at $it/13 installs"
    begin_anew
  done
  rm -r bad

  echo "== an installation on a full disk"
  for it in 100M 1G; do
    small $it
    mkdir small/rattled
    cp -R "$store/0.0.0" small/rattled
    ln -s 0.0.0 small/rattled/current
    try env XDG_DATA_HOME="$work/small" HOME="$work/small" bash "$files/install.sh"
    [ $status != 0 ] || wrong "it installs on a disk of $it"
    [ ! -e "small/rattled/$version" ] || wrong "half a release on a disk of $it"
    [ "$(readlink small/rattled/current)" = 0.0.0 ] || wrong "a disk of $it: the old release isn't in use"
    tail -n 1 said
  done
  small 1M

  echo "== an installation that is killed"
  start=$(date +%s)
  bash "$files/install.sh"
  took=$(($(date +%s) - start))
  echo "it takes $took s"
  use 0.0.0
  mv "$store/$version" whole
  for it in $(moments 20 "$took"); do
    killed "$it" bash "$files/install.sh"
    in_use 0.0.0 "$version"
    whole_or_none
    begin_anew
  done
  killed "$((took / 2))" bash "$files/install.sh"
  try bash "$files/install.sh"
  [ $status = 0 ] || wrong "after a kill it doesn't install: $(cat said)"
  in_use "$version"
  whole_or_none
  for it in $(moments 40 0.4); do
    killed "$it" bash "$files/install.sh" --use 0.0.0
    in_use 0.0.0 "$version"
    killed "$it" bash "$files/install.sh" --use "$version"
    in_use 0.0.0 "$version"
  done

  echo "== damage after the installation"
  begin_anew
  mv whole "$store/$version"
  cp "$compiler" compiler
  size=$(stat -c %s compiler)
  for it in $(seq 1 20); do # until there is a place without which it still says its version
    at=$((size * it / 21))
    cp compiler "$compiler"
    flip "$compiler" $at
    ! timeout 20 "$compiler" --version > /dev/null 2>&1 || break
  done
  echo "one bit at $at of $size"
  use 0.0.0
  for it in "--use $version" ""; do
    # shellcheck disable=SC2086 # two words or none
    try bash "$files/install.sh" $it
    [ $status != 0 ] || wrong "install.sh $it takes a damaged compiler"
    grep -F rattle/build/rattle said || wrong "it doesn't name the damaged file: $(tail -n 3 said)"
    in_use 0.0.0
    use 0.0.0 > /dev/null
  done
  cp compiler "$compiler"
  time use "$version"
}

# new_or_none FILE WHEN: it is the program that the build should give, or isn't there.
new_or_none() {
  [ ! -e "$1" ] || cmp -s "$1" right || wrong "$2: $1 has $(stat -c %s "$1") bytes, and the new program $(stat -c %s right)"
}

part_build() {
  local it took start
  echo "== a build that fails, over an old program"
  echo 'fn main() -> u8 { 1 + ' > broken.rt
  for it in "" --unproved; do
    printf '\177ELF, and old' > program
    # shellcheck disable=SC2086 # a word or none
    try rattle-run $it --output program broken.rt
    [ $status != 0 ] || wrong "it builds"
    [ ! -e program ] || wrong "rattle-run $it --output: the old program is there after an error"
  done

  echo "== a build that is killed"
  start=$(date +%s%N)
  rattle-run --output program hello.rt
  took=$(awk -v all=$(($(date +%s%N) - start)) 'BEGIN { print all / 1e9 }')
  echo "a build takes $took s"
  for it in $(moments 40 "$took"); do
    printf '\177ELF, and old' > program
    killed "$it" rattle-run --output program hello.rt
    new_or_none program "killed after $it s"
  done
  rattle-run --output program hello.rt
  cmp program right || wrong "the build after a kill differs"
}

part_disk() {
  local it where
  for where in temporary target; do
    echo "== a build with little disk: $where"
    for it in 4k 16k 32k 64k 128k 256k 512k 1M 2M 4M 8M 16M 32M 64M 256M; do
      small $it
      rm -f program
      if [ $where = temporary ]; then
        try env TMPDIR="$work/small" rattle-run hello.rt
        [ $status != 0 ] || grep -qx hello said || wrong "a disk of $it: it says $(cat said)"
      else
        try rattle-run --output "$work/small/program" hello.rt
        new_or_none small/program "a disk of $it"
        [ $status != 0 ] || [ -e small/program ] || wrong "a disk of $it: status 0 and no program"
      fi
      echo "$it: status $status, $(tail -n 1 said | cut -c 1-200)"
      [ $status != 0 ] || break
      [ -s said ] || wrong "a disk of $it: no error is said"
    done
    [ "$status" = 0 ] || wrong "it never builds"
  done
}

part_damage() {
  local file seen=0
  echo "== one bit in each kind of file that a build may read"
  while read -r file; do
    cp "$file" kept
    flip "$file" $(($(stat -c %s "$file") / 2))
    rm -f program
    try rattle-run --output program hello.rt
    echo "${file#"$store"/}: status $status, $(grep -m 1 error said | cut -c 1-160 || true)"
    new_or_none program "a bit in $file"
    [ $status != 0 ] || [ -e program ] || wrong "$file: status 0 and no program"
    seen=$((seen + 1))
    [ $status = 0 ] || [ -s said ] || wrong "$file: no error is said"
    cp kept "$file"
  done < <(
    cd "$store/$version/rattle/build/release"
    find library/{core,std}.* crates logic.hashes -type f -size +0 -printf "$PWD/%p\n"
    find logic.checked logic -type f -printf "%s $PWD/%p\n" | sort -rn | awk 'NR % 60 == 1 && ++n <= 12 { print $2 }'
  )
  [ $seen -ge 25 ] || wrong "only $seen files were damaged" # 32 in 0.1.0
}

part_cache() {
  local it start took lib=$store/$version/antt/lib
  echo "== a check of proofs that is killed again and again, with one cache"
  start=$(date +%s)
  ANTT_CACHE_DIR=$work/fresh antt check "$lib" > said 2>&1
  took=$(($(date +%s) - start))
  echo "a check takes $took s"
  export ANTT_CACHE_DIR=$work/cache
  for it in $(moments 20 "$((took / 4 + 1))"); do killed "$it" antt check "$lib"; done
  try antt check "$lib"
  [ $status = 0 ] || wrong "it fails after the kills: $(tail -n 5 said)"
  diff <(cd fresh && find . -name '*.oantt' | sort) <(cd cache && find . -name '*.oantt' | sort) ||
    wrong "the cache has other files than a fresh one"
  try antt-core --kernel both --show std.Nat.add_comm cache
  [ $status = 0 ] || wrong "the kernels refuse the cache: $(tail -n 5 said)"
  unset ANTT_CACHE_DIR
}

part_memory() {
  local it
  echo "== a build with little memory"
  for it in 50M 100M 200M 400M 800M 1600M 3200M 6400M 12G; do
    rm -f program
    try sudo systemd-run --quiet --scope --uid="$(id -u)" --gid="$(id -g)" -p "MemoryMax=$it" -p MemorySwapMax=0 \
      env HOME="$HOME" PATH="$PATH" rattle-run --output "$work/program" "$work/hello.rt"
    echo "$it: status $status, $(tail -n 1 said | cut -c 1-200)"
    new_or_none program "$it of memory"
    [ $status != 0 ] || break
  done
  if [ "$status" != 0 ] || [ ! -e program ]; then wrong "it never builds"; fi
}

old_release
[[ " ${parts[*]} " != *" install "* ]] || part_install
[ -e "$store/$version" ] || bash "$files/install.sh"
export PATH=$bin:$PATH
in_use "$version"
printf '#[unconfined]\nfn main() {\n    println!("hello");\n}\n' > hello.rt
rattle-run --output right hello.rt
[ "$(./right)" = hello ]
for it in "${parts[@]}"; do [ "$it" = install ] || "part_$it"; done
if [ -e "$HOME/.cache/rattled" ] || [ -e none ]; then
  wrong "rattle-run kept proofs"
else
  echo "rattle-run took and kept no proofs"
fi
[ $failed = 0 ] || { echo "Something is wrong, see WRONG above"; exit 1; }
echo passed
