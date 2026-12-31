# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: antt's executable is the same wherever it is built, the compiler has no checks,
# $JOBS holds in every stage, the build tracks the workers it starts, one process writes both interfaces, and a build can
# be at O3 in a few crates.

# The steps of ../bootstrap.sh. A crate is named by its Bazel label, without the leading slashes.
#
# Each compiler runs under $RUN_UNDER, if that is set. That has to let it write only to its stage's folder,
# and end all of its processes before it returns.
#
# $JOBS is how many tasks run at once, if it is set. A container's limits don't show in what `nproc` and /proc/meminfo
# say. The steps of `compile` don't count, since they are small and few run at once.

export LC_ALL=C PATH=$PWD/build/cargo/release:$PATH CARGO_TARGET_DIR=$PWD/build/cargo
RUSTFLAGS=$(grep -o -- '-C[^"]*' bazel/rust.bzl | xargs)
export RUSTFLAGS RUSTC_WRAPPER=$PWD/bootstrap/for-musl.sh
unset CARGO_ENCODED_RUSTFLAGS
# These would choose another antt, or other limits or options than the compiler's.
unset ANTT TIME MAX_TYPE_DEPTH SEARCH_DEPTH MAX_MACRO_DEPTH unchecked
musl=x86_64-unknown-linux-musl
workspace=build/cargo/image
image=build/cargo/$musl/release/image
quick_image=build/cargo/$musl/quick/image

name() {
  echo "${1##*[/:]}"
}

# The file of a crate's root module. A generated one is under build/.
root() {
  ls "${1%:*}"/src/{lib,main}.rt "build/${1%:*}/src/lib.rt" 2> /dev/null || true
}

dependencies() {
  [ "$1" = library/core ] || echo library/core
  sed -En 's|^ *(deps = \[)?"//([^"]*).*|\2|p' "${1%:*}/BUILD.bazel"
}

# Lists a crate and all those below it, each after its dependencies.
crates() (
  declare -A seen
  visit() {
    local dependency
    seen[$1]=yes
    for dependency in $(dependencies "$1"); do
      [ "${seen[$dependency]:-}" ] || visit "$dependency"
    done
    echo "$1"
  }
  visit "$1"
)

# Fails if Cargo has put into this lock file a crate from outside that antt's lacks.
require_same_crates() {
  awk 'NR == FNR { known[$0]; next } /^(source|checksum) / && !($0 in known) { print; found = 1 } END { exit found }' \
    ../antt/Cargo.lock "$1" >&2 || { echo "error: $1 has crates that antt's lock file lacks" >&2; exit 1; }
}

# build_antt OPTION... Cargo runs in antt's folder, which chooses the toolchain.
# Its copy of antt's lock file changes only in the allocator. Cargo puts a hash of where a crate lies into
# its symbols, relative to antt only if it is below that, so a link there leads to the allocator.
build_antt() {
  local folder
  folder=$(cd ../antt && pwd -P)
  mkdir -p build/cargo/{antt,release} "$folder/target"
  install -m 644 ../antt/Cargo.lock build/cargo/antt/Cargo.lock
  ln -sfn "$PWD/bootstrap/image/for-antt" "$folder/target/for-antt"
  local lock=$PWD/build/cargo/antt/Cargo.lock
  (
    cd "$folder"
    cargo build --release ${JOBS:+--jobs "$JOBS"} --package antt --target $musl "$@" \
      -Z trim-paths --config 'profile.release.trim-paths="all"' \
      --config "resolver.lockfile-path='$lock'" \
      --config "patch.crates-io.mimalloc.path='$folder/target/for-antt'"
  )
  require_same_crates build/cargo/antt/Cargo.lock
  install build/cargo/$musl/release/antt build/cargo/release/antt
}

# Writes the three crates that are computed from other sources. Their build files do the same.
generate_sources() {
  mkdir -p build/compiler/{backend/abi/tables/listings,proving/logic-hashes,cli/source-hash}/src
  {
    cat compiler/backend/abi/tables/listings/line.rt
    antt nf --whole --no-cache compiler/backend/abi/tables/assembly/src/Print.antt text | tr -d '"'
  } > build/compiler/backend/abi/tables/listings/src/lib.rt
  hash_logic | compiler/proving/logic-hashes/quote.sh > build/compiler/proving/logic-hashes/src/lib.rt
  hash_compiler | compiler/cli/source-hash/quote.sh > build/compiler/cli/source-hash/src/lib.rt
}

# Every stage puts this hash in the files that it writes.
hash_compiler() {
  local crate folders=()
  for crate in $(crates compiler/cli/rattle | grep -v cli/source-hash); do
    folders+=("$(dirname "$(root "$crate")")")
  done
  bazel/hash_sources.sh $(find "${folders[@]}" -name '*.rt')
}

# The license header of a file of the model of x86, if it has one. The locks' sums leave it out, so it has only comments.
model_header() {
  awk '(NR == 1 && !/^-- Copyright /) || !/^--( [^\r]*)?$/ { exit }
    { header = header $0 "\n" }
    /^-- (SPDX-License-Identifier: |Modified by )/ { printf "%s", header; exit }' "${X86_MODEL:-../x86-model}/$1"
}

