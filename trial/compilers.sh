#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# compilers.sh PAIR: A is the compiler of the base, which tools/ci/get-compiler has just built here. B and C are the same but for
# the number in one patch each. They take A's three generated crates, and one of those has the hash of the compiler's sources,
# which each compiler puts in every file that it writes. So equal work gives equal bytes. Only a comparison may do that.
set -euo pipefail
export LC_ALL=C
unset RUN_UNDER JOBS
from=$PWD pair=$1 out=$PWD/times

# copy FOLDER: what the compilers prove, which is the base for all of them
copy() {
  mkdir "$pair/$1"
  git archive HEAD^ -- rattle antt x86-model | tar -xf - -C "$pair/$1"
  mkdir "$pair/$1/rattle/build"
}

copy A
install -m 700 rattle/build/rattle "$pair/A/rattle/build/rattle"
for it in B:120 C:240; do
  arm=${it%:*} made=$pair/made-${it%:*}
  echo "Compiler $arm with parts-${it#*:}.patch"
  mkdir "$made"
  git archive HEAD^ | tar -xf - -C "$made"
  (
    cd "$made"
    git apply --whitespace=error-all "$from/trial/parts-${it#*:}.patch"
    cd rattle
    mkdir -p build/stage3
    cp "$from/rattle/build/last" build/last
    cp -R "$from/rattle/build/compiler" build/compiler
    # shellcheck source=/dev/null # the copy has it
    source bootstrap/steps.sh
    : "${image:?steps.sh gives its place}"
    install -D "$from/rattle/$image" "$image"
    # shellcheck disable=SC2016 # the inner shell expands it
    /usr/bin/time -o "$out/made-$arm.time" -f %e,%U,%S,%M,%x bash -euo pipefail -c 'source bootstrap/steps.sh
      optimize build/last build/stage3
      link build/last build/stage3 rattle --image "$image"
      step build/last build/stage3 rattle imports build/stage3/*.object'
    # The image fits only compilers that import what the ordinary one does.
    cmp build/stage3/rattle.imports "$from/rattle/build/stage2/rattle.imports"
  )
  # Just the prover and what uses it may differ.
  for file in "$made"/rattle/build/stage3/*.object; do
    cmp -s "$file" "rattle/build/stage3/${file##*/}" || echo "${file##*/}"
  done > "$out/differs-$arm"
  grep -qx prover.object "$out/differs-$arm"
  copy "$arm"
  install -m 700 "$made/rattle/build/stage3/rattle" "$pair/$arm/rattle/build/rattle"
  rm -rf "$made"
done
sha256sum "$pair"/[ABC]/rattle/build/rattle | tee "$out/compilers"
[[ $(cut -d ' ' -f 1 "$out/compilers" | sort -u | wc -l) == 3 ]]
