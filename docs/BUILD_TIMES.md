# Build times beside Blood's

<!-- By the Rattled project. -->

[Blood](https://github.com/anomalyco/blood) is a language that is very fast after an edit. [Its README](https://github.com/anomalyco/blood/blob/427981f4d5a53da52eaa1f70b75170bd23c2de46/README.md) says: "In Blood's own 3.6 million lines, checking a one-line change to a compiler function took about 0.2 seconds." This page has its times beside ours, on the same machine.

**In short, after an edit, and without proofs:**

- **Until the new program has run,** Rattled's session is faster than Blood after each kind of edit and at every size, also with Blood's daemon.
- **Until the edit is checked,** Blood with its daemon is faster at 100,000 lines, and at 10,000 for an added line. At 3.6 million lines Rattled's session is faster, but not for the first edit of a file. That takes it 122 ms, and Blood 71.9 ms.
- **Without a running session of Rattled's,** Blood checks an edit in a large program much faster. At 3.6 million lines that takes it 0.1 to 0.3 seconds, and Rattled 10 to 14.

**These are the times before release 0.3,** which is about faster builds. At the end of 0.3 the same script runs again, in three jobs.

What the tables show, and what they don't:

- **No proofs.** Both programs are built with the checks that they make while they run. [One function with a contract](#one-function-with-a-contract) is a table of its own.
- **Linux on x86-64,** in one job on one of GitHub's free machines, with 4 processors.
- **A generated program,** the same in both languages.
- **Rattled 0.1.0 against Blood 0.0.25.** Both have a newer release, which came out while the race ran: Rattled 0.2.0, and [Blood 0.0.26](https://github.com/anomalyco/blood/releases/tag/v0.0.26), which has no daemon any more. The next race takes the newest of both.
- **Both can keep a process running** from edit to edit. Rattled's session does with `--watch`, and Blood's daemon with `BLOOD_DAEMON=1`. The daemon was off by default, and [Blood's authors have removed it](https://github.com/anomalyco/blood/commit/d48df7b26b7d01000c6e78bdc3a676ca17904ba6) since. Without one, both start a new process for each command. Blood's finds its store on the disk, and Rattled's starts from nothing.

## Until the new program has run

Each time is a median. It starts when the edited file is closed, and ends when the new program has printed the right number. The fastest for each edit is bold.

| Edit | | 1,000 lines¹ | 10,000 | 100,000 | 3.6 million |
|---|---|---|---|---|---|
| One line of a function's body | Blood | 261 ms | 291 ms | 982 ms | 39.4 s |
| | Blood, its own backend³ | 84.6 ms | 122 ms | 492 ms | – |
| | Blood, daemon | 202 ms | 220 ms | 826 ms | 33.7 s |
| | Blood, daemon and own backend³ | 62.7 ms | 90.4 ms | 396 ms | – |
| | Rattled, session | **6.5 ms** | **18.1 ms** | **35.9 ms** | **89.3 ms** |
| | Rattled, session, a file's first edit⁴ | 14.6 ms | 26.0 ms | 45.3 ms | 175 ms |
| | Rattled, new process | 21.9 ms | 64.5 ms | 410 ms | 14.0 s |
| A comment line added at the top of a file | Blood | 232 ms | 424 ms | 1.6 s | 61.2 s |
| | Blood, its own backend³ | 62.4 ms | 91.5 ms | 228 ms | – |
| | Blood, daemon | 177 ms | 355 ms | 1.6 s | 59.3 s |
| | Blood, daemon and own backend³ | 43.8 ms | 63.0 ms | 163 ms | – |
| | Rattled, session | **7.5 ms** | **21.6 ms** | **42.8 ms** | **95.4 ms** |
| | Rattled, new process | 21.8 ms | 63.7 ms | 413 ms | 13.9 s |
| A constant that 100 functions read² | Blood | 367 ms | 726 ms | 3.3 s | 127.5 s |
| | Blood, its own backend³ | 526 ms | 932 ms | 4.1 s | – |
| | Blood, daemon | 236 ms | 521 ms | 2.8 s | 123.7 s |
| | Blood, daemon and own backend³ | 375 ms | 709 ms | 3.5 s | – |
| | Rattled, session | **8.3 ms** | **36.4 ms** | **84.6 ms** | **240 ms** |
| | Rattled, new process | 22.0 ms | 63.3 ms | 412 ms | 13.9 s |
| From nothing | Blood | 581 ms | 1.1 s | 6.2 s | 245.1 s |
| | Blood, its own backend³ | 2.4 s | 2.9 s | 8.7 s | – |
| | Blood, daemon | 571 ms | 1.0 s | 6.2 s | 241.2 s |
| | Rattled, a session's first build | 96.1 ms | 142 ms | 628 ms | 19.2 s |
| | Rattled, new process | **21.3 ms** | **62.5 ms** | **411 ms** | **14.5 s** |

One run of the program is part of each time. Alone, that takes up to 3 ms at the first three sizes, and 4 to 11 with Blood's own backend. At 3.6 million lines it takes 32.3 ms for Blood's program, and 52.1 for the one that Rattled's session writes.

## Until it's checked

**This isn't the same work on both sides.** Rattled has no command that only checks, so its times include writing the program. Blood's don't.

Two of the bold times are close: the mistake at 100,000 lines, and the constant at 3.6 million. Of two samples, one from each side, the one of the faster side is shorter in less than three of four cases.

| Edit | | 1,000 lines¹ | 10,000 | 100,000 | 3.6 million |
|---|---|---|---|---|---|
| One line of a function's body | Blood | 30.9 ms | 36.2 ms | 33.8 ms | 104 ms |
| | Blood, daemon | 17.2 ms | 20.6 ms | **21.3 ms** | 71.9 ms |
| | Rattled, session | **5.3 ms** | **16.7 ms** | 33.4 ms | **37.5 ms** |
| | Rattled, session, a file's first edit⁴ | 13.5 ms | 24.7 ms | 42.6 ms | 122 ms |
| | Rattled, new process | 21.3 ms | 63.8 ms | 408 ms | 13.9 s |
| A comment line added at the top of a file | Blood | 21.4 ms | 26.2 ms | 23.4 ms | 87.2 ms |
| | Blood, daemon | 10.2 ms | **11.9 ms** | **13.0 ms** | 59.1 ms |
| | Rattled, session | **6.3 ms** | 20.3 ms | 40.2 ms | **43.3 ms** |
| | Rattled, new process | 21.2 ms | 62.9 ms | 411 ms | 13.9 s |
| A constant that 100 functions read² | Blood | 40.8 ms | 94.9 ms | 126 ms | 315 ms |
| | Blood, daemon | 22.9 ms | 57.1 ms | **72.2 ms** | 207 ms |
| | Rattled, session | **7.2 ms** | **35.1 ms** | 81.8 ms | **183 ms** |
| | Rattled, new process | 21.4 ms | 62.7 ms | 410 ms | 13.9 s |
| A mistake, until it's reported | Blood | 28.4 ms | 40.6 ms | 45.6 ms | 205 ms |
| | Blood, daemon | 22.3 ms | 30.9 ms | **35.9 ms** | 126 ms |
| | Rattled, session | **6.1 ms** | **14.8 ms** | 39.3 ms | **38.2 ms** |
| | Rattled, new process | 15.0 ms | 44.3 ms | 299 ms | 10.0 s |
| From nothing | Blood | 235 ms | 412 ms | 2.2 s | 84.6 s |
| | Blood, daemon | 233 ms | 398 ms | 2.2 s | 82.9 s |
| | Rattled, a session's first build | 95.0 ms | 141 ms | 625 ms | 19.1 s |
| | Rattled, new process | **20.7 ms** | **61.8 ms** | **409 ms** | **14.4 s** |

¹ This column isn't only a shorter program. Its packages have at most about 500 lines and its files 250, where the larger programs have up to 20,000 and 500.

² At 1,000 lines it's 15 functions.

³ `BLOOD_DEV_BACKEND=x64` switches it on, and Blood's documents don't mention that. At 3.6 million lines it needed more than the 14 GiB of memory that each side may use.

⁴ The session looks at the files that were edited last more often than at the others. So it notices a file's first edit later.

## Memory

| | | 1,000 lines | 10,000 | 100,000 | 3.6 million |
|---|---|---|---|---|---|
| Held between two edits | Blood, daemon | 0.2 GiB | 0.2 GiB | 0.5 GiB | 0.6 GiB |
| | Rattled, session | 0.2 GiB | 0.2 GiB | 0.5 GiB | 7.1 GiB |
| At most, in a build after an edit | Blood | 0.2 GiB | 0.2 GiB | 0.5 GiB | 9.2 GiB |
| | Blood, daemon | 0.2 GiB | 0.3 GiB | 0.6 GiB | 9.9 GiB |
| | Rattled, session | 0.2 GiB | 0.2 GiB | 0.5 GiB | 7.6 GiB |
| | Rattled, new process | 0.04 GiB | 0.06 GiB | 0.2 GiB | 3.3 GiB |

- **Without its own backend or its daemon, Blood holds nothing between two commands.** Its own backend leaves up to four processes for half a minute, which hold 0.1 to 0.3 GiB. With the daemon as well it's 0.9 at 100,000 lines.
- **The daemon's own numbers** are from after its builds. After its checks it held less, up to 0.2 GiB, but once 1.5 at 3.6 million lines.
- **Blood's store** takes 0.1 to 0.2 GiB on the disk at the first three sizes, and 2.5 at 3.6 million lines. Rattled kept nothing on the disk here.

## Where Blood is faster

- **Any check after an edit in a large program, if Rattled has no session running.** Also without its daemon, Blood is ahead from about 1,000 lines on for an added line, 3,300 for a function's body, 8,000 for a mistake and 19,000 for the constant. That is computed from the sizes on both sides of it. At 100,000 lines it's 3 to 18 times as fast, and at 3.6 million 44 to 159 times.
- **Every check at 100,000 lines with its daemon, also against the session.** An added line takes 13.0 ms there, and 40.2 with Rattled. A function's body takes 21.3 against 33.4, the constant 72.2 against 81.8, and a mistake 35.9 against 39.3. Of these, only the added line is faster without the daemon too, with 23.4 ms.
- **A file's first edit, also against the session.** Computed in the same way, Blood checks it sooner from about 5,000 lines on with its daemon, and from about 61,000 without.
- **Two builds at 100,000 lines with Blood's own backend,** against a new process of Rattled's. After an added line the program has run in 228 ms, or 163 with the daemon, and Rattled needs 413. For a function's body it's 396 ms with the daemon, against 410.
- **Memory,** as the table above shows.

## How the times grow

- **Blood's check** grows slowly. For a function's body it goes from 30.9 ms to 104, and with the daemon from 17.2 to 71.9, while the program grows 3,400 times.
- **Blood's time until the program has run** grows with the whole program. At 3.6 million lines its own profile shows that a build goes through 380,000 units of code to compile one.
- **Rattled's session** checks a function's body in a time that grows with its package. The two largest programs have packages of the same size, and it takes 33.4 ms and 37.5 there, although one program is 36 times as large. Two checks grow with the program too: a file's first edit from 42.6 ms to 122, and the constant from 81.8 to 183. Until the program has run, a function's body takes 35.9 ms and 89.3. Most of that difference is the run itself.

**One word costs Rattled's session much of its time.** Each file of our program has a function with the name `total`, which is also a mark that a crate can have. After an edit of a file with this word, the session looks up all names of the package again. It does the same for a file with unsafe code or a contract. We tried another name in [a job of its own](https://github.com/bmarti44/rattled/actions/runs/52360453427), on another machine, a Xeon 6975P-C. There an edit of a body was checked in 1.3, 2.3 and 3.7 ms at 10,000, 100,000 and 3.6 million lines, and with `total` in 10, 25 and 28. An edit of the constant takes as long with either name. Release 0.2.0 has this too.

**A new process of Rattled's reads and checks everything again.** That is most of its time, as [another job](https://github.com/bmarti44/rattled/actions/runs/52359995399) on an EPYC 9V74 shows:

| Lines (packages) | Reading and checking | Machine code | Linking | Together |
|---|---|---|---|---|
| 10,170 (1) | 32 ms | 9 ms | 5 ms | 46 ms |
| 100,549 (5) | 211 ms | 76 ms | 16 ms | 301 ms |
| 1 million (50) | 2.0 s | 0.8 s | 0.1 s | 2.9 s |

This is `rattle build`. The short command `rattle-run --unproved` starts it, from release 0.3 on for [programs of several packages](../rattle/docs/RELEASE_ALONE.md#a-program-of-several-crates) too.

## One function with a contract

**These are two promises, and not one race.** Blood has contracts too. [Its authors write](https://github.com/anomalyco/blood/blob/427981f4d5a53da52eaa1f70b75170bd23c2de46/.github/SECURITY.md?plain=1#L31): "`requires` and `ensures` are checked while the program runs. They are not proofs." Before a program runs, Blood checks types, ownership, which services a function uses, and ranges of whole numbers where a type asks for one. It may also [refuse a call](https://github.com/anomalyco/blood/blob/427981f4d5a53da52eaa1f70b75170bd23c2de46/skills/blood/references/language.md?plain=1#L184) whose number plainly breaks a `requires`. Rattled proves the contract for all values before the program runs.

The function returns the middle of two numbers, in a small program of its own. Blood ran without its daemon here.

| Edit | Blood has checked it | Blood's program has run | Rattled has proved the function | Rattled has proved everything, and the program has run |
|---|---|---|---|---|
| One line of its body | 29.2 ms | 195 ms | 1.3 s | 5.3 s |
| A comment line above it | 17.0 ms | 169 ms | 1.3 s | 5.3 s |

If the body is wrong for some numbers, as `low / 2 + high / 2` is, Rattled refuses the program and names such numbers. Blood's program stops when it meets some.

To prove the function alone, we used a newer `rattle-run`, from the script's commit, with the compiler of 0.1.0. All other times of Rattled's are of the release as it is.

## In Blood's own repository

The 0.2 seconds in Blood's README are about its own repository. So we edited that too, and ran `blood check FILE` for the edited file. It has 4,351,364 lines, with blank ones and comments. Each time is a median of 30 edits.

| Edited file | | One line of a function | A comment line added at the top |
|---|---|---|---|
| `compiler/drive/cli.blood`, where Blood's own benchmark makes its edit | Blood | **190 ms** | **190 ms** |
| | Blood, daemon | 1.2 s | 1.2 s |
| `compiler/drive_core/link_policy.blood`, in a small function | Blood | 601 ms | 596 ms |
| | Blood, daemon | **467 ms** | **472 ms** |

- **So its 0.2 seconds hold on this machine for the first file,** without the daemon. The second takes about three times as long.
- **The daemon** helps with the second file, and with the first a check takes six times as long. Its own numbers show that it never reused its kept session in this repository.
- **The first time,** with an empty store, takes `blood load --stage-only .` 17.0 s and then `blood check FILE` 80.8.
- **`blood check` for everything** needed more than the 14 GiB of memory that a side may use, so we have no time for it.

## How we measured

- **The program.** [One script](https://github.com/bmarti44/rattled/blob/f2909ed1c8f87df3b00800796f47072e1d11f769/trial/race.py) writes it in both languages, line by line, with the same numbers in it: loops over arrays, structs, enums, generic functions, constants, and calls between functions, files and packages. Its sizes are 1,055, 10,170, 100,549 and 3,608,391 lines without blanks and comments, and Blood's copies have up to 180 more. Blood's own `lint` finds nothing in its copy. We wrote the script, and Blood's authors haven't looked at it.
- **The edits.** An edit of a body changes a number in it, at five places in turns. The script works out what the program has to print after each one. After an added line, a function that only moved has to name its new line when it stops, and on both sides it does.
- **The samples.** The two sides take turns in three rounds, with 50 ms of rest before each edit. Most medians are of 30 edits. In the session's, a file's first edits are apart: 12 or 15 of the 30. At 3.6 million lines Blood's builds after an edit are 5, and 3 for an added line and the constant, and a new process of Rattled's has 9, or 13 for a mistake. From nothing it's 5 builds, or 1 at 3.6 million lines, and always 3 for the session.
- **The commands.** Blood: `blood check` and `blood build --dev`, installed by its own installer at commit `427981f4d5`. Rattled: `rattle build --unproved`, with `--watch` for the session, from the release at commit `5255d2786b`. For our program, `blood check FILE` was slower than `blood check`, with 38.7 to 244 ms after an edit of a body.
- **The daemon.** It was allowed 14 GiB of memory, as our session was. If nothing is said, its limit is 1 GiB. Its own status shows that the commands reached it.
- **The checks in the programs.** Both have their default ones. Both stop at an index that is too large, a sum or a difference that doesn't fit, and a division by zero. A cast that changes the number stops Rattled's program, and Blood's keeps the low bits.
- **The machine.** An AMD EPYC 7763 with 4 processors and 16 GB of memory. Neither side has a network.
- **The log,** with the fastest and slowest sample of each row: [the job](https://github.com/bmarti44/rattled/actions/runs/52357576308).

## What this doesn't show

- **A real program of ours.** Only Blood has one here so far, its own repository. Rattled's own compiler would be the counterpart.
- **A Mac,** and any other system than Linux.
- **Blood's language server,** `blood lsp`. It keeps a process running too, for editors.
- **Another machine.** Times and ratios change with it. [An earlier race](https://github.com/bmarti44/rattled/actions/runs/52336851458) without the daemon ran on a faster one, an EPYC 9V45. From there to here, at 10,000 lines and more, Blood's times grew 1.2 to 1.8 times, those of Rattled's session 1.0 to 2.0 times, and those of its new process 1.7 to 2.0 times. So this machine is the worse one for Rattled's new process, and for the checks of its session. It isn't for the session until the program has run: at 3.6 million lines, that was even a little faster here after an edit of a body or an added line.
