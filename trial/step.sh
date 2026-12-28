#!/bin/bash
# TRIAL. Stands for the compiler in Bazel's steps. A proof step starts from the files that antt wrote for the same crate and
# step in the state before, if there are any.
real=REAL work=WORK keep=KEEP
case $1 in contracts | theorem) ;; *) exec "$real" "$@" ;; esac
for ((i = 1; i <= $#; i++)); do
  [ "${!i}" != --output ] || { next=$((i + 1)) output=${!next}; }
done
key=${output#*/bin/}
key=${key//\//_} cache=$output.cache kept=$work/kept/$key files=$work/files/$key
mkdir -p "$cache" "$work"/{kept,files,said}
run() {
  local TIMEFORMAT='%U %S'
  { time "$real" "$@" 2> "$work/said/$key"; } 2> "$work/time-$key"
}
taken=no status=0
if [ $keep = yes ] && [ -d "$kept" ]; then
  cp -r "$kept/." "$cache"
  # A file's time of reading then moves when it is read, so it shows which ones the step has looked at.
  find "$cache" -type f -exec touch -a -d @0 {} +
  taken=yes
fi
touch "$work/began-$key"
began=$(date +%s.%N)
run "$@" || status=$?
ended=$(date +%s.%N)
if [ $status != 0 ] && [ $taken = yes ]; then
  echo "WRONG $key: refused with kept files" >> "$work/wrong"
  head -c 2000 "$work/said/$key" >> "$work/wrong"
  find "$cache" -mindepth 1 -delete
  rm -f "$output"
  taken=refused status=0 began=$(date +%s.%N)
  touch "$work/began-$key"
  run "$@" || status=$?
  ended=$(date +%s.%N)
fi
cat "$work/said/$key" >&2
[ $status = 0 ] || exit $status
(cd "$cache" && find . -name '*.oantt' -printf '%A@ %T@ %s %P\n') > "$files"
stat -c %.Y "$work/began-$key" >> "$files"
read -r user system < "$work/time-$key"
echo "$key $taken $began $ended $user $system" >> "$work/steps"
if [ $keep = yes ]; then
  # Files that this step neither read nor wrote are of an earlier state, and go.
  mkdir -p "$work/new"
  cp -r "$cache" "$work/new/$key"
fi
