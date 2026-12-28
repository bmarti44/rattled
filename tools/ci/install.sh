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
#
# macOS has bash 3.2 and BSD's tools, and there it uses nothing else.

set -euo pipefail

# pack-release fills these in: the version, and the SHA-256 of the archive for each machine. Linux has the first two.
version=''
x86_64='' aarch64=''
aarch64_macos=''

# All is in a function, so a download that is cut off runs nothing.
main() {
  local home=${XDG_DATA_HOME:-$HOME/.local/share}/rattled bin=$HOME/.local/bin path=$PATH
  local this file said there again sha256=(sha256sum)
  local commands=(rattle-run build/rattle build/antt build/antt-core)
  if [ "${1:-}" = --use ] && [ $# = 2 ]; then
    version=$2
    [[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[a-z0-9.]+)?$ && -d $home/$version ]] ||
      stop "$version isn't installed. These are: $(cd "$home" && echo [0-9]*)"
  elif [ $# != 0 ] || [ -z "$version" ]; then
    stop "usage: install.sh [--use VERSION]"
  fi
  this=$(machine)
  if [ "$this" = aarch64-macos ]; then
    PATH=/usr/bin:/bin:/usr/sbin:/sbin # Homebrew's tools take other options
    sha256=(shasum -a 256)
  fi
  for file in "${commands[@]}"; do ours "$bin/${file#build/}"; done
  [ -d "$home/$version" ] || install_it "$home"

  again="Rename it to $version.old, and install $version again"
  whole "$home/$version"
  # Two machines can share a home, and an emulator could run the other one's compiler.
  there=$(< "$home/$version/rattle/build/VERSION")
  [[ $there == *" for $this, "* ]] ||
    stop "$home/$version is another machine's: it has ${there%%,*}, and this is $this"
  said=$("$home/$version/rattle/build/rattle" --version) || stop "the compiler of $version doesn't run here"
  said=${said%%$'\n'*} # on a Mac it has a second line
  [[ $said == "rattled $version for "* ]] || stop "$home/$version isn't that release. Its compiler says: $said"

  mkdir -p "$bin"
  for file in "${commands[@]}"; do point "$bin/${file#build/}" "$home/current/rattle/$file"; done
  point "$home/current" "$version"
  echo "Installed: $said, with \`rattle\`, \`rattle-run\`, \`antt\` and \`antt-core\`"
  if [ "$this" = aarch64-linux ]; then
    echo "ARM64 is tested, and a program with one thread can have a verdict. One with threads can't by a release: that takes a"
    echo "second compiler, which only a checkout builds, and no recheck covers such a program yet."
    echo "What that means is under \"ARM64\" in $home/current/rattle/docs/THREAT_MODEL_DETAILS.md"
  fi
  if [ "$this" = aarch64-macos ]; then
    echo "On a Mac it builds programs without proofs, and proves their functions. It makes no proved program there yet, and"
    echo "a verdict that counts comes only from Linux. See \"On a Mac\" in $home/current/README.md"
  fi
  [[ :$path: == *":$bin:"* ]] || echo "Add $bin to your PATH to call them."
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
  echo "Comparing each file with the list of hashes, which reads all of them"
  differs=$(cd "$1" && LC_ALL=C "${sha256[@]}" --check --quiet --strict $sums 2> /dev/null) ||
    stop "$1 is damaged, in $(head -n 1 <<< "${differs:-$sums}"). $again"
}

# machine: the name that a release has for this one.
machine() {
  case $(uname -s) in
    Linux) echo "$(uname -m)-linux" ;;
    Darwin)
      # In a shell under Rosetta, uname says x86_64.
      [ "$(/usr/sbin/sysctl -n hw.optional.arm64 2> /dev/null)" = 1 ] || stop "on a Mac, a release needs one of Apple's processors"
      echo aarch64-macos
      ;;
    *) stop "no release is for $(uname -s)" ;;
  esac
}

# ours PATH: nothing is there, or a link to our own folder. macOS sometimes can't read a link just as it is replaced.
ours() {
  local try
  for try in 1 2 3 4 5; do
    [[ ! -e $1 && ! -L $1 || $(readlink "$1") == "$home"/* ]] && return
    [ $try = 1 ] || sleep 0.1
  done
  stop "$1 is there and isn't ours"
}

# point LINK TARGET: there is a link at each moment, also if two of these run at once.
point() {
  local new
  new=$(mktemp -d "$1.XXXXXX")
  ln -s "$2" "$new/link"
  rename "$new/link" "$1"
  rmdir "$new"
}

# rename FROM TO: TO never becomes a folder that FROM is moved into.
rename() {
  if [ "$this" = aarch64-macos ]; then
    perl -e 'rename $ARGV[0], $ARGV[1] or die "error: $ARGV[1]: $!\n"' "$1" "$2"
  else
    mv -T "$1" "$2"
  fi
}

install_it() {
  local name=rattled-$version-$this kind=zst size='350 MB, and 4 GB' sum system command
  case $this in
    x86_64-linux) sum=$x86_64 ;;
    aarch64-linux) sum=$aarch64 ;;
    aarch64-macos) sum=$aarch64_macos kind=xz size='210 MB, and 2 GB' ;; # its tar reads .xz without another program
    *) sum='' ;;
  esac
  [ -n "$sum" ] || stop "this release has no files for $this"
  if [ "$this" = aarch64-macos ]; then
    system=$(sw_vers -productVersion)
    [ "${system%%.*}" -ge 15 ] || stop "it needs macOS 15 or later, and this is $system"
  else
    for command in curl sha256sum tar zstd; do
      command -v $command > /dev/null || stop "it needs $command"
    done
  fi
  mkdir -p "$1"
  work=$(mktemp -d "$1/.new.XXXXXX")
  trap 'rm -rf "$work"' EXIT

  echo "Downloading $name (about $size once it is unpacked)"
  curl -fL --progress-bar -o "$work/packed" \
    "${RATTLED_URL:-https://github.com/bmarti44/rattled/releases/download/v$version}/$name.tar.$kind"
  unpack "$sum" "$work/packed" "$work"
  "$work/$name/rattle/build/rattle" --version > /dev/null || stop "the compiler doesn't run here"
  # Or a power cut could leave the new name with empty files.
  if [ "$this" = aarch64-macos ]; then sync; else sync -f "$work/$name"; fi
  rename "$work/$name" "$1/$version"
}

# unpack SHA256 FILE FOLDER
unpack() {
  echo "$1  $2" | "${sha256[@]}" --check --quiet || stop "the download isn't the file that was released"
  if [ "$this" = aarch64-macos ]; then
    tar -xf "$2" -C "$3"
  else
    zstd -qdc --long=27 "$2" | tar -x -C "$3"
  fi
}

main "$@"
