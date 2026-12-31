#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: a step can take its outputs if they are there and else make and pack them, and the hash
# is of the compiler that runs, the command, the environment and this script too.

# Takes [--compress] [--begun FOLDER] BIN REPOSITORY COMPILER INPUTS OUTPUTS ENVIRONMENT COMMAND CHECKED RECORD ARGUMENT.., where INPUTS and OUTPUTS
# list files. REPOSITORY is Bazel's name for this workspace, which is empty unless another module is the root. ENVIRONMENT
# says what the rule sets, and Bazel gives a step nothing else.
#
# The folder CHECKED holds a step's outputs under a hash of the compiler, the environment, the command, the arguments, every
# input and this script. So a rule or a script that let something pass is mended for what was kept too. If they aren't
# there, the step runs and packs them into the folder RECORD. Either folder can be empty, for a step that never takes them or
# never runs. If both are given, an entry that is refused counts as none, and RECORD says in KEY.taken which one was taken.
#
# A step that is refused, dies or is stopped leaves no RECORD, since Bazel deletes what it wrote. So a step that runs leaves a
# mark in FOLDER, which isn't Bazel's: the file KEY.XXXXXXXX with the name of its first output. Once RECORD is whole, the
# mark's name ends in .ended. ../../tools/ci/kept_proofs.py reads them.
#
# Raise this number to make all that was ever kept worthless: 1
set -euo pipefail
shopt -s inherit_errexit
export LC_ALL=C

# ARM64 jobs move several GiB of proofs between machines. Compress one step at a time to bound the disk used.
compression=() reading=()
if [ "$1" = --compress ]; then
  compressor=$(command -v zstd) || { echo "error: --compress requires zstd" >&2; exit 1; }
  compression=(-I 'zstd -T1 -1')
  reading=(--zstd)
  shift
fi
begun=
if [ "$1" = --begun ]; then
  begun=$2
  shift 2
fi

bin=$1 repository=$2 compiler=$3 inputs=$4 outputs=$5 environment=$6 command=$7 checked=$8 record=$9
shift 9

# Prints each word with its paths as they are when this workspace is the root, and with BIN for Bazel's
# output folder, whose name depends on options that no proof reads.
portable() {
  set -- "${@//"external/$repository/"/}"
  set -- "${@//"external/$repository+"/external/+}"
  printf '%s\0' "${@//"$bin/"/BIN/}"
}

if sed "s|^$bin/||; s/^.//" "$inputs" | grep -F -e "external/$repository/" -e "external/$repository+" >&2; then
  echo "error: that input's path would get another's hash" >&2
  exit 1
fi

if printf '%s\n' "$@" | grep -F BIN/ >&2; then
  echo "error: that argument would get another's hash" >&2
  exit 1
fi

sums=$(xargs -d '\n' sha256sum -- < "$inputs")
mapfile -t sums <<< "$sums"
key=$({
  sha256sum < "$0"
  sha256sum < "$compiler"
  if [ "${#compression[@]}" -gt 0 ]; then
    portable "${compression[@]}"
    sha256sum < "$compressor"
  fi
  portable "$environment" "$command" $# "$@"
  portable "${sums[@]}" | sort -z; } | sha256sum)
key=${key%% *}

bin+=${repository:+/external/$repository}
mapfile -t results < "$outputs"
results=("${results[@]#"$bin/"}")

# has_only_files ENTRY: only files and folders, with names that stay below the folder that they are unpacked in, and one hash.
# An entry can be large, so this lists it once. A line that it can't read counts as a link. Owners are shown as numbers, since
# a name could look like the columns after it.
has_only_files() {
  local members columns='^[-d][^ ]{9} +[0-9]+/[0-9]+ +[0-9]+ [0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2} '
  members=$(tar "${reading[@]}" --numeric-owner --absolute-names -tvf "$1") || refuse "$1 is damaged"
  [ "$(grep -cE "${columns}key\$" <<< "$members")" = 1 ] || refuse "$1 is damaged"
  ! grep -qvE "$columns" <<< "$members" && ! grep -qE "$columns(/|(.*/)?\.\.(/|\$))" <<< "$members"
}

# refuse MESSAGE
refuse() {
  echo "error: $1" >&2
  exit 1
}

# take ENTRY: runs in a subshell, since a refusal ends it.
take() (
  has_only_files "$1" || refuse "$1 has a link, a special file or a name that leaves its folder"
  # What was unpacked is checked again, and whose it is, before it gets its place.
  taken=$(mktemp -d -p "$bin")
  trap 'rm -rf "$taken"' EXIT
  tar "${reading[@]}" --no-same-owner --no-same-permissions -mxf "$1" -C "$taken" "${results[@]}" key || refuse "$1 is damaged"
  [ -z "$(find "$taken" ! -type d ! \( -type f -links 1 \))" ] || refuse "$1 hides a link or a special file"
  [ "$(< "$taken/key")" = "$key" ] || refuse "$1 is damaged"
  for result in "${results[@]}"; do
    rm -rf "${bin:?}/$result" && mv "$taken/$result" "$bin/$result" || exit 2
  done
)

entry=$checked/$key.tar
if [ "$checked" ] && [ -f "$entry" ]; then
  status=0
  take "$entry" || status=$?
  if [ $status = 0 ]; then
    [ -z "$record" ] || touch "$record/$key.taken"
    exit
  fi
  [[ $record && $status = 1 ]] || exit 1
  echo "So the step runs" >&2
elif [ -z "$record" ]; then
  echo "error: build/checked has no ${results[0]} for this compiler, source and options" >&2
  echo "Unpack the release's there, or build with --define checked=off to check it yourself." >&2
  exit 1
fi

if [ "$begun" ]; then
  new=$(mktemp "$begun/new.XXXXXXXX")
  echo "${results[0]}" > "$new"
  mark=$begun/$key.${new##*.}
  mv "$new" "$mark"
fi
bash -c "$command" - "$@"
# The step can write here too.
rm -rf "$record"
mkdir "$record"
# An entry ends with its own hash, so one that is cut or renamed shows.
last=$(mktemp -d)
trap 'rm -f "$record/packing"; rm -r "$last"' EXIT
echo "$key" > "$last/key"
# A failed test job can still compare the steps that finished. Publish each archive only once it is complete.
entry=$record/packing
tar "${compression[@]}" --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner --mode=u=rwX,go=rX,a-st --hard-dereference \
  -cf "$entry" -C "$bin" "${results[@]}" -C "$last" key
has_only_files "$entry" || refuse "${results[0]} has a link or a special file"
mv "$entry" "$record/$key.tar"
[ -z "$begun" ] || mv "$mark" "$mark.ended"