model_body() {
  tail -n +$(($(model_header "$1" | wc -l) + 1)) "${X86_MODEL:-../x86-model}/$1"
}

# write_call_table FOLDER. It has to write the same modules as logic/linux/table/call_table.bzl,
# so it keeps their license headers beside that folder, in HEADERS.
write_call_table() {
  local sum file module parent part
  while read -r sum file; do
    module=${file#*/*/*/}
    mkdir -p "$(dirname "$1/$module")"
    { echo "$module:"; model_header "$file"; echo; } >> "$1/../HEADERS"
    model_body "$file" > "$1/$module"
    echo "$sum  $1/$module" | sha256sum --check --status ||
      { echo "$file in the model of x86 differs from logic/linux/table/model.lock" >&2; exit 1; }
    sed -Ei 's/\bX86(User)?\.([A-Z])/RattleCallTable.\2/g' "$1/$module"
  done < logic/linux/table/model.lock

  for module in $(cut -d / -f 4- logic/linux/table/model.lock); do
    parent=$1
    for part in $(tr / ' ' <<< "${module%.antt}"); do
      [ -e "$parent.antt" ] || grep -qsx "pub mod $part" "$parent/Lib.antt" || echo "pub mod $part" >> "$parent/Lib.antt"
      parent+=/$part
    done
  done
}

# Lists the libraries of //bazel:stated_logic with their hashes. It fails if it finds none.
hash_logic() {
  rm -rf build/call-table
  write_call_table build/call-table/src

  sed -En '/name = "(compiler|stated)_logic"/,/^\)/ s|.*"//(.*)": "(.*)",|\1 \2|p' bazel/BUILD.bazel | grep . |
    sed 's|^antt:std|antt/lib|; s|^antt:native|antt/lib/native|; s|^antt:reals|antt/lib/reals|; s|^antt:|antt/port/|' |
    sed 's|^logic/linux/table|build/call-table|' |
    while read -r folder library; do
      files=$(find -L "$folder/src" -name '*.antt' -printf '%P\n' | sort)
      bash bazel/hash_library.sh "$library" "$folder/src" $files
    done
}

# compile_with_antt OUTPUT. Each job takes up to 4 GiB.
compile_with_antt() {
  local crate dependency fit
  for crate in $(crates compiler/cli/bootstrap); do
    echo "$(name "$crate") $PWD/$(root "$crate")" $(for dependency in $(dependencies "$crate"); do name "$dependency"; done)
  done > "$1.crates"

  fit=$(awk '/^MemAvailable/ { print ($2 < 4.3e6 ? 1 : int($2 / 4.3e6)) }' /proc/meminfo)
  JOBS=${JOBS:-$((fit < $(nproc) ? fit : $(nproc)))} WORK=$PWD/$1.work SKIPPED=$PWD/bootstrap/skipped UNCOMPILED=$PWD/bootstrap/uncompiled \
    reference/stage0/stage0.sh --unproved "$1.crates" "$1"
}

# A compiler may be hostile, so a link or a folder that it left is never moved, copied or followed.
require_plain_files() {
  local file
  for file; do
    [ -f "$file" ] && [ ! -L "$file" ] || { echo "error: $file is not a plain file" >&2; exit 1; }
  done
}

# The compiler's code would check while it runs what its own proofs show. A given compiler may be too old to know that
# option, so this looks for it in the compiler's file. Asking the compiler would run it twice in a step.
unchecked() {
  ! grep -qa -- ' --unchecked ' "$1" || echo --unchecked
}

# step COMPILER FOLDER CRATE STEP ARGUMENT..
step() {
  ${RUN_UNDER:-} "$1" "$4" ${unchecked-$(unchecked "$1")} --library-crates core,os,access,heap,global,alloc,std \
    --crate-name "$(name "$3")" --output "$2/$(name "$3").$4" "${@:5}"
}

# source_step COMPILER FOLDER CRATE STEP
source_step() {
  local dependency options=()
  for dependency in $(dependencies "$3"); do
    dependency=$2/$(name "$dependency")
    options+=(--interface "$dependency.interface" --codegen-interface "$dependency.rtc")
  done
  case $4 in
    object) options+=(--baseline) ;;
    interface) options+=(--codegen-output "$2/$(name "$3").rtc") ;; # in one process, which decodes those below only once
  esac
  step "$@" "${options[@]}" "$(root "$3")"
}

# compile COMPILER FOLDER CRATE [STEP]. Each crate waits only for the interfaces of those before it.
compile() (
  local crate job jobs=() unchecked
  trap 'wait' EXIT # If making an interface or waiting for one worker fails, still wait for its siblings.
  unchecked=$(unchecked "$1") # once, since it reads 100 MB
  for crate in $(crates "$3"); do
    echo "  $(name "$crate")"
    source_step "$1" "$2" "$crate" "${4:-object}" &
    jobs+=($!)
    source_step "$1" "$2" "$crate" interface
  done
  for job in "${jobs[@]}"; do wait "$job"; done
)

