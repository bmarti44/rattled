# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: antt's executable is the same wherever it is built, the compiler has no checks,
# $JOBS holds in every stage, what a build asks for each crate or step is found once, and one process writes both interfaces.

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
unset ANTT TIME MAX_TYPE_DEPTH SEARCH_DEPTH MAX_MACRO_DEPTH unchecked laid_out
musl=x86_64-unknown-linux-musl
workspace=build/cargo/image
image=build/cargo/$musl/release/image
stub=build/stub/image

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
# its symbols, relative to antt only if it is below that, so a link there leads to the allocator. It has a target folder of its
# own, or it would wait for the Cargo that builds the image beside it.
build_antt() {
  local folder
  folder=$(cd ../antt && pwd -P)
  mkdir -p build/cargo/{antt,release} "$folder/target"
  install -m 644 ../antt/Cargo.lock build/cargo/antt/Cargo.lock
  ln -sfn "$PWD/bootstrap/image/for-antt" "$folder/target/for-antt"
  local lock=$PWD/build/cargo/antt/Cargo.lock
  (
    cd "$folder"
    cargo build --release ${JOBS:+--jobs "$JOBS"} --package antt --target $musl --target-dir "$CARGO_TARGET_DIR/antt/target" "$@" \
      -Z trim-paths --config 'profile.release.trim-paths="all"' \
      --config "resolver.lockfile-path='$lock'" \
      --config "patch.crates-io.mimalloc.path='$folder/target/for-antt'"
  )
  require_same_crates build/cargo/antt/Cargo.lock
  install build/cargo/antt/target/$musl/release/antt build/cargo/release/antt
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
compile() {
  local crate job jobs=() unchecked
  unchecked=$(unchecked "$1") # once, since it reads 100 MB
  for crate in $(crates "$3"); do
    echo "  $(name "$crate")"
    source_step "$1" "$2" "$crate" "${4:-object}" &
    jobs+=($!)
    source_step "$1" "$2" "$crate" interface
  done
  for job in "${jobs[@]}"; do wait "$job"; done
}

# compile_with_prover COMPILER FOLDER. It also writes the two files that the image needs.
compile_with_prover() {
  compile "$@" compiler/cli/rattle
  source_step "$@" compiler/antt shims
  step "$@" rattle imports "$2"/*.object
}

# optimize COMPILER FOLDER [-O3]. It compiles the whole compiler, by default as a dev build. In a shell of its own, so that it
# waits for no job but its own.
optimize() (
  compile "$1" "$2" compiler/cli/rattle bodies
  unchecked=$(unchecked "$1")
  declare -A below label # below: what `crates` lists before each crate, without its 12,000 processes for all of them
  for crate in $(crates compiler/cli/rattle); do
    label[$(name "$crate")]=$crate
    below[$crate]=$(for dependency in $(dependencies "$crate"); do printf '%s\n' ${below[$dependency]:-} "$dependency"; done | awk '!seen[$0]++')
  done

  # The largest come first, and each begins as soon as any other has ended, so that none runs alone at the end.
  running=0
  for bodies in $(ls -S "$2"/*.bodies); do
    if [ $running = "${JOBS:-$(nproc)}" ]; then wait -n; else running=$((running + 1)); fi
    crate=${label[$(basename "$bodies" .bodies)]}
    optimize_crate "$1" "$2" "$crate" "${below[$crate]}" "${@:3}" &
  done
  for ((; running > 0; running--)); do wait -n; done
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
  laid_out=yes
  mkdir -p $workspace
  install -m 644 bootstrap/image/{Cargo.toml,*.rs} ../antt/Cargo.lock $workspace
  ln -sfn ../../../../antt $workspace/antt
  ln -sfn ../../../compiler/antt-facade $workspace/facade
  : > $workspace/antt.shims
  echo '!<arch>' > $workspace/rattle.imports # an archive with nothing in it
}

# The image is built without a network, and may begin before antt, whose build would fetch them.
fetch_crates() {
  (cd ../antt && cargo fetch --quiet --locked)
}

# build_image: makes $image, from two files of stage 2.
build_image() {
  [ "${laid_out:-}" ] || lay_out_image
  require_plain_files build/stage2/{antt.shims,rattle.imports}
  local file
  for file in antt.shims rattle.imports; do
    cp build/stage2/$file $workspace/$file.new
    mv $workspace/$file.new $workspace/$file # at once, since prepare_image may be reading it
  done
  cargo_image -Lnative=. -Clink-arg=--build-id=sha1
}

# prepare_image: compiles all that the image consists of but its last crate, the only one that needs those two files. So this can
# run from the start on. lay_out_image comes first, and build_image waits for this and goes on from what it made.
prepare_image() {
  cargo_image -Zno-codegen # of the last crate: Cargo has no option to build the others alone as that one needs them
}

# cargo_image OPTION...: the options are for the last crate alone. So that everyone's image is the same, it gets none of the
# caller's variables. Cargo still reads its configuration files.
cargo_image() {
  env -i -C ../antt PATH="$PATH" HOME="$HOME" ${CARGO_HOME:+"CARGO_HOME=$CARGO_HOME"} ${RUSTUP_HOME:+"RUSTUP_HOME=$RUSTUP_HOME"} \
    RUSTFLAGS="$RUSTFLAGS" RUSTC_WRAPPER="$RUSTC_WRAPPER" \
    cargo rustc --release ${JOBS:+--jobs "$JOBS"} --offline --target $musl --target-dir "$CARGO_TARGET_DIR" \
    --manifest-path "$PWD/$workspace/Cargo.toml" --bin image -- "$@"
  require_same_crates $workspace/Cargo.lock
}

# build_stub: makes $stub from the same two files, an image for compilers that prove nothing, whose functions for antt only end
# the process.
build_stub() {
  mkdir -p build/stub
  require_plain_files build/stage2/{antt.shims,rattle.imports}
  cp build/stage2/rattle.imports build/stub
  {
    cat << 'END'
#![no_main]
#[link(name = "rattle.imports", kind = "static", modifiers = "+verbatim")]
unsafe extern "C" {}
fn stub(name: &str) -> ! {
    eprintln!("error: a compiler in the middle of a build has only a stub for `{name}`, and it called that");
    std::process::abort()
}
END
    grep -Eo 'fn rattle_shim_[A-Za-z0-9_]+\(' build/stage2/antt.shims |
      sed -E 's/fn (.*)\(/#[unsafe(no_mangle)] pub extern "C" fn \1() { stub("\1") }/'
  } > build/stub/main.rs
  local folder=$PWD/build/stub
  (cd ../antt && rustc $RUSTFLAGS --edition 2024 --crate-name image --target $musl -Clinker=rust-lld -Lnative="$folder" \
    -Clink-arg=--build-id=sha1 -o "$folder/image" "$folder/main.rs")
}

# link COMPILER FOLDER NAME OPTION..
link() {
  step "$1" "$2" "$3" link --unproved "${@:4}" "$2"/*.object
  require_plain_files "$2/$3.link"
  mv --no-target-directory "$2/$3.link" "$2/$3"
  chmod +x "$2/$3"
}
