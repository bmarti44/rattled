#!/bin/bash
# Cargo runs rustc through this. It passes everything on to the build's own wrapper, but for the last step of the image,
# which it runs several times instead, two at once and each on a core of its own.
own=@TOP@/src/rattle/bootstrap/for-musl.sh
export TRACE=@TOP@/out/image.trace
if [[ " $* " != *" --crate-name image "* ]]; then
  [ -e @TOP@/parallel ] && set -- "$@" -Zthreads=4
  exec @TOP@/bin/trace "$own" "$@"
fi
[ ! -e @TOP@/parallel ] || exit 1 # only the crates below it count there

run() { # NAME PROCESSORS SETTING
  local words=() word last=
  for word in "${args[@]}"; do
    [ "$last" != --out-dir ] || word=@TOP@/variants/$1
    words+=("$word") last=$word
  done
  mkdir -p "@TOP@/variants/$1"
  local began=$EPOCHREALTIME
  if [ "$3" ]; then export MALLOC_CONF=$3; fi
  taskset -c "$2" @TOP@/bin/trace "$own" "${words[@]}" > "@TOP@/variants/$1.log" 2>&1 || echo "FAILED: $1"
  echo "$1 on $2: $(awk -v a="$began" -v b="$EPOCHREALTIME" 'BEGIN { printf "%.1f", b - a }') s" >> @TOP@/out/variants.txt
}

args=("$@")
huge=thp:always,metadata_thp:always
(run plain-1 0,1 "") & (run huge-1 2,3 "$huge") & wait
(run huge-keep 0,1 "$huge,dirty_decay_ms:-1,muzzy_decay_ms:-1") & (run plain-2 2,3 "") & wait
# Cargo gets the last of them.
for ((i = 0; i < ${#args[@]}; i++)); do
  [ "${args[i]}" != --out-dir ] || cp -a @TOP@/variants/plain-2/. "${args[i + 1]}/"
done
