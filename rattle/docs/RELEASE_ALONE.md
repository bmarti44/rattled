# Working with a release alone

<!-- By the Rattled project. tests/release checks the commands, also on the example. -->

A release has the compiler, the library and the command `rattle-run`. With these you can write a program, prove it and run it, without Bazel and without a network. Other pages often say `bazel run` or `bazel build`. This one says what to do instead. If you are new here, read [a first program](FIRST_PROGRAM.md) before it.

From 0.3 on, the [Mac release](../../README.md#on-a-mac) includes the library's proofs too. A verdict that counts for macOS comes only from x86-64 Linux.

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

**The folder's name is the crate's name.** In `store/`, the code's types are in `Rattle.store.types`, and the definitions of `specs/` in `Rattle.store.specs`. So if you copy or rename the folder, change `Rattle.store` in its `.antt` files too. A `-` in the folder's name is a `_` in the crate's. `rattle-run` proves one crate, which can use only the standard library. A program of several crates needs Bazel for its proofs, but [not to be built and tried](#a-program-of-several-crates).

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

## What the next run takes from this one

After an edit, most proofs of a program are as they were. So `rattle-run` keeps AnTT's files of the program's own proofs, and AnTT takes those whose text and all that they read is still the same. The first line on standard error then says so, and `--disk-cache=off` makes them all anew.

- **Where they are.** In `~/.cache/rattled/kept`, or below `$XDG_CACHE_HOME`, with a folder for each program's path, compiler, library, number of processors, limits of the shell and `--only`. With and without `-O3`, it is the same one. You can delete it at any time. Each takes 5 MiB for a program of 91 lines and 221 MiB for one of 11,305. `rattle-run` deletes those that nobody used for two weeks, and nothing else there. To have them on another disk, set `$XDG_CACHE_HOME`, since it takes no link for `kept`.
- **Who can write there.** AnTT believes these files, and no kernel checks them again. Somebody who can write there could have a false contract accepted, so only you have a right to the folder. If others have one, `rattle-run` says so, and takes and keeps nothing. That doesn't stop what runs with your own rights: any program that you start can write there, also one that `rattle-run` has just built.
- **What isn't kept.** The files of a run in which a function that it was to prove has no proof, or in which a text isn't the same after that step as before it. If only a later step fails, such as putting the whole program together, they are kept. Nor is anything kept of a program of one file that has the word `mod`, `include_str` or `include_bytes`, since it may be more than that file. As a folder with `src/main.rt`, it is kept.
- **When the compiler or its library changes meanwhile**, as with an update of the release, the run ends with an error, also with `--disk-cache=off`. So it does if a folder above them moves or gets other rights. Then run it again. A change that is undone before the step ends can go unnoticed.
- **What isn't faster.** The step that puts the whole program together starts from nothing each time.
- **New lines.** A line above other functions moves them, and a panic says its line. So `rattle-run` makes proofs that hold wherever a function lies, and AnTT takes those again. Such proofs are larger, which costs a large program some time after other edits. For the step of the proofs alone, with 4 threads:

  | Lines of the program | A new line at the top | An edit of one body |
  |---|---|---|
  | 91 | 1.8 s, now 1.7 | 1.8 s, now 1.8 |
  | 1,153 | 3.4 s, now 2.8 | 2.9 s, now 3.0 |
  | 11,305 | 14.7 s, now 9.4 | 8.8 s, now 9.4 |

How long `rattle-run --output` took with 0.2.0's compiler on an Intel Xeon 8573C, with 4 threads:

| Lines of the program | First run | After an edit of one body | Of that, putting it together |
|---|---|---|---|
| 91 | 6.0 s | 5.8 s | 3.8 s |
| 1,153 | 12.8 s | 10.6 s | 7.2 s |
| 11,305 | 42.4 s | 20.5 s | 9.0 s |

**What the next run says** is the same as from nothing, except that a check from nothing can run out of memory or time where this one doesn't. What it takes was checked in full before. To see whether a program can be proved from nothing on your machine, use `--disk-cache=off`.

That goes as far as AnTT's cache is right. AnTT calls it its weakest part, and [some known faults](THREAT_MODEL_DETAILS.md#how-it-has-been-tested) need files of an earlier text. If a proof surprises you, run it with `--disk-cache=off`. `verdict.sh` never reads these files.

## Trying a program before it is proved

`rattle-run --unproved store` proves nothing. The program then checks its arithmetic, its indexes and its casts while it runs. **It checks no contract.** Three things can stand in the way:

- **"its unsafe code and contracts need `#[allow(unproved_code)]`".** Put `#![allow(unproved_code)]` at the top of `src/main.rt`. It says that you know that nobody checks your contracts.
- **"only a proof can show what `lock` asks for, so without one this needs an `unsafe` block".** Some functions of the library have a `requires`, such as the `lock` of a mutex with a level. Without a proof, you have to answer for that yourself: write `unsafe { queue.lock() }`.
- **"nothing checks what this body's contract asks for".** A function with a `requires` can't have such a block, since nobody checks its callers. Leave its `requires` out while you try the program.

Make these edits in a copy of the folder, which has the same name in another place, so that none stays in the program that you prove. [The reference](REFERENCE.md#a-program-without-proofs) has the reasons.

## A program of several crates

To build a program with several crates, use `--unproved` and put a file called `crates` in the program's folder. List dependencies before the crates that use them. For example, this program has three crates.
```
shapes=shapes/src/lib.rt
store=store/src/lib.rt,shapes
app=src/main.rt,shapes,store
```

Use an ordinary file for `crates`. Each line gives a crate name, its first source file relative to the program's folder, and the names of any other crates it uses. You can leave out `core` and `std`. Every crate can use both. The last crate contains `main` and gives the program its name.

`rattle-run --unproved --disk-cache=on FOLDER` keeps intermediate code and interfaces in `~/.cache/rattled/crates`. The next build can reuse them, along with machine code for some functions. An edit to a public type may require rebuilding every caller. [The reference](REFERENCE.md#a-crate) explains when this cache is used and who may write to it.

With the default `--disk-cache=auto`, the runner keeps proofs. Unproved builds can use the code cache once a session switches to a separate process per build. Use `--disk-cache=off` to disable both caches. On a Mac, use `--disk-cache=off` for a session until [the session tests](REFERENCE.md#a-crate) pass there.

## Building after each edit

```sh
rattle-run --unproved --watch --output app store
```

This builds `store` each time you save a source file. It writes the executable to `app` and leaves it there when you interrupt the session. Keep `app.partial`, `app.axioms` and `app.left_out` free for the same session. Leave room on the filesystem for a temporary name such as `app.0.partial`. Choose an output on a file system that supports hard links, since the session uses one to name a program made by a helper process. It never runs the program. Each completed build prints one line.

- `built, not proved` means `app` is ready to run.
- `failed` follows the diagnostics. The previous `app` has been removed.

The session keeps the program in memory between edits. It reports when it reaches its memory threshold and then starts a new process for each build. Use `--session-memory BYTES` to change the threshold. The default is a quarter of the machine's memory or a quarter of the container's limit, whichever is smaller. A pipe supplying a file of a built crate also triggers the switch. Each build that reads the pipe needs its own writer and skips the code cache. Stop the watch before turning a regular file into a pipe. Once regular files replace all the pipes, `auto` can use the cache. A process that has to retry without the disk cache may leave the next build with more work. The program from the retry is ready to use when the session reports success.

With `--disk-cache=on`, a separate process can update the cache before the first answer if at least half the source crates are there already. While the watch builds in memory, a helper reads the sources again and saves intermediate code after five seconds without an edit. After a switch to separate processes each build can update the cache directly. A later process can use those files. While the session is running, other invocations of `rattle-run` cannot use its output name. After changing the file `crates`, restart the session to pick up the new list.

To prove a program of one crate, use `rattle-run` without `--watch` or `--unproved`. For several crates, use Bazel.

## What only `verdict.sh` can say

`rattle-run` makes a development build. It checks each proof of your program, but it takes the library's proofs as given, and checks with one of AnTT's two kernels. **Only `verdict.sh` gives a verdict that counts.** It proves the library too, checks everything with both kernels, and prints what the verdict promises. It needs x86-64 or ARM64 Linux, Git, Bazel and a network. For a program for macOS it has to be x86-64. [The first guide](FIRST_PROGRAM.md#before-you-rely-on-it) says how to run it for a folder like this one, and [the threat model](THREAT_MODEL.md#which-build-counts) which build counts.
