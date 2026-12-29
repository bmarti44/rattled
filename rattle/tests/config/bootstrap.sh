#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# ../../bootstrap.sh has to refuse wrong arguments before it removes the last build, and to keep the last
# compiler if it fails.
set -euo pipefail

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work"/{bootstrap,build/stage5}
cp bootstrap.sh "$work"
cp bootstrap/seed.sh "$work/bootstrap"
cat > "$work/bootstrap/steps.sh" << 'END'
fetch_crates() { :; }
lay_out_image() { :; }
prepare_image() { :; }
build_antt() { exit 7; }
END
cp /bin/true "$work/compiler"
cp /bin/true "$work/build/stage5/rattle"
touch "$work"/{text,build/rattle}
cd "$work"

ends() {
  local expected=$1 status=0
  shift
  ./bootstrap.sh "$@" 2> said || status=$?
  if [ $status != "$expected" ]; then
    echo "bootstrap.sh $* ended with $status, not $expected:" >&2
    cat said >&2
    exit 1
  fi
}

for wrong in '' missing text build --help build/stage5/rattle; do
  ends 2 "$wrong"
done
ends 2 compiler compiler
grep -q '^usage: ' said
[ -e build/stage5/rattle ]

# With a right one the build begins.
ends 7 compiler
[ ! -e build/stage5/rattle ]
ends 7
[ -e build/rattle ]

# seed STATUS TEXT: `--seed` ends so, says that, and leaves the last build.
export SEED_URL=file://$work/seed.zst
seed() {
  touch build/stage5/rattle
  ends "$1" --seed
  grep -qF "$2" said || { echo "bootstrap.sh --seed didn't say: $2" >&2; cat said >&2; exit 1; }
  [ -e build/stage5/rattle ] # the last build stays
}
pin() { echo "$(sha256sum < "$1" | cut -d ' ' -f 1) commit run" > bootstrap/seed; }

echo '# None is pinned yet.' > bootstrap/seed
seed 1 'pins no seed'
pin compiler
seed 1 "can't download"
echo 'not packed' > seed.zst
seed 1 'zstd can unpack'
zstd -q --force text -o seed.zst
seed 1 "hasn't the SHA-256"
[ ! -e build/seed ]
zstd -q --force compiler -o seed.zst
ends 7 --seed
cmp compiler build/seed
ends 2 --seed compiler

# A seed that can't build these sources ends the build there, and it says so. Another compiler has no such text.
cat > bootstrap/steps.sh << 'END'
build_antt() { :; }
generate_sources() { :; }
fetch_crates() { :; }
lay_out_image() { :; }
prepare_image() { echo $BASHPID > beside; sleep 100; }
compile() {
  until [ -s beside ]; do sleep 0.1; done
  false
  echo "went on" >&2
}
link() { echo "went on" >&2; }
END
mkdir bootstrap/mounts
cp /bin/true bootstrap/mounts/generate.sh
lacks() { if grep -F "$1" said >&2; then echo "bootstrap.sh said that" >&2; exit 1; fi; }
ends 1 --seed
grep -qF 'too old for these sources' said
lacks 'went on'
ends 1 compiler
lacks 'too old'
for ((tries = 0; tries < 50; tries++)); do kill -0 "$(cat beside)" 2> /dev/null || break; sleep 0.1; done
[ $tries -lt 50 ] || { echo "what ran beside the stages goes on after the build has ended" >&2; exit 1; }
