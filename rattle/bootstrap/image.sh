# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: these were a part of steps.sh, and the workspace has only what image/sources lists.
# In a cold build only the last crate waits for stage 2. The x86-64 release image uses a pinned profile.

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

profile_limit=67108864
require_profile_size() {
  local bytes
  bytes=$(wc -c < "$1")
  if (( bytes > profile_limit )); then
    echo "error: $1 exceeds the profile limit of 64 MiB" >&2
    exit 1
  fi
}

verify_profile() {
  require_profile_size "$1"
  if [[ $(sha256sum < "$1") != "$2  -" ]]; then
    echo "error: the profile from $3 failed the SHA-256 in bootstrap/image/profile.sha256" >&2
    exit 1
  fi
}

# Publish only complete, verified downloads. Keep the temporary file on the same filesystem as its destination.
download_profile() (
  local from=https://github.com/bmarti44/rattled/releases/download/toolchain/$1 temp
  mkdir -p build/profiles
  cd build/profiles || exit 1
  temp=$(mktemp .profile.XXXXXXXX)
  trap 'rm -f "$temp"' EXIT
  curl -q --proto '=https' --fail --silent --show-error --location --retry 3 --max-filesize "$profile_limit" "$from" > "$temp" ||
    { echo "error: cannot download $from. For an offline build put it in build/profiles/$1" >&2; exit 1; }
  verify_profile "$temp" "$2" "$from"
  mv "$temp" "$1"
)

# Set the caller's profile to the file name that Cargo and antt-elab's stamp will see. Check the actual input to LLVM
# even on a cache hit. The name never ends in .sha256, which get-compiler takes for a published compiler.
image_profile() {
  local pin=bootstrap/image/profile.sha256 sum cached
  require_plain_files "$pin"
  if ! read -r sum < "$pin" || [[ ! $sum =~ ^[0-9a-f]{64}$ ]] || ! printf '%s\n' "$sum" | cmp -s - "$pin"; then
    echo "error: expected one SHA-256 in $pin" >&2
    exit 1
  fi
  profile=image-$sum.profdata
  cached=build/profiles/$profile
  if [[ -L build/profiles ]]; then
    echo "error: build/profiles must not be a symbolic link" >&2
    exit 1
  fi
  if [[ ! -e $cached && ! -L $cached ]]; then download_profile "$profile" "$sum"; fi
  require_plain_files "$cached"
  cp -p "$cached" "$workspace/$profile"
  verify_profile "$workspace/$profile" "$sum" "$cached"
  location=(RATTLED_PROFILE_DIR="$PWD/$workspace")
  RUSTFLAGS+=" -Cllvm-args=-pgso=false -Cprofile-use=$profile"
}

# require_listed_sources RECORD [PROFILE]: fails if the image was made from a file elsewhere than in the workspace. Cargo writes the
# record beside what it links. It has each file that rustc read for a crate of ours, and what a build script says it read.
# `ls` fails if one of them is gone. GNU's realpath accepts that, and macOS's doesn't.
require_listed_sources() {
  awk '{ gsub(/\\ /, "\001"); n = split($0, file, " "); for (i = 2; i <= n; i++) { gsub("\001", " ", file[i]); print file[i] } }' "$1" |
    tr '\n' '\0' | xargs -0 sh -c 'ls -d -- "$@" > /dev/null && realpath -- "$@"' sh | HERE=$(realpath $workspace)/ PROFILE_FILE=${2:-} awk '
      index($0, ENVIRON["HERE"]) != 1 { print "error: the image is made from " $0 ", which bootstrap/image/sources lacks"; bad = 1 }
      $0 == ENVIRON["HERE"] "facade/src/lib.rs" { complete = 1 }
      $0 == ENVIRON["HERE"] ENVIRON["PROFILE_FILE"] { profile = 1 }
      END {
        if (!complete) print "error: Cargo has no whole record of what the image is made from"
        if (ENVIRON["PROFILE_FILE"] && !profile) { print "error: Cargo did not record " ENVIRON["PROFILE_FILE"]; bad = 1 }
        exit bad || !complete
      }' >&2 || exit 1
}

# build_image [PROFILE [WAIT_DIR]]. From stage 2 on they share one image. So that everyone's is the same, it gets none of the
# caller's variables. Cargo still reads its configuration files. The profile `quick` makes $quick_image, which does the
# same and is slow.
build_image() {
  local barrier=()
  # Only the libraries get v3. for-musl.sh keeps the final crate at baseline for startup.
  # Put the option first so even a local Cargo cache made with v3 everywhere is distinct.
  local RUSTFLAGS=$RUSTFLAGS units=() profile='' location=()
  lay_out_image
  if [[ $musl == x86_64-unknown-linux-musl && ${1:-release} == release ]]; then
    RUSTFLAGS="-Ctarget-cpu=x86-64-v3 $RUSTFLAGS"
    image_profile
    units=(--config profile.release.package.antt-elab.codegen-units=4)
  fi
  if [ "${2:-}" ]; then
    # In an empty target directory the binary has to be built. Its wrapper takes these files once stage 2 is done.
    barrier=(RATTLED_STAGE2="$PWD/$2")
  else
    require_plain_files build/stage2/{antt.shims,rattle.imports}
    cp build/stage2/{antt.shims,rattle.imports} $workspace
  fi
  env -i -C ../antt PATH="$PATH" HOME="$HOME" ${CARGO_HOME:+"CARGO_HOME=$CARGO_HOME"} ${RUSTUP_HOME:+"RUSTUP_HOME=$RUSTUP_HOME"} \
    RUSTFLAGS="$RUSTFLAGS" RUSTC_WRAPPER="$RUSTC_WRAPPER" "${location[@]}" "${barrier[@]}" \
    cargo rustc --profile "${1:-release}" ${JOBS:+--jobs "$JOBS"} --offline --target $musl --target-dir "$CARGO_TARGET_DIR" \
    "${units[@]}" --manifest-path "$PWD/$workspace/Cargo.toml" --bin image -- -Lnative=. -Clink-arg=--build-id=sha1
  require_same_crates $workspace/Cargo.lock
  require_listed_sources "$CARGO_TARGET_DIR/$musl/${1:-release}/image.d" "$profile"
}