# compile_with_prover COMPILER FOLDER. It also writes the two files that the image needs.
compile_with_prover() {
  compile "$@" compiler/cli/rattle
  source_step "$@" compiler/antt shims
  step "$@" rattle imports "$2"/*.object
}

# optimize COMPILER FOLDER [--only CRATES] [-O3]. It compiles the whole compiler, by default as a dev build. After --only,
# just the crates with these names get the options that follow, and the others are as in a dev build. In a shell of its own,
# so that it waits for no job but its own.
optimize() (
  options=("${@:3}") only=
  if [ "${3:-}" = --only ]; then options=("${@:5}") only=" $4 "; fi
  compile "$1" "$2" compiler/cli/rattle bodies
  unchecked=$(unchecked "$1")
  declare -A below label # below: what `crates` lists before each crate, without its 12,000 processes for all of them
  for crate in $(crates compiler/cli/rattle); do
    label[$(name "$crate")]=$crate
    below[$crate]=$(for dependency in $(dependencies "$crate"); do printf '%s\n' ${below[$dependency]:-} "$dependency"; done | awk '!seen[$0]++')
  done
  for crate in $only; do
    [ "${label[$crate]:-}" ] || { echo "error: the compiler has no crate $crate" >&2; exit 2; }
  done

  # The largest come first, and each begins as soon as any other has ended, so that none runs alone at the end.
  # Keep each PID until we have its status. A bare wait -n can miss jobs that have already ended.
  declare -A workers=()
  limit=${JOBS:-$(nproc)}
  (( limit > 0 )) || { echo "error: JOBS has to be at least 1" >&2; exit 2; }
  status=0
  for bodies in $(ls -S "$2"/*.bodies); do
    if (( ${#workers[@]} == limit )); then
      ended=
      if (( BASH_VERSINFO[0] > 5 || BASH_VERSINFO[0] == 5 && BASH_VERSINFO[1] >= 1 )); then
        wait -n -p ended || status=$?
      fi
      # Older Bash can't say which one it waited for. On newer Bash no PID means none was running any more.
      if [ ! "${ended:-}" ]; then
        for ended in "${!workers[@]}"; do break; done
        status=0
        wait "$ended" || status=$?
      fi
      unset 'workers[$ended]'
      [ "$status" = 0 ] || break
    fi
    crate=$(basename "$bodies" .bodies)
    level=("${options[@]}")
    [[ ! $only || $only = *" $crate "* ]] || level=()
    crate=${label[$crate]}
    optimize_crate "$1" "$2" "$crate" "${below[$crate]}" "${level[@]}" &
    workers[$!]=1
  done
  for worker in "${!workers[@]}"; do wait "$worker" || status=$?; done
  exit "$status"
)

# optimize_crate COMPILER FOLDER CRATE BELOW [-O3]. A crate may inline any function below it.
optimize_crate() {
  local below inputs=() own=$2/$(name "$3")
  for below in $4; do
    inputs+=("$2/${below##*[/:]}.bodies")
  done
  step "$1" "$2" "$3" object "${@:5}" "$own.bodies" "${inputs[@]}" 2>&1 | sed '/no theorem covers it/d' >&2
}

# Cargo hashes a crate's path into its symbols, and that path is relative only inside the workspace.
# So this links antt into one. The lock file gives it the same versions of crates as antt has.
lay_out_image() {
  mkdir -p $workspace
  install -m 644 bootstrap/image/{Cargo.toml,*.rs} ../antt/Cargo.lock $workspace
  ln -sfn ../../../../antt $workspace/antt
  ln -sfn ../../../compiler/antt-facade $workspace/facade
}

# build_image [PROFILE]. From stage 2 on they share one image. So that everyone's is the same, it gets none of the
# caller's variables. Cargo still reads its configuration files. The profile `quick` makes $quick_image, which does the
# same and is slow.
build_image() {
  lay_out_image
  require_plain_files build/stage2/{antt.shims,rattle.imports}
  cp build/stage2/{antt.shims,rattle.imports} $workspace
  env -i -C ../antt PATH="$PATH" HOME="$HOME" ${CARGO_HOME:+"CARGO_HOME=$CARGO_HOME"} ${RUSTUP_HOME:+"RUSTUP_HOME=$RUSTUP_HOME"} \
    RUSTFLAGS="$RUSTFLAGS" RUSTC_WRAPPER="$RUSTC_WRAPPER" \
    cargo rustc --profile "${1:-release}" ${JOBS:+--jobs "$JOBS"} --offline --target $musl --target-dir "$CARGO_TARGET_DIR" \
    --manifest-path "$PWD/$workspace/Cargo.toml" --bin image -- -Lnative=. -Clink-arg=--build-id=sha1
  require_same_crates $workspace/Cargo.lock
}

# link COMPILER FOLDER NAME OPTION..
link() {
  step "$1" "$2" "$3" link --unproved "${@:4}" "$2"/*.object
  require_plain_files "$2/$3.link"
  mv --no-target-directory "$2/$3.link" "$2/$3"
  chmod +x "$2/$3"
}
