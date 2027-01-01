#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: a step that takes its outputs or makes them, and one that leaves no module files.

# Runs checked.sh on a made-up step, whose output is a folder of two files.
set -euo pipefail

script=$(realpath bazel/checked.sh)
cd "$(mktemp -d)"
mkdir bin checked
echo compiler > rattle
echo source > lib.rt
echo lib.rt > inputs
echo bin/out > outputs

# run MODE COMMAND ARGUMENT..: the step's own command is always the same, and that one runs COMMAND.
own='bash command' environment={} begun=()
run() {
  local folders flags=()
  case $1 in
    record) folders=("" checked) ;;
    take) folders=(checked "") ;;
    compressed) flags=(--compress); folders=(checked made) && rm -rf made && mkdir made ;;
    keep) folders=(checked made) && rm -rf made && mkdir made ;;
  esac
  rm -rf bin/out
  echo "$2" > command
  bash "$script" "${flags[@]}" "${begun[@]}" bin "" rattle inputs outputs "$environment" "$own" "${folders[@]}" "${@:3}" 2> errors
}

# refuses MESSAGE MODE COMMAND ARGUMENT..
refuses() {
  ! run "${@:2}" && grep -qF "$1" errors || { echo "should say: $1"; cat errors; exit 1; }
}

two_files='mkdir bin/out; echo a > bin/out/a; echo b > bin/out/b'
run record "$two_files; touch checked/extra.tar" step
entry=$(echo checked/*)
[ -f "$entry" ]
run take false step
[ "$(cat bin/out/*)" = $'a\nb' ]
refuses 'has no' take false another
refuses "another's hash" take false BIN/x
own='bash ./command' refuses 'has no' take false step
environment='{"A":"b"}' refuses 'has no' take false step
{ cat "$script"; echo '# another'; } > another.sh
script=$PWD/another.sh refuses 'has no' take false step

# With `keep` it takes what is there, and says so.
run keep false step
[ "$(cat bin/out/*)" = $'a\nb' ]
[ "$(ls made)" = "$(basename "$entry" .tar).taken" ]
# What isn't there it makes, and the next run can take that.
run keep "$two_files" another
[ "$(cat bin/out/*)" = $'a\nb' ]
new=$(basename made/*.tar)
[ ! -e "checked/$new" ]
cp "made/$new" checked
run keep false another
rm "checked/$new"
if run keep false another; then exit 1; fi

# planted TAR_OPTION..: the entry has these members too.
planted() {
  cp whole "$entry"
  tar --absolute-names -rf "$entry" "$@"
  refuses 'a link' take false step
  [ ! -e escaped ]
  [ ! -e bin/out ]
  makes_again 'a link' step
}

# makes_again MESSAGE ARGUMENT..: with `keep`, a refused entry is as good as none.
makes_again() {
  run keep 'mkdir bin/out; echo again > bin/out/a' "${@:2}"
  grep -qF "$1" errors
  [ "$(cat bin/out/*)" = again ]
  [ ! -e escaped ]
  [ "$(cd made && echo *)" = "$(basename "$entry")" ]
  ! cmp -s "made/$(basename "$entry")" "$entry"
}

cp "$entry" whole
echo planted > new
ln -s "$PWD" link
ln new hard
planted --transform 's|^|out/../../escaped/|' new
planted --transform "s|^|$PWD/escaped/|" new
planted --transform 's|^link|out/link|S' --transform 's|^new|out/link/escaped|' link new
planted --transform 's|^|out/|' new hard
planted --transform 's|^/dev|out|' /dev/null
planted --transform 's|^new|../new|' new
planted --transform 's|^new|out/..|' new

# A listing shows the owner before the name. This owner is called like the columns between them, so a name could seem harmless.
owner='0/0 1 1970-01-01 00:00 x'
tar --format=ustar --absolute-names --transform 's|^|/|' -cf forged new
put() { dd of=forged bs=1 seek="$1" conv=notrunc status=none; }
printf %s "$owner" | put 265
printf '%8s' '' | put 148
printf '%06o\0 ' "$(head -c 512 forged | od -An -v -tu1 | awk '{ for (i = 1; i <= NF; i++) sum += $i } END { print sum }')" | put 148
tar --absolute-names -tvf forged | grep -qF " $owner/"
cp whole "$entry"
tar -Af "$entry" forged
refuses 'a link' take false step
[ ! -e bin/out ]

# An entry has one hash, and that is a file. Of two hashes only the last would be unpacked.
mkdir same linked
basename "$entry" .tar > same/key
ln -s ../same/key linked/key
cp whole "$entry"
tar -rf "$entry" -C same key
refuses damaged take false step
makes_again damaged step
cp whole "$entry"
tar --delete -f "$entry" key
tar -rf "$entry" -C linked key
refuses damaged take false step

# What was unpacked is checked too. This stand-in leaves a link there.
tar() {
  command tar "$@" && { [[ $* != *-mxf* ]] || ln -s .. "$6/out/c"; }
}
export -f tar
cp whole "$entry"
refuses 'hides a link' take false step
[ ! -e bin/out ]
makes_again 'hides a link' step
unset -f tar

# And so is each of its files, by the hashes that the step packed with them. This stand-in leaves other bytes in one.
tar() {
  command tar "$@" && { [[ $* != *-mxf* ]] || echo c > "$6/out/a"; }
}
export -f tar
cp whole "$entry"
refuses 'other files' take false step
[ ! -e bin/out ]
makes_again 'other files' step
unset -f tar
# They are read where they end up. This move leaves other bytes there, and the next one leaves nothing. Both say that they worked.
mv() {
  command mv "$@" && { [[ $2 != bin/out ]] || echo c > bin/out/a; }
}
export -f mv
cp whole "$entry"
refuses 'other files' take false step
[ ! -e bin/out ]
makes_again 'other files' step
mv() {
  [[ $2 = bin/out ]] || command mv "$@"
}
cp whole "$entry"
refuses 'other files' take false step
[ ! -e bin/out ]
makes_again 'other files' step
unset -f mv
# An entry can hold other bytes itself, or have no hashes.
mkdir other
tar -xf whole -C other
[ "$(head -n 1 other/key)" = "$(basename "$entry" .tar)" ]
echo c > other/out/a
tar -cf "$entry" -C other out key
refuses 'other files' take false step
makes_again 'other files' step
echo a > other/out/a
tar -cf "$entry" -C other out key
run take false step
basename "$entry" .tar > other/key
tar -cf "$entry" -C other out key
refuses 'other files' take false step
makes_again 'other files' step

# A member that is no result stays in the archive.
cp whole "$entry"
tar -rf "$entry" new
run take false step
[ ! -e bin/new ]

head -c 1536 whole > "$entry"
refuses damaged take false step
makes_again damaged step
# A whole entry of another step, under this one's name.
rm -r checked made
mkdir checked
run record "$two_files" another
entry=$(echo checked/*)
cp whole "$entry"
refuses damaged take false another
makes_again damaged another

mkdir outside
run record "$two_files; rm -r checked; ln -s outside checked" step
[ -z "$(ls outside)" ]

refuses 'a link' record "$two_files; ln -s .. bin/out/c" step
if [ -e checked/packing ] || compgen -G 'checked/*.tar' > /dev/null; then
  echo 'a failed step left a partial or finished archive'
  exit 1
fi

# Compressed records have keys of their own and a repeat with the same inputs gives the same bytes.
run record "$two_files" step
run compressed "$two_files" step
new=$(basename made/*.tar)
[ ! -e "checked/$new" ]
cp "made/$new" first
zstd -qt first
run compressed "$two_files" step
cmp first "made/$new"
cp first "checked/$new"
run compressed false step
[ -f "made/${new%.tar}.taken" ]
[ "$(cat bin/out/*)" = $'a\nb' ]

# A source or compiler edit with the same size and date must not turn a failing step into a hit.
for input in lib.rt rattle; do
  cp -p "$input" original
  LC_ALL=C tr '[:lower:]' '[:upper:]' < original > "$input"
  touch -r original "$input"
  if run compressed false step; then
    echo "took a stale result after editing $input"
    exit 1
  fi
  run compressed "$two_files" step
  edited=$(basename made/*.tar)
  [ -f "made/$edited" ]
  [ "$edited" != "$new" ]
  cat original > "$input"
  touch -r original "$input"
  rm original
  run compressed false step
  [ -f "made/${new%.tar}.taken" ]
done

# A truncated stream, uncompressed entry or complete entry with another key must run the step again.
head -c 12 first > "checked/$new"
run compressed "$two_files" step
grep -qF 'is damaged' errors
cmp first "made/$new"
zstd -qdc first > "checked/$new"
run compressed "$two_files" step
grep -qF 'is damaged' errors
cmp first "made/$new"
run compressed "$two_files" another
cp made/*.tar "checked/$new"
run compressed "$two_files" step
grep -qF 'is damaged' errors
cmp first "made/$new"

# With a folder for receipts, a step leaves one when it begins, another with the same number once its record is whole, and one if
# it was taken. tools/ci/receipts.py says what is in them.
rm -r checked made
mkdir checked made receipts
run record "$two_files" step
entry=$(echo checked/*)
begun=(--begun receipts)
run record "$two_files" step
[ "$(echo checked/*)" = "$entry" ] || { echo 'the folder for receipts changes the key'; exit 1; }
key=$(basename "$entry" .tar)
hash() { sha256sum | cut -d ' ' -f 1; }
out=$(printf '%s  ./%s\n' "$(echo a | hash)" a "$(echo b | hash)" b | hash)

# left KEY ARCHIVE WHAT..: there are these receipts of one step, and no other. MODULES is what it says of its module files.
left() {
  local what archive output files_left number='' file expected=("${@:3}") files=(receipts/*)
  [ ${#files[@]} = ${#expected[@]} ] || { echo "expected ${expected[*]}, got ${files[*]}"; exit 1; }
  for what in "${expected[@]}"; do
    file=$(echo receipts/*."$what")
    [[ $file =~ ^receipts/([[:alnum:]]{8})\.$what$ ]] || { echo "expected a receipt .$what, got ${files[*]}"; exit 1; }
    [ "${number:=${BASH_REMATCH[1]}}" = "${BASH_REMATCH[1]}" ] || { echo "two numbers: ${files[*]}"; exit 1; }
    archive=- output=- files_left=-
    [ "$what" != made ] || files_left=${modules:--}
    [ "$what" = began ] || [ "$2" = - ] || archive=$(hash < "$2")
    [ "$what" = began ] || output=$out
    diff <(printf '%s\n' bin out "$1" "$archive" "$files_left" "$output  out") "$file" || { echo "a wrong receipt .$what"; exit 1; }
  done
  rm receipts/*
}

left "$key" "$entry" began made
run keep false step
left "$key" "$entry" taken
# An entry that is refused counts as none.
cp "$entry" whole
echo damaged > "$entry"
run keep "$two_files" step
left "$key" "made/$key.tar" began made
rm checked/*
# It is refused, dies, or is stopped with this script and all. Its output can also be wrong, or its record cut short.
for ends in false 'kill -9 $$' 'kill -9 $PPID' "$two_files; ln -s .. bin/out/c" "$two_files; rm -r bin/out"; do
  if run keep "$ends" step; then
    echo "passed after: $ends"
    exit 1
  fi
  [ -z "$(ls made)" ]
  left "$key" - began
done

# A step says whether it left module files. With --unfiled its command gets a word more, under the same key.
own='bash command "$@"'
fresh="$two_files; rm -rf bin/out.cache; mkdir -p bin/out.cache/long; cd bin/out.cache"
told="$fresh; "'if [ "${2-}" = --no-module-files ]; then touch no-module-files; else touch long/A.oantt; fi'
run record "$fresh; touch .oantt long/.oantt" step # AnTT passes over a file without a name before its ending
entry=$(echo checked/*)
left "$(basename "$entry" .tar)" "$entry" began made
rm "$entry"
run record "$told" step
entry=$(echo checked/*)
key=$(basename "$entry" .tar)
modules=filed left "$key" "$entry" began made
begun+=(--unfiled)
run record "$told" step
[ "$(echo checked/*)" = "$entry" ] || { echo '--unfiled changes the key'; exit 1; }
modules=unfiled left "$key" "$entry" began made
# What it takes came without these files.
run keep false step
left "$key" "$entry" taken
# Its folder has to say that it has none, and has to have none.
for leaves in : 'touch A.oantt' 'touch A.oantt no-module-files' 'touch long/A.oantt no-module-files'; do
  refuses 'module files' record "$fresh; $leaves" step
  left "$key" - began
done
begun=(--begun receipts) own='bash command'
rm -r checked/* bin/out.cache

# A step without a key leaves receipts too. Nobody can take it, so it needs no list of its inputs and packs nothing.
keyless() {
  rm -rf bin/out
  echo "$1" > command
  bash "$script" "${begun[@]}" --no-key bin "" "" "" outputs "" "$own" "" "" step 2> errors
}
keyless "[ \"\$1\" = step ]; $two_files"
[ "$(cat bin/out/*)" = $'a\nb' ]
left - - began made
for ends in false 'kill -9 $$' 'kill -9 $PPID'; do
  if keyless "$ends"; then
    echo "passed without a key after: $ends"
    exit 1
  fi
  left - - began
done
# Nor does one that leaves no output.
if keyless :; then echo 'passed without an output'; exit 1; fi
grep -qF "isn't there" errors
left - - began
# Each output has the hash of its whole file, also in another module's folder.
printf '%s\n' bin/external/other/out bin/external/other/one > outputs
mkdir -p bin/external/other
echo 'cd bin/external/other; mkdir out; echo a > out/a; echo b > out/b; echo one > one' > command
bash "$script" "${begun[@]}" --no-key bin other "" "" outputs "" "$own" "" ""
diff <(printf '%s\n' bin out - - - "$out  out" "$(echo one | hash)  one") receipts/*.made
rm receipts/*
echo bin/out > outputs

# Without a place for its receipt no step runs.
begun=(--begun absent)
if run keep "$two_files" step || [ -e bin/out ] || keyless "$two_files" || [ -e bin/out ]; then
  echo 'a step ran without a place for its receipt'
  exit 1
fi
