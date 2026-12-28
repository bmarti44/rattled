# Working with a release alone

<!-- By the Rattled project. tests/release checks the commands, also on the example. -->

A release has the compiler, the library and the command `rattle-run`. With these you can write a program, prove it and run it, without Bazel and without a network. Other pages often say `bazel run` or `bazel build`. This one says what to do instead. If you are new here, read [a first program](FIRST_PROGRAM.md) before it.

A release for a Mac [lacks the library's proofs, for now](../../README.md#on-a-mac). There `rattle-run --only` and `rattle-run --unproved` work, and the commands that make a proved program end with an error that says so.

## Where the files go

```
store/
  src/main.rt               the program, which starts here
  src/command.rt            a module, named by `mod command;` in main.rt
  specs/Lib.antt            definitions that contracts use
  specs/Command.antt        more of them, named by `pub mod Command` in Lib.antt
  proofs/Lib.antt           answers to goals that the default tactic leaves open
  proofs/Invariants.antt    what holds in each turn of a loop
```

Only `src/main.rt` has to be there. [The example `store`](../examples/store/README.md) is a whole program in this form.

**The folder's name is the crate's name.** In `store/`, the code's types are in `Rattle.store.types`, and the definitions of `specs/` in `Rattle.store.specs`. So if you copy or rename the folder, change `Rattle.store` in its `.antt` files too. A `-` in the folder's name is a `_` in the crate's. `rattle-run` proves one crate, which can use only the standard library. A program of several crates needs Bazel.

## Proving

| Where you read | With a release alone |
|---|---|
| `bazel build //PACKAGE:store` | `rattle-run --output FILE store` proves it all, and writes the program to `FILE` |
| | `rattle-run store` proves it all, and runs it |
| `bazel run //PACKAGE:store.dev -- --only PREFIX` | `rattle-run --only PREFIX store` |
| the same with `--explain` | `rattle-run --only PREFIX --explain store` |
| `o3 = True`, on x86-64 | `rattle-run -O3 store`. On ARM64 no proof covers an optimized program, so there this is refused |

`--only` tries the functions whose names start with `PREFIX` and those that they call, and makes no program. Write `-` for `::`, and `impl-` before the type of a method: `command-parse`, `store-impl-Store-set`. You can give it several times. What passes there is not the whole proof, so run without `--only` in the end.

`--explain` proves nothing. It prints what the contracts of those functions mean, with every name in full.

If a goal stays open, the message has its name, the facts that you may use, and a text to paste into `proofs/Lib.antt`. Copy names from there.

If all is proved, `rattle-run` says so in one line on standard error, before the program starts. Without that line, you have no proof of the whole program. It says nothing of `#[test]` functions, which `rattle-run` leaves out. Only Bazel builds, proves and runs those.

## Trying a program before it is proved

`rattle-run --unproved store` proves nothing. The program then checks its arithmetic, its indexes and its casts while it runs. **It checks no contract.** Three things can stand in the way:

- **"its unsafe code and contracts need `#[allow(unproved_code)]`".** Put `#![allow(unproved_code)]` at the top of `src/main.rt`. It says that you know that nobody checks your contracts.
- **"only a proof can show what `lock` asks for, so without one this needs an `unsafe` block".** Some functions of the library have a `requires`, such as the `lock` of a mutex with a level. Without a proof, you have to answer for that yourself: write `unsafe { queue.lock() }`.
- **"nothing checks what this body's contract asks for".** A function with a `requires` can't have such a block, since nobody checks its callers. Leave its `requires` out while you try the program.

Make these edits in a copy of the folder, which has the same name in another place, so that none stays in the program that you prove. [The reference](REFERENCE.md#a-program-without-proofs) has the reasons.

## What only `verdict.sh` can say

`rattle-run` makes a development build. It checks each proof of your program, but it takes the library's proofs as given, and checks with one of AnTT's two kernels. **Only `verdict.sh` gives a verdict that counts.** It proves the library too, checks everything with both kernels, and prints what the verdict promises. It needs x86-64 or ARM64 Linux, Git, Bazel and a network. For a program for macOS it has to be x86-64. [The first guide](FIRST_PROGRAM.md#before-you-rely-on-it) says how to run it for a folder like this one, and [the threat model](THREAT_MODEL.md#which-build-counts) which build counts.
