# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: these were a part of steps.sh, and the workspace has only what image/sources lists.
# In a cold build only the last crate has to wait for stage 2.

# The compiler's image, which has antt, for steps.sh. What a kept image was made with is in here and in image/sources, and
# in nothing else. So whatever makes another image has to change one of the two, not only a script that calls this.

RUSTFLAGS=$(grep -o -- '-C[^"]*' bazel/rust.bzl | xargs)
export RUSTFLAGS RUSTC_WRAPPER=$PWD/bootstrap/for-musl.sh
unset CARGO_ENCODED_RUSTFLAGS
musl=x86_64-unknown-linux-musl
workspace=build/cargo/image
image=build/cargo/$musl/release/image
quick_image=build/cargo/$musl/quick/image

# Fails if Cargo has put into this lock file a crate from outside that antt's lacks.
require_same_crates() {
  awk 'NR == FNR { known[$0]; next } /^(source|checksum) / && !($0 in known) { print; found = 1 } END { exit found }' \
    ../antt/Cargo.lock "$1" >&2 || { echo "error: $1 has crates that antt's lock file lacks" >&2; exit 1; }
}

# A compiler may be hostile, so a link or a folder that it left is never moved, copied or followed.
require_plain_files() {
  local file
  for file; do
    [ -f "$file" ] && [ ! -L "$file" ] || { echo "error: $file is not a plain file" >&2; exit 1; }
  done
}

# Cargo hashes a crate's path into its symbols, and that path is relative only inside the workspace. So this copies antt
# into one. The lock file gives it the same versions of crates as antt has. The copies keep their times, or Cargo would
# build all of it again.
lay_out_image() {
  local source place
  rm -rf $workspace
  while read -r source place; do
    case $source:$place in '#'* | : | *:-) continue ;; esac
    place=$workspace/${place:-$source}
    mkdir -p "$(dirname "$place")"
    cp -RLp "../$source" "$place" || { echo "error: bootstrap/image/sources lists $source" >&2; exit 1; }
  done < bootstrap/image/sources
  chmod u+w $workspace/Cargo.lock
}

# require_listed_sources RECORD: fails if the image was made from a file elsewhere than in the workspace. Cargo writes the
# record beside what it links. It has each file that rustc read for a crate of ours, and what a build script says it read.
# `ls` fails if one of them is gone. GNU's realpath accepts that, and macOS's doesn't.
require_listed_sources() {
  awk '{ gsub(/\\ /, "\001"); n = split($0, file, " "); for (i = 2; i <= n; i++) { gsub("\001", " ", file[i]); print file[i] } }' "$1" |
    tr '\n' '\0' | xargs -0 sh -c 'ls -d -- "$@" > /dev/null && realpath -- "$@"' sh | HERE=$(realpath $workspace)/ awk '
      index($0, ENVIRON["HERE"]) != 1 { print "error: the image is made from " $0 ", which bootstrap/image/sources lacks"; bad = 1 }
      $0 == ENVIRON["HERE"] "facade/src/lib.rs" { complete = 1 }
      END { if (!complete) print "error: Cargo has no whole record of what the image is made from"; exit bad || !complete }' >&2 || exit 1
}

# build_image [PROFILE [WAIT_DIR]]. From stage 2 on they share one image. So that everyone's is the same, it gets none of the
# caller's variables. Cargo still reads its configuration files. The profile `quick` makes $quick_image, which does the
# same and is slow.
build_image() {
  local barrier=()
  # Only the libraries get v3. for-musl.sh keeps the final crate at baseline for startup.
  # Put the option first so even a local Cargo cache made with v3 everywhere is distinct.
  local RUSTFLAGS=$RUSTFLAGS units=()
  if [[ $musl == x86_64-unknown-linux-musl && ${1:-release} == release ]]; then
    RUSTFLAGS="-Ctarget-cpu=x86-64-v3 $RUSTFLAGS"
    units=(--config profile.release.package.antt-elab.codegen-units=4)
  fi
  lay_out_image
  if [ "${2:-}" ]; then
    # In an empty target directory the binary has to be built. Its wrapper takes these files once stage 2 is done.
    barrier=(RATTLED_STAGE2="$PWD/$2")
  else
    require_plain_files build/stage2/{antt.shims,rattle.imports}
    cp build/stage2/{antt.shims,rattle.imports} $workspace
  fi
  env -i -C ../antt PATH="$PATH" HOME="$HOME" ${CARGO_HOME:+"CARGO_HOME=$CARGO_HOME"} ${RUSTUP_HOME:+"RUSTUP_HOME=$RUSTUP_HOME"} \
    RUSTFLAGS="$RUSTFLAGS" RUSTC_WRAPPER="$RUSTC_WRAPPER" "${barrier[@]}" \
    cargo rustc --profile "${1:-release}" ${JOBS:+--jobs "$JOBS"} --offline --target $musl --target-dir "$CARGO_TARGET_DIR" \
    "${units[@]}" --manifest-path "$PWD/$workspace/Cargo.toml" --bin image -- -Lnative=. -Clink-arg=--build-id=sha1
  require_same_crates $workspace/Cargo.lock
  require_listed_sources "$CARGO_TARGET_DIR/$musl/${1:-release}/image.d"
}
