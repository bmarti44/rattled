# Bootstrapping

<!-- Changed by the Rattled project: how to build in a container, huge pages, the seed and the image's profile. -->

The Rattle compiler is written in Rattle, so something else has to compile it first. We use AnTT for this, which means that you can build the whole toolchain from source without a prebuilt Rattle binary. See [building from source](../README.md#building-from-source) for the commands.

## Stages

`bootstrap.sh` runs a fixed schedule, similar to rustc's.

| Stage | Built by | Result |
|---|---|---|
| 0 | Cargo | AnTT |
| 1 | AnTT | A slow compiler without the prover |
| 2 | Stage 1 | The full compiler |
| 3 | Stage 2 | A dev build, which is fast enough to run O3 |
| 4 | Stage 3 | An O3 build |
| 5 | Stage 4 | Another O3 build, which must match stage 4 byte for byte |

For stage 1, AnTT runs a small Rattle compiler that is itself written in AnTT. [The reference front end](../reference/README.md) lowers source to MIR, and a simple backend in `backend/` turns that MIR into an executable. This backend is verified against [the same theorem](../compiler/backend/refinement/README.md) as the main compiler, and AnTT checks its proof directly. That theorem assumes that the reference's MIR never faults, which we don't prove. The compiler that comes out then compiles itself once, which makes stage 2 faster, and no theorem covers the result of that.

A build that breaks off starts from the beginning the next time, except for what Cargo has built. If `build/stage1/by-antt` is there, AnTT's part is done. To go on from there with the same sources, copy that file to another folder and give the copy to `./bootstrap.sh`.

## The image's profile

The release image for x86-64 Linux includes AnTT. We give LLVM execution counts from [a run of the prover](https://github.com/bmarti44/rattled/actions/runs/53284244155). The [pin](image/profile.sha256) identifies the exact file. The quick image, the ARM64 and Mac builds of the image and standalone AnTT use no such file.

The build downloads it once from the `toolchain` prerelease. To prepare for an offline build, run this from `rattle/` while online, or copy the file to the same place beside your other build inputs.

```bash
(
  set -euo pipefail
  source bootstrap/image.sh
  workspace=$(mktemp -d)
  trap 'rm -r -- "$workspace"' EXIT
  image_profile
)
```

The cache is `build/profiles/image-SHA256.profdata`. Use a real directory and a plain file. The build checks the copy in Cargo's workspace every time. A wrong file stops it. Remove the named file before trying the download again. A new pin changes the compiler and image keys and AnTT's source stamp, even when no Rust source changed.

### Renewing the profile

[Run Image profile](https://github.com/bmarti44/rattled/actions/workflows/image-profile.yml) by hand on the revision to measure. It learns from checked logic, the contracts and theorem of `std` and the theorem and verdict of `reports`. It compares the current and new profiles on the contracts and theorems of `base` and `os`, three times in old, new, new, old order on one runner. The job has read access only.

LLVM can discard counts for changed functions or silently miss them. Remeasure when updating Rust or changing the judge (`antt/kernels/judge`), the prover (`antt/crates/antt-{elab,refiner,tactics,terms,values,bytes}`), its interface (`rattle/compiler/antt-facade`) or memory routines (`rattle/bootstrap/image`). Use the default `pinned` comparison. Renew only when the new counts use less total processor time in **3 of 3 sweeps**. Each sweep sums both runs of all four actions for each compiler. A tie loses.

If the new Rust toolchain rejects the old profile, verify the format error in the build log. Run the same revision again with `baseline` set to `unprofiled`. This builds the control without counts and tests the new profile against it under the same rule. Only this manual job has that choice. If the comparison fails, hold the upgrade. Land a compatible pin with the toolchain change so every release build can use it.

Review the run, its sources, builder and counts. Only after a successful run, download the `image-profile` artifact. From a trusted checkout, with the extracted directory named `learned`, verify the hash and add the file to the prerelease without replacing any earlier file.

```bash
set -euo pipefail
sum=$(cat learned/profile.sha256)
[[ $sum =~ ^[0-9a-f]{64}$ ]]
file=learned/image-$sum.profdata
(( $(wc -c < "$file") <= 67108864 ))
echo "$sum  $file" | sha256sum -c -
gh release upload toolchain "$file" --repo bmarti44/rattled
curl -q --proto '=https' -fsSL --max-filesize 67108864 \
  "https://github.com/bmarti44/rattled/releases/download/toolchain/${file##*/}" | cmp - "$file"
printf '%s\n' "$sum" > rattle/bootstrap/image/profile.sha256
```

Commit the pin in the usual way and require a full run. Keep earlier files for builds of earlier commits.

## From the seed

Check [the pin](seed) first. If every line is a comment, there is no seed yet. Use `./bootstrap.sh` without arguments.

Most of the time goes into stage 1, where AnTT evaluates a whole compiler. `./bootstrap.sh --seed` leaves that out. It downloads a stage 1 that our CI built from nothing, a *seed*, and refuses it unless it has the SHA-256 in [`seed`](seed). This needs `curl` and `zstd`. All later stages run as always, and the compiler comes out the same, byte for byte.

**Such a build trusts the seed.** Stages 4 and 5 are equal with a bad seed too: one with a backdoor could copy itself into each compiler that it builds, and that comparison would pass. So whoever trusts nobody runs `./bootstrap.sh` without an option, at the commit that they want to use, and compares the SHA-256 of the compiler that it prints at the end. That uses no compiler of ours. On each release's commit our CI builds from nothing and from the seed, and both have to make the same compiler. To check the seed itself, build from nothing at the commit that `seed` names: the SHA-256 of its `build/stage1/bootstrap` has to be the one in `seed`.

A seed is always older than the sources that it builds, as Rust's stage 0 is. That has a price: the compiler's sources may only use what the pinned seed understands, and [`steps.sh`](steps.sh) may only give stage 1 options that it knows. Where they need more, first a newer seed is pinned, the stage 1 of a build from nothing. The workflow [Compiler](../../.github/workflows/compiler.yml) publishes it and prints its line.

## Huge pages

AnTT's steps in stage 1 take 5 to 15 % less time where Linux gives every program huge pages. Many systems, such as Ubuntu, give them only to a program that asks, and AnTT doesn't. To change that until the next start:

```sh
echo always | sudo tee /sys/kernel/mm/transparent_hugepage/enabled
```

## In a container

The scripts run as many tasks at once as `nproc` and `/proc/meminfo` leave room for. Those usually show the whole machine, and not a container's limits. So set `JOBS` there, as in `JOBS=4 ./bootstrap.sh`: at most the container's processors, and one for each 4 GiB of its memory, which has to be at least 8 GiB. Every stage and Cargo keep to it, but for some small steps of a stage. While Cargo builds the optimized image beside stages 3 to 5, there can be twice as many tasks. A task that runs antt may take up to 8 threads.

## Rechecking proofs

The `rattle` executable normally checks proofs itself, so a buggy compiler could accept a bad proof. For a program without `async`, assembly, or foreign code, you can instead [recheck its proofs](recheck/README.md) with AnTT alone and then compile it with the bootstrap backend.

## What is trusted

- AnTT and the Rust toolchain that builds it.
- The reference front end, which is not verified.
- The semantics of MIR and the model of x86 and Linux.
- The shell scripts that drive the build.

The final `rattle` executable is not verified, since it statically links AnTT (written in Rust) and `bootstrap.sh` builds it without checking proofs. [BACKEND.md](BACKEND.md) has the precise theorem, the full trusted base and the backend's design.
