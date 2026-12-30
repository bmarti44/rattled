<!-- Changed by the Rattled project: programs for ARM64, what verdict.sh does already, how each release is rechecked, and what that takes. -->
# Rechecking a verdict

An ordinary [`verdict.sh`](../../verdict.sh) verdict has passed the compiler's own check and both kernels. The kernels check the terms and show the statement. We still trust the compiler to choose the intended statement and compile the same MIR. `recheck.sh` compares the proof with a separately supplied claim and checks the MIR. With `-` as its output argument it stops there. Otherwise the small backend assembles a new executable. The recheck's executable guarantee applies only to that new file. [The two checks of `cat`](../../docs/THREAT_MODEL.md#one-program-through-both-paths) show the distinction.

If you don't trust the proofs' author, or the compiler that made their caches, set `KERNEL=both`. A hostile compiler also must not be able to change this tree or AnTT, so run it in a sandbox, or recheck in a fresh checkout that is given only its caches.

1. AnTT checks the claim, from `claims/` and the crates' `specs/`.
2. The verdict's MIR is written out as modules, with search trees for the backend.
3. AnTT checks the logic, the model of x86, the backend's proof, those modules and `Result.antt`, whose `Wanted` is the statement.
4. `antt-core` checks all of that and the compiler's files again, and then a term of that type. The compiler's copies of what the claim cites have to print as those of step 1 do.
5. `../assemble.sh` runs the backend on the modules.

To check a separate translation in step 2, set `MIR` to the absolute path of the MIR file and `LISTING` to that of the listing executable. Set `RUN_UNDER` to the command that runs it in a sandbox. Set it to an empty string only for a trusted build. The check leaves the proved part of the file in `cut.mir`. It still trusts the translation from source.

The proof has to be for the compiler's default type depth, unless `MAX_TYPE_DEPTH` names another.

Set `KERNEL=both` for a release too. By default only the kernel that AnTT itself uses runs, so proofs or caches that were crafted against a fault in it could pass. `both` adds AnTT's proved kernel, whose theorem doesn't cover sealing.

## From source to a proved compiler

```sh
./bootstrap.sh
bazel build --define checked=off //compiler/cli/verified
bootstrap/recheck/listing.sh build/listing
bootstrap/recheck/mir.sh build/listing compiler/cli/verified > build/verified.mir
MIR=$PWD/build/verified.mir LISTING=$PWD/build/listing RUN_UNDER= \
  bootstrap/recheck/recheck.sh verified build/verified $(bootstrap/recheck/caches.sh compiler/cli/verified)
```

Each step has passed. Run `./bootstrap.sh` without an argument here: given a compiler, it leaves an AnTT that isn't optimized and is many times slower. [`tools/ci/recheck`](../../../tools/ci/recheck) runs steps 2 to 5 for each release, with step 2 on another machine. These commands use no sandbox. To rule out a hostile stage, set `KERNEL=both`, set `RUN_UNDER` to a sandbox for steps 1, 4 and 5, and run step 2 in one. It has to end all of a step's processes before it returns. Even so, Cargo runs outside the sandbox on two files that stage 1 writes, `antt.shims` and `rattle.imports`. So a hostile stage 1 can have the compiler's binary include any file that you can read.

| Step | What it gives | What it trusts, besides the list below |
|---|---|---|
| 1 | Stage 1, which acts as its MIR does, and later stages that it builds | The reference front end, and that its MIR never faults |
| 2 | Proofs of `verified`, by the last stage | That no stage could change this tree or AnTT |
| 3 | `listing`, which has the front end, and is built as stage 1 is | The same as step 1, but its own source has no proof of safety |
| 4 | `verified`'s MIR, by `listing` | The front end's source |
| 5 | A check that those proofs are of that MIR, and a proved compiler | The source of `cli/listing` and `quote`, and `quote.awk`, which turn that MIR into modules |

So `verified`'s source is proved, with all three backends, and `build/verified` meets its claim, with no more trust than that in a binary that they built. **That doesn't cover stages 2 to 5.** They are compiled a crate at a time and linked with an image, by code that has no theorem. `rattle` also links AnTT as foreign code.

Step 3 takes as long as stage 1. With `KERNEL=both`, the last step takes 25 minutes on 16 processors, and 29 GB. All of steps 3 to 5 take 2 hours there, with AnTT's own build. A machine with 4 processors and 16 GB can do the last step too, in 2 hours: with `JOBS=4` it takes the same 29 GB, swap included. AnTT doesn't count swap, so set `PROCESS_MEMORY=60GiB` there.

## Programs for macOS and ARM64 Linux

A [release](../../../.github/workflows/release.yml) runs [`recheck-arm64`](../../../tools/ci/recheck-arm64) for both targets with plain loads.
One job makes the proofs of the small compiler and `cat` and the file of `cat`. Another runs [`recheck tools`](../../../tools/ci/recheck)
to build AnTT and both kernels from source and make `listing` with the bootstrap scripts. Each recheck runs on a fresh x86-64 Linux machine,
using the latter job's tools to read the sources and check both proofs. Bazel takes that same AnTT with
`--//bazel:antt=//:build/antt` to generate the source hash described below.
After comparing the program byte for byte, the recheck records the target, commit and SHA-256 of both files.
The release report checks those hashes against the two files in that job's upload.

The small backend writes only for x86-64 Linux, so [`by-compiler/`](by-compiler) takes a proved compiler between. It is `verified` with the target's parts, runs on x86-64 Linux and writes for that target. The scripts take the target as an argument, `aarch64-macos` or `aarch64-linux`.

For programs that can start threads, pass `--ordered` before the target to **both** scripts. Give them the proofs and MIR of the corresponding builds with `--define=loads=ordered`. For instance, [counter](claims/counter.antt) claims no IO, no panic, termination under the usual assumptions and status 200 on exit. It needs the compiler for ordered loads. The default remains plain. Keep the two compilers in separate folders. A mismatch in the compiler claim stops the recheck.

1. `by-compiler/compiler.sh TARGET` makes it from the caches of its proof. In one session AnTT shows that its claim is proved of its MIR. In another it shows that what the small backend makes of that MIR meets every claim that is proved of it. The two have different libraries `RattleTarget`, so they can't be one. [`Joint.antt`](Joint.antt) is the statement that passes between them, and it has to have the same content hashes in both, with all that it mentions.
2. `by-compiler/recheck.sh TARGET` checks a program's proof as `recheck.sh` does. Then it runs that compiler on the file `cut.mir`, whose MIR was checked, and prints the SHA-256 of what it made. That has to be, byte for byte, the executable that `rattle` made with the verdict, which `SAME_AS` names. `by-compiler/TARGET.antt`, such as [`aarch64-macos.antt`](by-compiler/aarch64-macos.antt), says why that file meets the claim. It stops if the compiler was proved for another meaning of its own claim.

So a later commit can use the compiler of an earlier one. Then the recheck of a program doesn't show that the later commit's own small compiler was rechecked. A record of a recheck therefore names the commit and the SHA-256 of the compiler that it ran, beside the program's commit.

**The order between kinds isn't part of the proof.** A proof is about one list for each kind of item in a crate: types, impls, functions, statics and thread locals. [`code_of`](../../compiler/backend/codegen/specs/Merged.antt) takes these lists out of a crate as the compiler reads it. A crate has its types, impls, statics and thread locals in one list, and `code_of` drops how they were mixed. The small compiler's claim is about every crate that gives the proof's lists (`are_these` in `by-compiler/TARGET.antt`), so the theorem holds for every mixture. But the backend writes its records in the order of that one list, so two mixtures can give two files. For the comparison with `rattle`'s, `listing` therefore leaves them as they are in the whole MIR. The order within one kind is part of the proof. If it were another in `cut.mir`, the lists made from that wouldn't be those of the verdict's theorem, and the kernels would refuse `Final.theorem` (`prove_claim` in `session.sh`).

**From the text that you read to what the kernels judge.** You read the claim `Compiles` in the specs, over the short types in [`types/`](types). The proofs' caches have the compiler's own files of those types, which hold more. Two comparisons lead from the one to the other:

- For a claim, `prove_claim` in `session.sh` has the kernels print it with all that it mentions, once from the source and once from the caches, and compares each line. Every recheck does that, for x86-64 Linux too. The claim of `verified` mentions `Compiles`, so in `compiler.sh` this covers `Compiles` over the files of the compiler's proof.
- `compiler.sh` also writes down the hashes of `Compiles` and of all that it mentions, from the source with `types/`. `by-compiler/recheck.sh` compares those with the hashes of `Compiles` over the files of the program's caches, which `by-compiler/TARGET.antt` is checked with.

`for-target.sh` lays out the tree as it is for a target, since these scripts know only the shared folders. For the programs that it names, `layout.py` compares the libraries, crates and files that they take there with what Bazel builds for that target. It can't compare the sources that a rule makes, and fails on one that it doesn't know.

**The compiler's MIR needs one file from Bazel.** The small compiler runs on Linux even when it writes macOS programs. Its MIR, its proof and the source hash must agree on the target, the Linux library and the load order. For example, after the bootstrap and the build of `build/listing` above, run this in Bash in `rattle` on x86-64 Linux. It selects macOS with ordered loads. Set `loads=plain` for the ordinary compiler or `target=aarch64-linux` for Linux.

```bash
set -euo pipefail
checkout=$PWD
target=aarch64-macos
loads=ordered
folder=targets/$target/verified
tree=$(mktemp -d)
bootstrap/recheck/for-target.sh "$target" linux "$tree" "$loads"
options=(--define=target="$target" --define=library=linux --define=loads="$loads" --define=checked=off)
bazel build "${options[@]}" --output_groups=+verdict "//$folder:verified" //compiler/cli/source-hash:source
bin=$(realpath bazel-bin)
(
  cd "$tree/rattle"
  source bootstrap/steps.sh
  PATH="$checkout/build/cargo/release:$PATH" generate_sources
  cp "$bin/compiler/cli/source-hash/src/lib.rt" build/compiler/cli/source-hash/src/lib.rt
  bootstrap/recheck/mir.sh "$checkout/build/listing" "$folder" > "$tree/verified.mir"
  BIN="$bin" bootstrap/recheck/caches.sh "$folder" > "$tree/caches"
)
order=()
if [ "$loads" = ordered ]; then order=(--ordered); fi
mapfile -t caches < "$tree/caches"
MIR="$tree/verified.mir" LISTING="$checkout/build/listing" RUN_UNDER='' KERNEL=both \
  bootstrap/recheck/by-compiler/compiler.sh "${order[@]}" "$target" "$tree/compiler" "${caches[@]}"
```

The file has one constant, a hash of the compiler's sources and of their names. Bazel keeps a target's own files under other names than that tree, so the two hashes differ, and the proof is of MIR with Bazel's. The compiler puts it into the files that its steps leave for each other, and refuses those of another version. `verified` uses only its streams, as it claims, and so neither writes nor reads such a file. Nobody has to trust the constant: the kernels check the proof of the very MIR that the compiler is made from, whatever it says there. With a wrong one the recheck fails.

**Rechecking a program.** Continue the ordered example in the same shell, using a clean, committed checkout. `verdict.sh` removes its temporary Bazel output when it finishes. Make a direct build to keep the proof modules for `counter`. Use the cross-compiler that orders loads, with the program's own system library. The separate copy below lets [`whole.sh`](../../targets/aarch64-linux/tests/whole.sh) replace `build/rattle` without changing the compiler in the original checkout. Have Bazelisk on `PATH` under both names. The commands here call `bazel` and `whole.sh` calls `bazelisk`. For Linux that script builds the native tools too. It uses `rustup` to install the toolchain and the musl targets for x86-64 and ARM64, and Cargo to fetch their dependencies.

```bash
[ "$loads" = ordered ]
system=${target#*-}
folder=tests/programs/counter
other=$(mktemp -d)
git -C "$checkout/.." archive HEAD | tar -C "$other" -xf -
(
  cd "$other/rattle"
  install -D "$checkout/build/rattle" build/rattle
  targets/aarch64-linux/tests/whole.sh "$target"
  install build/rattle.ordered build/rattle
  bazel build --//bazel:rattle=//:bootstrapped --define=target="$target" --define=library="$system" \
    --define=loads=ordered --define=checked=off --output_groups=+verdict "//$folder:counter"
)
program_bin=$(realpath "$other/rattle/bazel-bin")
bootstrap/recheck/for-target.sh "$target" "$system" "$other/laid" ordered
(
  cd "$other/laid/rattle"
  bootstrap/recheck/mir.sh "$checkout/build/listing" "$folder" > "$other/counter.mir"
  BIN="$program_bin" bootstrap/recheck/caches.sh "$folder" > "$other/caches"
)
mapfile -t caches < "$other/caches"
MIR="$other/counter.mir" LISTING="$checkout/build/listing" RUN_UNDER='' KERNEL=both \
  COMPILER="$tree/compiler" SAME_AS="$program_bin/$folder/counter" \
  bootstrap/recheck/by-compiler/recheck.sh --ordered "$target" counter "$other/counter" "${caches[@]}"
```

The program's MIR needs neither `generate_sources` nor a copy of the compiler's source hash. On success `"$other/counter"` is the executable for the target. The empty `RUN_UNDER` in both examples assumes a faithful build of `listing`. See the isolation requirements above.

For a program that takes plain loads, first make the small compiler with `loads=plain`. In the program example, drop the first line that tests `"$loads"` and replace `counter` throughout with the new program's name, using its own folder and claim. Keep the plain `build/rattle` that `whole.sh` leaves, select `--define=loads=plain` in the build, pass `plain` to `for-target.sh` and omit `--ordered` from the recheck.

**This trusts more than a recheck for x86-64 Linux.** The kernels check the proof of the small compiler, and that compiler then ran once to make this file. That run is trusted to go as the models of x86-64 and Linux say. For x86-64 Linux, AnTT computes each byte of the file itself. The comparison with `rattle`'s file is a second witness for that run, and no proof. Both compilers have the same source for that part, so an error in the source would show in neither.

## What is trusted

- AnTT, `antt-core`, and the toolchain that builds them.
- The logic's definitions, the model of x86-64 and Linux, and [the statement of the backend's theorem](../../compiler/backend/refinement/DETAILS.md#reading-order).
- The claim, the specs that it cites, and `types/`. The compiler makes those types from a crate's source, so read them beside it.
- `Result.antt`, `Meets` in the proof's `Index`, and [what the backend's theorem trusts](../BACKEND.md#what-is-trusted), but for the reference.
- These scripts, with `../assemble.sh`, `../modules.sh`, `../steps.sh` and `../mounts/generate.sh`. `quote.awk` counts only with a file of MIR.

For [another target](#programs-for-macos-and-arm64-linux) also:

- The one run of the small compiler, on the machine that rechecks. If it went wrong, the file could do anything, and only the comparison with `rattle`'s would tell.
- The folder that `compiler.sh` left, from then on. The hash in it finds damage, not an exchange.
- `cli/listing` and `quote.awk`, for giving AnTT the same MIR that the compiler reads. Otherwise the proof could be of another program than the file.
- That `IsProved` in `Joint.antt` has the same content hashes in both sessions of `compiler.sh`. Otherwise the first could prove less than the second takes from it, and nothing would say that the compiler keeps its claim.
- That `Compiles` has the same content hashes in `compiler.sh` and in `recheck.sh`. Otherwise the compiler could be proved for another meaning of a right file, such as another target's, than the one that `by-compiler/TARGET.antt` uses.
- AnTT's content hashes, for both comparisons.
- `by-compiler/TARGET.antt`, its choice of `TARGET.plain.antt` or `TARGET.ordered.antt` for the process theorem, `by-compiler/Proved.antt` and `ForEachClaim.antt`, as `Result.antt` for x86-64 Linux, and `for-target.sh` among the scripts.

## What a compiler's claim leaves out

- Correct translation from MIR to bytes is promised only on status 0. The [claim](claims/verified.antt) also restricts IO and rules out panic. A compiler that always reports failure or never ends can meet it. So `tools/ci/recheck` ends by having `build/verified` compile its own source, and that result has to write the same bytes. This takes about 20 minutes.
- An output that overflows at once counts as compiled.
- The output is right only if the input's MIR has all that it names, gives each static a value of its type and never faults, at the limits in the file. Step 5 shows that of `cut.mir`.
- `verified` gives no correctness guarantee for the source-to-MIR translation in its `mir` step.
- Only a claim at the lowest levels, `Claim {0, 0}`, can be rechecked, and only of a program with no `async` code, `asm fn` or foreign function.
