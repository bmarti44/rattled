#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
#
# install.sh: installs one release of Rattled for the user who runs it. It never needs root.
# install.sh --use VERSION: goes back to a release that is already installed, or forward again. Each release has this
# script too, so for the one in use it is ~/.local/share/rattled/current/tools/ci/install.sh.
#
# Each release has a folder of its own in ~/.local/share/rattled, and ~/.local/bin gets links to the commands of the
# current one. Which one that is changes last, so an update that fails leaves the release before it in place. To remove
# a release, go to another one first. Then rename its folder to .old, so that nobody can go to half of it, and delete that.
# If an installation was killed, a folder .new.* is left there, which can go too.

set -euo pipefail

# pack-release fills these in: the version, and the SHA-256 of the archive for each processor.
version=''
# shellcheck disable=SC2034 # install_it reads them by the processor's name
x86_64='' aarch64=''

# All is in a function, so a download that is cut off runs nothing.
main() {
  local home=${XDG_DATA_HOME:-$HOME/.local/share}/rattled bin=$HOME/.local/bin file said there again
  local commands=(rattle-run build/rattle build/antt build/antt-core)
  if [ "${1:-}" = --use ] && [ $# = 2 ]; then
    version=$2
    [[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[a-z0-9.]+)?$ && -d $home/$version ]] ||
      stop "$version isn't installed. These are: $(cd "$home" && echo [0-9]*)"
  elif [ $# != 0 ] || [ -z "$version" ]; then
    stop "usage: install.sh [--use VERSION]"
  fi
  for file in "${commands[@]}"; do ours "$bin/${file#build/}"; done
  [ -d "$home/$version" ] || install_it "$home"

  again="Rename it to $version.old, and install $version again"
  whole "$home/$version"
  # Two machines can share a home, and an emulator could run the other one's compiler.
  there=$(< "$home/$version/rattle/build/VERSION")
  [[ $there == *" for $(uname -m)-linux, "* ]] ||
    stop "$home/$version is another machine's: it has ${there%%,*}, and this is $(uname -m)"
  said=$("$home/$version/rattle/build/rattle" --version) || stop "the compiler of $version doesn't run here"
  [[ $said == "rattled $version for "* ]] || stop "$home/$version isn't that release. Its compiler says: $said"

  mkdir -p "$bin"
  for file in "${commands[@]}"; do point "$bin/${file#build/}" "$home/current/rattle/$file"; done
  point "$home/current" "$version"
  echo "Installed: $said, with \`rattle\`, \`rattle-run\`, \`antt\` and \`antt-core\`"
  if [ "$(uname -m)" = aarch64 ]; then
    echo "ARM64 is tested, and a program with one thread can have a verdict. One with threads can't by a release: that takes a"
    echo "second compiler, which only a checkout builds, and no recheck covers such a program yet."
    echo "What that means is under \"ARM64\" in $home/current/rattle/docs/THREAT_MODEL_DETAILS.md"
  fi
  [[ :$PATH: == *":$bin:"* ]] || echo "Add $bin to your PATH to call them."
}

stop() {
  echo "error: $1" >&2
  exit 1
}

# whole FOLDER: each file is as it was packed. The list of hashes in it is there to notice damage, such as by a bad disk.
# Whoever changes a file on purpose could change the list too.
whole() {
  local sums=rattle/build/sums differs
  if [ ! -f "$1/$sums" ]; then
    [ "${1##*/}" = 0.1.0 ] || stop "$1 isn't whole: it has no $sums. $again"
    for file in "${commands[@]}" build/VERSION build/release/crates; do
      [ -e "$1/rattle/$file" ] || stop "$1 isn't whole: it has no rattle/$file. $again"
    done
    echo "0.1.0 has no list of hashes, so nothing checks what is in its files"
    return
  fi
  echo "Comparing each file with the list of hashes, which reads 3 GB"
  differs=$(cd "$1" && LC_ALL=C sha256sum --check --quiet --strict $sums 2> /dev/null) ||
    stop "$1 is damaged, in $(head -n 1 <<< "${differs:-$sums}"). $again"
}

# ours PATH: nothing is there, or a link to our own folder.
ours() {
  [[ ! -e $1 && ! -L $1 || $(readlink "$1") == "$home"/* ]] || stop "$1 is there and isn't ours"
}

# point LINK TARGET: there is a link at each moment, also if two of these run at once.
point() {
  local new
  new=$(mktemp -d "$1.XXXXXX")
  ln -s "$2" "$new/link"
  mv -T "$new/link" "$1"
  rmdir "$new"
}

install_it() {
  local machine name command
  machine=$(uname -m)
  [[ $(uname -s) == Linux && $machine == @(x86_64|aarch64) ]] || stop "this release is for Linux on x86-64 and ARM64"
  name=rattled-$version-$machine-linux
  for command in curl sha256sum tar zstd; do
    command -v $command > /dev/null || stop "it needs $command"
  done
  mkdir -p "$1"
  work=$(mktemp -d -p "$1" .new.XXXXXX)
  trap 'rm -rf "$work"' EXIT

  echo "Downloading $name (about 350 MB, and 3 GB once it is unpacked)"
  curl -fL --progress-bar -o "$work/packed" \
    "${RATTLED_URL:-https://github.com/bmarti44/rattled/releases/download/v$version}/$name.tar.zst"
  echo "${!machine}  $work/packed" | sha256sum --check --quiet || stop "the download isn't the file that was released"
  zstd -qdc --long=27 "$work/packed" | tar -x -C "$work"
  "$work/$name/rattle/build/rattle" --version > /dev/null || stop "the compiler doesn't run here"
  sync -f "$work/$name" # or a power cut could leave the new name with empty files
  mv -T "$work/$name" "$1/$version"
}

main "$@"
