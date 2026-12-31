#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# compilers.sh WORK: makes the trial's compilers in WORK, each beside the sources that it is to prove.
#
#   base    the parent with the observer (handed.patch)
#   typeck  the same image. The compiler and what it proves lack the last change to the crate typeck (earlier-typeck.patch)
#   facade  the parent's crates over another image. Its antt-facade has the observer and lacks its own last change (earlier-facade.patch)
#
# Beside these the checkout has the ordinary compiler of the parent, without the observer.
#
# Every image gets the ordinary image's build ID. AnTT writes that into each file, and refuses a file of another build. So with
# an ID of its own no image could take another's results, whatever AnTT was handed. Whether two images may have one ID is for the
# review of the key. This only simulates it, so nothing that is made here may be published, kept or taken elsewhere.
set -euo pipefail
umask 077
export LC_ALL=C
unset RUN_UNDER JOBS
root=$PWD work=$1 out=$PWD/times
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
    git archive HEAD^ -- "${@:2}" | tar -xf - -C "$1"
}

# image FOLDER WRAPPER JOBS: Cargo's image from FOLDER, by the bootstrap's own function
image() (
    cd "$1/rattle"
    # shellcheck source=/dev/null # the copy has it
    source bootstrap/steps.sh
    export RUSTC_WRAPPER=$2 JOBS=$3
    build_image
)

# What AnTT is made of compiles once. When only the image itself is left, the other image's folder gets a copy of all that. There
# Cargo compiles the changed facade, and also antt-elab again, since it has a build script and lies elsewhere now. The two last
# steps, each on one thread, run side by side.
both_images() {
    local first second
    copy "$work/image-base" antt rattle/bootstrap rattle/bazel/rust.bzl rattle/third_party/llvm-libc/bootstrap rattle/compiler/antt-facade
    patched "$work/image-base" handed.patch
    mkdir -p "$work/image-base/rattle/build/stage2"
    cp "$ordinary"/stage2/{antt.shims,rattle.imports} "$work/image-base/rattle/build/stage2/"
    cat > "$work/wrap" <<END
#!/usr/bin/env bash
if [[ " \$* " == *" --crate-name image "* && ! -e "$work/copied" ]]; then
    cp -a "$work/image-base" "$work/image-facade"
    touch "$work/copied"
fi
exec "$root/rattle/bootstrap/for-musl.sh" "\$@"
END
    chmod +x "$work/wrap"
    (cd "$work/image-base/antt" && rustup toolchain install && rustup target add "$musl")
    (
        cd "$work/image-base/rattle"
        # shellcheck source=/dev/null
        source bootstrap/steps.sh
        : "${workspace:?steps.sh gives its place}"
        lay_out_image
        cd ../antt
        cargo fetch --manifest-path "$work/image-base/rattle/$workspace/Cargo.toml" --target "$musl"
    )
    image "$work/image-base" "$work/wrap" 4 > "$work/image-base.log" 2>&1 & first=$!
    until [[ -e $work/copied ]] || ! kill -0 "$first" 2> /dev/null; do sleep 1; done
    if [[ ! -e $work/copied ]]; then wait "$first"; return 1; fi
    patched "$work/image-facade" earlier-facade.patch
    image "$work/image-facade" "$root/rattle/bootstrap/for-musl.sh" 2 > "$work/image-facade.log" 2>&1 & second=$!
    wait "$first"
    wait "$second"
}

# The compiler of the other sources, but for its image. It has the hash of its own sources, as every compiler does.
typeck_objects() {
    copy "$work/typeck-made" rattle
    cd "$work/typeck-made/rattle"
    mkdir -p build/stage3
    cp "$ordinary/last" build/last
    cp -R "$ordinary/compiler" build/compiler
    # shellcheck source=/dev/null
    source bootstrap/steps.sh
    local own=build/compiler/cli/source-hash/src/lib.rt
    cmp "$own" <(hash_compiler | compiler/cli/source-hash/quote.sh)
    patched "$work/typeck-made" earlier-typeck.patch
    hash_compiler | compiler/cli/source-hash/quote.sh > "$work/own-hash"
    if cmp -s "$own" "$work/own-hash"; then echo "the change isn't in the hash of the sources"; return 1; fi
    cp "$work/own-hash" "$own"
    JOBS=2 optimize build/last build/stage3
    step build/last build/stage3 rattle imports build/stage3/*.object
    # The image fits only a compiler that imports what the ordinary one does.
    cmp build/stage3/rattle.imports "$ordinary/stage2/rattle.imports"
}

# linked FOLDER IMAGE: a compiler from FOLDER's objects
linked() (
    cd "$root/rattle"
    # shellcheck source=/dev/null
    source bootstrap/steps.sh
    link build/last "$1" rattle --image "$2"
)

# The three trees with what is to be proved. Until the compilers are there each has the ordinary one.
for name in base typeck facade; do
    copy "$work/$name" rattle antt x86-model
    patched "$work/$name" bazel.patch
    mkdir "$work/$name/rattle/build"
    install -m 700 "$ordinary/rattle" "$work/$name/rattle/build/rattle"
    if [[ -f $ordinary/antt ]]; then install -m 700 "$ordinary/antt" "$work/$name/rattle/build/antt"; fi
done
patched "$work/typeck" earlier-typeck.patch
python3 -EsB trial/run.py try "$work"

began=$SECONDS
said() { echo "== $(((SECONDS - began) / 60)) min: $*"; }

(both_images) > "$work/images.log" 2>&1 & images=$!
until [[ -e $work/copied ]] || ! kill -0 "$images" 2> /dev/null; do sleep 1; done
said "AnTT is compiled"
(typeck_objects) > "$work/typeck.log" 2>&1 & typeck=$!
wait "$typeck" || { tail -40 "$work/typeck.log"; exit 1; }
said "the compiler without typeck's last change"
wait "$images" || { tail -40 "$work/images.log" "$work"/image-*.log; exit 1; }
said "both images"
# How often Cargo compiled each crate, for the time that this took.
sed -En 's/^ *Compiling ([^ ]+) .*/\1/p' "$work"/image-*.log | sort | uniq -c > "$out/compiled"

for name in base facade; do
    python3 -EsB trial/tools.py name "$ordinary/cargo/$musl/release/image" "$work/image-$name/rattle/build/cargo/$musl/release/image" "$work/$name.image"
    mkdir "$work/$name-made"
    ln "$ordinary"/stage3/*.object "$work/$name-made/" 2> /dev/null || cp "$ordinary"/stage3/*.object "$work/$name-made/"
    linked "$work/$name-made" "$work/$name.image"
done
linked "$work/typeck-made/rattle/build/stage3" "$work/base.image"

install -m 700 "$work/base-made/rattle" "$work/base/rattle/build/rattle"
install -m 700 "$work/facade-made/rattle" "$work/facade/rattle/build/rattle"
install -m 700 "$work/typeck-made/rattle/build/stage3/rattle" "$work/typeck/rattle/build/rattle"
python3 -EsB trial/tools.py compilers "$work" "$out/compilers.json"
rm -rf -- "$work"/{image-base,image-facade,base-made,facade-made,typeck-made} "$work"/*.image
said "three compilers"
