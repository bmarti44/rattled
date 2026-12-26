#!/usr/bin/env bash
# Throwaway: one compiler builds the same programs and itself with two sources of std, and every object is compared.
set -euo pipefail
mkdir -p difference
report=$PWD/difference/summary.txt
cd rattle
tar -C build/kept --zstd -xf build/published/kept.tar.zst
source bootstrap/steps.sh
export ANTT_CACHE_DIR=$PWD/build/antt-cache
install -D build/kept/antt build/cargo/release/antt
install -D build/kept/image "$image"
[ -e build/compiler/cli/source-hash/src/lib.rt ] || { generate_sources; bootstrap/mounts/generate.sh; }
cp build/rattle build/compiler-used
sha256sum build/compiler-used | tee "$report"
mv library build/library-new
cp -a ../main/rattle/library build/library-old
{ diff -rq build/library-old build/library-new || true; } | tee ../difference/sources.txt | wc -l | sed 's/$/ files of library differ between the two sources/' | tee -a "$report"
failed= count=0
eval "$(declare -f optimize | sed 's|compiler/cli/rattle|$target|g; s/^optimize ()/optimize_any ()/')"

# compared NAME PROGRAM
compared() {
  local file name same=0 other=() differ=()
  [ "$(cd "build/bytes/old/$1" && ls)" = "$(cd "build/bytes/new/$1" && ls)" ] || differ+=("the lists of files")
  for file in "build/bytes/old/$1"/*; do
    name=$(basename "$file")
    if cmp -s "$file" "build/bytes/new/$1/$name"; then same=$((same + 1))
    elif [[ $name != *.* ]]; then # only finished programs count, since an object also holds names and numbers of items
      differ+=("$name")
      mkdir -p ../difference/{old,new}/"$1"
      cp "$file" "../difference/old/$1/"; cp "build/bytes/new/$1/$name" "../difference/new/$1/"
    else other+=("$name"); fi
  done
  echo "$1: $same files equal ($(ls "build/bytes/old/$1" | grep -c 'object$') objects), objects or programs that differ: ${#differ[@]} ${differ[*]:0:9}; other files that differ: ${other[*]:0:9}" | tee -a "$report"
  (cd build/bytes && sha256sum {old,new}/"$1/$2") | tee -a "$report"
  [ ${#differ[@]} = 0 ] || failed="$failed $1"
  count=$((count + 1))
}

# built SIDE NAME LEVEL TARGET LINK_OPTION..
built() {
  local folder=build/bytes/$1/$2 target=$4 compiler=build/compiler-used
  ln -sfn "build/library-$1" library
  mkdir -p "$folder"
  case $3 in
    baseline) compile $compiler "$folder" "$target" ;;
    dev) optimize_any $compiler "$folder" ;;
    O3) optimize_any $compiler "$folder" -O3 ;;
  esac
  link $compiler "$folder" "$(name "$target")" "${@:5}"
}

both() {
  local side
  for side in old new; do
    if ! (built "$side" "$@") > "build/$side.log" 2>&1; then
      echo "$1: $side doesn't build: $(tail -n 3 "build/$side.log" | tr '\n' ' ' | cut -c 1-600)" | tee -a "$report"
      [ "$side" = old ] || failed="$failed $1"
      rm -rf build/bytes
      return
    fi
  done
  compared "$1" "$(name "$3")"
  rm -rf build/bytes
}

# The tests of std are under library, and both sides have to build the same ones.
mkdir -p build/one
for file in build/library-new/std/tests/system/{commands,dns,ls,refused_flags,path_parts,processors,shared_files,signals,whole_writes}/{src/main,server,messages}.rt \
  build/library-new/std/tests/threads/*/src/main.rt tests/library/io/{copying,extensions,pipes,standard,threads,unknown_codes,whole_reads}.rt \
  tests/files/directories/src/main.rt tests/programs/linux/{options,others,signals,sockets,tcp}/src/main.rt; do
  [ -e "$file" ] || continue
  program=${file%/src/main.rt}; program=$(basename "${program%.rt}")
  [ ! -e "build/one/$program" ] || program=${program}_2
  mkdir -p "build/one/$program"
  if [[ $file == */src/main.rt ]]; then cp -a "$(dirname "$file")" "build/one/$program/src"
  else mkdir "build/one/$program/src"; cp "$file" "build/one/$program/src/main.rt"; fi
  echo 'deps = ["//library/std"],' > "build/one/$program/BUILD.bazel"
  for level in baseline dev O3; do both "$program-$level" "$level" "build/one/$program"; done
done
both compiler-dev dev compiler/cli/rattle --image "$image"
both compiler-O3 O3 compiler/cli/rattle --image "$image"
echo "$count compared; differ or fail to build only with the new source:${failed:- none}" | tee -a "$report"
[ -z "$failed" ] && [ "$count" -ge 50 ]
