#!/bin/bash
# Stage 0 on core and a small program up to the module Whole, then today's assemble.sh and the new ones on it.
source trial/prepare.sh
source "$TRIAL/runs.sh"
cp "$TRIAL"/assemble-{old,new,follow}.sh bootstrap/
"$REAL_ANTT" --version || true
sed '/assemble.sh" made$/{s/.*/exit 0/}' reference/stage0/stage0.sh > reference/stage0/part.sh
chmod +x reference/stage0/part.sh
export FOLDER=$PWD/build/trial/work STATE=$PWD/../state/small.tar.zst

# program CASE...: the folder of the last trial, with core as it is and another program.
program() {
  rm -rf build/trial build/stage1
  tar -I zstd -xf ../state/small.tar.zst
  rm -rf build/trial/app && mkdir build/trial/app
  {
    for i in "$@"; do sed "s/^fn main/pub fn main/" "reference/tests/programs/$i.rt" > "build/trial/app/${i#*/}.rt"; echo "mod ${i#*/};"; done
    echo 'fn main() -> u8 {'
    for i in "$@"; do echo "${i#*/}::main();"; done
    echo '7 }'
  } > build/trial/app/main.rt
  cd build/trial/work
  first=$(head -c 200 Crate_app | sed -En '1s/^[^=]*= \[\]; count = ([0-9]+).*/\1/p')
  echo "the program's first item is $first"
  for it in Mir*; do [[ ! $it =~ ^Mir([0-9]+)(\..*)?$ ]] || ((BASH_REMATCH[1] < first)) || rm -f "$it" "src/${it%%.*}.antt" "src/Step${it%%.*}.antt"; done
  rm -f *_app* src/*_app* pieces/app.* Ends BuiltIn Definers Main src/{Ends,BuiltIn,Definers,Main,Every,Whole}.antt
  sed -Ei '/_app|Whole|BuiltIn|Definers/d' src/Lib.antt
  while read -r _ _ name; do [ -e "src/$name.antt" ] || sed -i "/^pub mod $name$/d" src/Lib.antt; done < <(cat src/Lib.antt)
  cd "$ROOT"
  mark "stage 0: $*"
  WORK=$FOLDER JOBS=4 reference/stage0/part.sh --unproved build/trial/crates build/trial/program 2>&1 | stamp | grep -v skipped
}
try() {
  program "$@"
  export STATE=$PWD/../state/now.tar.zst
  tar -c build/trial build/stage1 | zstd -q -3 -T0 > "$STATE"
  run old assemble-old.sh || { grep -l 'callee 0 ' "$FOLDER"/Survey*.lines; grep -h -B3 'needs function_item (callee 0 ' "$FOLDER"/Survey*.lines | head -20; cd "$ROOT"; return 1; }
}
try operators/machine operators/slices operators/slices_mut operators/casts program/computed_table traits/const_generic elaboration/discriminants ||
  try operators/slices operators/casts || try operators/casts || try
merged 4
run merged-new assemble-new.sh
same old merged-new
cp "$TRIAL/Survey-follow.antt" "$ROOT/bootstrap/backend/src/Survey.antt"
run merged-follow assemble-follow.sh
same old merged-follow
only only-follow follow FOLLOW=700
cmp "$OUT"/old/items "$OUT"/only-follow/items
