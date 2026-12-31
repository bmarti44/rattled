#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# compilers.sh WORK: makes the trial's compilers in WORK, each beside the sources that it is to prove.
#
#   base    the parent, with the observer in its image (handed.patch)
#   typeck  the same image. The compiler and what it proves lack the last change to the crate typeck (earlier-typeck.patch)
#   pool    the same image. They lack the last change to the crates pool and pool/parallel (earlier-pool.patch)
#
# Beside these the checkout has the ordinary compiler of the parent, without the observer.
#
# The image with the observer gets the ordinary image's build ID. AnTT writes that into each file, so only then the files of both
# can be compared, and that shows whether the observer changes a result. By its ID nobody could tell this image from the ordinary
# one. So nothing that is made here may be published, kept or taken elsewhere.
set -euo pipefail
umask 077
export LC_ALL=C
unset RUN_UNDER JOBS
root=$PWD work=$1 out=$PWD/times
parent=$(<trial/parent)
musl=x86_64-unknown-linux-musl
ordinary=$root/rattle/build

# patched FOLDER PATCH...
patched() {
    local patch
    for patch in "${@:2}"; do
        (cd "$1" && GIT_CEILING_DIRECTORIES=$(dirname "$1") git apply --whitespace=error-all "$root/trial/$patch")
    done
}

# copy FOLDER PATH...: these paths of the parent
copy() {
    mkdir "$1"
    git -C "$root" archive "$parent" -- "${@:2}" | tar -xf - -C "$1"
}

# AnTT's image with the observer, by the bootstrap's own functions. The last step takes most of the time, on one thread. When it
# begins there is $work/compiled.
image() {
    copy "$work/image" antt rattle/bootstrap rattle/bazel/rust.bzl rattle/third_party/llvm-libc/bootstrap rattle/compiler/antt-facade
    patched "$work/image" handed.patch
    mkdir -p "$work/image/rattle/build/stage2"
    cp "$ordinary"/stage2/{antt.shims,rattle.imports} "$work/image/rattle/build/stage2/"
    cat > "$work/wrap" <<END
#!/usr/bin/env bash
if [[ " \$* " == *" --crate-name image "* ]]; then touch "$work/compiled"; fi
exec "$root/rattle/bootstrap/for-musl.sh" "\$@"
END
    chmod +x "$work/wrap"
    (cd "$work/image/antt" && rustup toolchain install && rustup target add "$musl")
    cd "$work/image/rattle"
    # shellcheck source=/dev/null # the copy has it
    source bootstrap/steps.sh
    lay_out_image
    (cd ../antt && cargo fetch --manifest-path "$work/image/rattle/${workspace:?steps.sh gives its place}/Cargo.toml" --target "$musl")
    export RUSTC_WRAPPER=$work/wrap JOBS=4
    build_image
}

# objects NAME: that compiler, but for its image. It has the hash of its own sources, as every compiler does.
objects() {
    copy "$work/$1-made" rattle
    cd "$work/$1-made/rattle"
    mkdir -p build/stage3
    cp "$ordinary/last" build/last
    cp -R "$ordinary/compiler" build/compiler
    # shellcheck source=/dev/null
    source bootstrap/steps.sh
    local own=build/compiler/cli/source-hash/src/lib.rt
    cmp "$own" <(hash_compiler | compiler/cli/source-hash/quote.sh)
    patched "$work/$1-made" "earlier-$1.patch"
    hash_compiler | compiler/cli/source-hash/quote.sh > "$work/$1-hash"
    if cmp -s "$own" "$work/$1-hash"; then echo "the change isn't in the hash of the sources"; return 1; fi
    cp "$work/$1-hash" "$own"
    JOBS=2 optimize build/last build/stage3
    step build/last build/stage3 rattle imports build/stage3/*.object
    # The image fits only a compiler that imports what the ordinary one does.
    cmp build/stage3/rattle.imports "$ordinary/stage2/rattle.imports"
}

# linked NAME FOLDER: that compiler from the folder's objects, put where Bazel's rules look for it
linked() (
    cd "$root/rattle"
    # shellcheck source=/dev/null
    source bootstrap/steps.sh
    link build/last "$2" rattle --image "$work/observed"
    install -m 700 "$2/rattle" "$work/$1/rattle/build/rattle"
)

# finished PROCESS LOG: waits for it, and shows the end of its log if it failed
finished() {
    wait "$1" || { tail -n 60 "$2"; exit 1; }
}

began=$SECONDS
said() { echo "== $(((SECONDS - began) / 60)) min: $*"; }

# The three trees with what is to be proved. Until the compilers are there each has the ordinary one.
for name in base typeck pool; do
    copy "$work/$name" rattle antt x86-model
    patched "$work/$name" bazel.patch
    if [[ $name != base ]]; then patched "$work/$name" "earlier-$name.patch"; fi
    mkdir "$work/$name/rattle/build"
    install -m 700 "$ordinary/rattle" "$work/$name/rattle/build/rattle"
    if [[ -f $ordinary/antt ]]; then install -m 700 "$ordinary/antt" "$work/$name/rattle/build/antt"; fi
done
python3 -EsB trial/run.py try "$work"
said "Bazel can read the rules"

(image) > "$work/image.log" 2>&1 & image=$!
until [[ -e $work/compiled ]] || ! kill -0 "$image" 2> /dev/null; do sleep 1; done
if [[ ! -e $work/compiled ]]; then finished "$image" "$work/image.log"; echo "the image had no last step"; exit 1; fi
said "AnTT is compiled"
(objects typeck) > "$work/typeck.log" 2>&1 & typeck=$!
(objects pool) > "$work/pool.log" 2>&1 & pool=$!
finished "$typeck" "$work/typeck.log"
finished "$pool" "$work/pool.log"
said "both compilers of other sources"
finished "$image" "$work/image.log"
said "the image"

python3 -EsB trial/tools.py name "$ordinary/cargo/$musl/release/image" "$work/image/rattle/build/cargo/$musl/release/image" "$work/observed"
mkdir "$work/base-made"
cp "$ordinary"/stage3/*.object "$work/base-made/"
linked base "$work/base-made"
linked typeck "$work/typeck-made/rattle/build/stage3"
linked pool "$work/pool-made/rattle/build/stage3"
python3 -EsB trial/tools.py compilers "$work" "$out/compilers.json"
rm -rf -- "$work"/{image,observed,base-made,typeck-made,pool-made}
said "three compilers"
