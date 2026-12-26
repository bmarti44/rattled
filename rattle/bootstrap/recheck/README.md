<!-- Changed by the Rattled project: what verdict.sh does already, how each release is rechecked, and what that takes. -->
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

Each step has passed. [`tools/ci/recheck`](../../../tools/ci/recheck) runs steps 2 to 5 for each release, with step 2 on another machine. These commands use no sandbox. To rule out a hostile stage, set `KERNEL=both`, set `RUN_UNDER` to a sandbox for steps 1, 4 and 5, and run step 2 in one. It has to end all of a step's processes before it returns. Even so, Cargo runs outside the sandbox on two files that stage 1 writes, `antt.shims` and `rattle.imports`. So a hostile stage 1 can have the compiler's binary include any file that you can read.

| Step | What it gives | What it trusts, besides the list below |
|---|---|---|
| 1 | Stage 1, which acts as its MIR does, and later stages that it builds | The reference front end, and that its MIR never faults |
| 2 | Proofs of `verified`, by the last stage | That no stage could change this tree or AnTT |
| 3 | `listing`, which has the front end, and is built as stage 1 is | The same as step 1, but its own source has no proof of safety |
| 4 | `verified`'s MIR, by `listing` | The front end's source |
| 5 | A check that those proofs are of that MIR, and a proved compiler | The source of `cli/listing` and `quote`, and `quote.awk`, which turn that MIR into modules |

So `verified`'s source is proved, with all three backends, and `build/verified` meets its claim, with no more trust than that in a binary that they built. **That doesn't cover stages 2 to 5.** They are compiled a crate at a time and linked with an image, by code that has no theorem. `rattle` also links AnTT as foreign code.

Step 3 takes as long as stage 1. With `KERNEL=both`, the last step takes 25 minutes on 16 processors, and 29 GB. All of steps 3 to 5 take 2 hours there, with AnTT's own build. A machine with 4 processors and 16 GB can do the last step too, in 2 hours: with `JOBS=4` it takes the same 29 GB, swap included. AnTT doesn't count swap, so set `PROCESS_MEMORY=60GiB` there.

## What is trusted

- AnTT, `antt-core`, and the toolchain that builds them.
- The logic's definitions, the model of x86-64 and Linux, and [the statement of the backend's theorem](../../compiler/backend/refinement/DETAILS.md#reading-order).
- The claim, the specs that it cites, and `types/`. The compiler makes those types from a crate's source, so read them beside it.
- `Result.antt`, `Meets` in the proof's `Index`, and [what the backend's theorem trusts](../BACKEND.md#what-is-trusted), but for the reference.
- These scripts, with `../assemble.sh`, `../modules.sh`, `../steps.sh` and `../mounts/generate.sh`. `quote.awk` counts only with a file of MIR.

## What a compiler's claim leaves out

- Correct translation from MIR to bytes is promised only on status 0. The [claim](claims/verified.antt) also restricts IO and rules out panic. A compiler that always reports failure or never ends can meet it.
- An output that overflows at once counts as compiled.
- The output is right only if the input's MIR has all that it names, gives each static a value of its type and never faults, at the limits in the file. Step 5 shows that of `cut.mir`.
- `verified` gives no correctness guarantee for the source-to-MIR translation in its `mir` step.
- Only a claim at the lowest levels, `Claim {0, 0}`, can be rechecked, and only of a program with no `async` code, `asm fn` or foreign function.
