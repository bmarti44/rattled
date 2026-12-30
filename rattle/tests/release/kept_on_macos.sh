#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# kept_on_macos.sh [RELEASE]: tests what ../../rattle-run does otherwise on a Mac to keep AnTT's files, with macOS's own bash,
# stat, ls, find and shasum. kept.sh has the rest, on Linux.
#
# RELEASE is a folder with rattle-run and with build/, whose build/release may be a link. Without it, it is the checkout, after
# `bazel build //bazel:release`.
set -euo pipefail

release=$(cd "${1:-$(dirname "$0")/../..}" && pwd)
work=$(mktemp -d)
trap 'chmod -R u+w "$work"; rm -rf "${work:?}"' EXIT
cd "$work"
export XDG_CACHE_HOME=$PWD/cache
kept=$XDG_CACHE_HOME/rattled/kept
printf 'fn main() -> u8 {\n    let mut n: u8 = 1;\n    for _ in 0..3 {\n        n = n / 2 + 1;\n    }\n    n\n}\n' > small.rt

# A copy, so that a case can replace a file, but with the disk's own copies. The first link may point elsewhere during a run.
mkdir -p copy/build one
cp "$release/rattle-run" copy
cp -c "$release"/build/rattle{,.dylib} copy/build
cp -RLc "$release/build/release" one/release
chmod -R u+w one
ln -s "$PWD/one/release" copy/build/release

# A request for a Linux-only mode must leave the last good answer intact.
files=(small.theorem small.theorem.axioms small.theorem.left_out)
for file in "${files[@]}"; do printf '%s\n' "$file" > "$file"; done
if copy/build/rattle theorem --crate-name small --proved --incremental --holds-library \
    --output small.theorem small.rt </dev/null >said 2>&1; then
  echo "WRONG: started a held session on macOS"
  exit 1
fi
grep -F 'error: `--holds-library` works only on Linux' said
for file in "${files[@]}"; do printf '%s\n' "$file" | cmp - "$file"; done

failed=0
wrong() {
  echo "WRONG: $1"
  cat said
  failed=1
}
# run TITLE TOOK [OPTION...]: proves small.rt. TOOK is whether it takes kept files.
run() {
  local status=0 took=no began=$SECONDS
  /bin/bash copy/rattle-run --output out "${@:3}" small.rt > said 2>&1 || status=$?
  ! grep -q 'takes the proofs of an earlier run that still hold' said || took=yes
  echo "$1: status $status, took files: $took, $((SECONDS - began)) s"
  [ $took = "$2" ] || wrong "$1: whether it took files"
  [ $status = 0 ] && grep -q '^rattle-run: proved that each function of small is safe and keeps its contract' said &&
    [ -x out ] || wrong "$1: it should make a proved program"
}
# refused TITLE: the same, and it says that it neither takes nor keeps any.
refused() {
  run "$1" no
  grep -q 'neither takes nor keeps proofs' said || wrong "$1: it doesn't say so"
}

run 'the first run' no
run 'nothing edited' yes
# Homebrew's ls can come first, and has no -e to show an access list. Only the Mac's own ls can check it.
mkdir other
printf '#!/bin/bash\nexit 2\n' > other/ls
chmod +x other/ls
PATH=$PWD/other:$PATH run 'another ls comes first' yes
run 'told to take nothing' no --disk-cache=off
chmod 755 "$kept"
refused 'others have a right'
chmod 700 "$kept"
chmod +a 'everyone allow list,search' "$kept"
refused 'an access list gives others a right'
chmod -N "$kept"
run 'closed again' yes
sed -i '' 's,n / 2,n / 4,' small.rt
run 'an edit' yes

# rattle-run copies the kept files just before the step.
mkdir early
printf '#!/bin/bash\nmv "%s/one" "%s/aside" && mv "%s/aside" "%s/one"\nexec /bin/cp "$@"\n' "$PWD" "$PWD" "$PWD" "$PWD" > early/cp
chmod +x early/cp
echo '== a folder above the release moves away meanwhile, and comes back'
status=0
PATH=$PWD/early:$PATH /bin/bash copy/rattle-run --output out small.rt > said 2>&1 || status=$?
[ "$status $(tail -n 1 said)" = '1 error: the compiler, its library or a folder above them changed during this run. Run it again.' ] && [ ! -e out ] ||
  wrong 'it should end with that error'
run 'and after it' yes

# Read the whole list. With pipefail an early exit can give the writer a broken pipe.
file=$(find "$kept" -name '*.oantt' | sed -n '1p')
printf x >> "$file"
run 'damage' no
own=$(echo "$kept"/*)
name=$(printf 'a%.0s' {1..64})
mkdir "$kept/notes" "$kept/$name"
touch "$kept/$name/made-by-rattle-run"
touch -t "$(date -v-15d +%Y%m%d%H%M)" "$kept"/{notes,"$name"} "$own"
run 'after a pause of more than two weeks' yes
[ -d "$own/state" ] && [ -d "$kept/notes" ] && [ ! -e "$kept/$name" ] || wrong 'what it deleted after two weeks'

cp one/release/library/core.contracts another
mv another one/release/library/core.contracts
run 'with another file of the library' no
cp copy/build/rattle.dylib another
mv another copy/build/rattle.dylib
run 'with another library of the compiler' no
(ulimit -S -n 500 && run 'with another limit' no && exit $failed) || failed=1
run 'as it was' yes
# Even under a different name the compiler loads rattle.dylib beside it.
mv copy/build/rattle copy/build/renamed
ln -s renamed copy/build/rattle
run 'a link to a renamed compiler' no
run 'with that compiler again' yes
cp copy/build/rattle.dylib another
mv another copy/build/rattle.dylib
run 'another library beside the renamed compiler' no
echo "== the end, failed: $failed"
exit $failed
