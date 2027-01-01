# Build times beside Blood's

<!-- By the Rattled project. -->

[Blood](https://github.com/anomalyco/blood) is a language that is very fast after an edit. [Its README](https://github.com/anomalyco/blood/blob/427981f4d5a53da52eaa1f70b75170bd23c2de46/README.md) says: "In Blood's own 3.6 million lines, checking a one-line change to a compiler function took about 0.2 seconds." This page has its times beside ours, on the same machine.

## The trial for 0.3

**A disk cache paid off for a local edit in a large program.** At 3.6 million lines, running the program after changing one function took 4.01 s in a new process with the cache and 11.37 s without. Changing a constant read by 100 functions cost more with the cache. At 10,000 lines even the local edit took longer with it. A session that held the program in memory was fastest at the three smaller sizes.

[The same script](https://github.com/bmarti44/rattled/blob/ee4ca31b21bc4716c7426dd181470a7bf780ff4f/trial/race.py) compared Blood 0.0.26 with Rattled 0.3.0-trial.107, [packed from `9c64cf25fc`](https://github.com/bmarti44/rattled/actions/runs/52633255876). Each entry is the median of three job medians. Each job ran both sides on four logical processors under a 14 GiB memory limit on Ubuntu 24.04. The machines were a [Xeon 6975P-C](https://github.com/bmarti44/rattled/actions/runs/52649720598), a [Xeon Platinum 8573C](https://github.com/bmarti44/rattled/actions/runs/52649779911) and an [EPYC 7763](https://github.com/bmarti44/rattled/actions/runs/52649780699). The jobs took up to ten samples per edit in each of three rounds, with a time limit per series. For the largest program each job got six samples for Blood's build and run after a body edit and 30 for `--incremental`.

### From saving the file to running the program

The programs are generated from the same description. Each has to print the number the script calculated for that edit. Rattled uses `--unproved`. Blood runs `blood build --dev` in a new process over its store. Its optional x64 backend here uses a linker. We left it out at the largest size after [an earlier trial](https://github.com/bmarti44/rattled/actions/runs/52624906966) reached the memory limit. A Rattled session either sees the edit itself (`--watch`) or gets a line on standard input (`--incremental`). For a change to a function's body the `--watch` row leaves out the first edit of each file.

| Change | How built | 1,000 lines | 10,000 | 100,000 | 3.6 million |
|---|---|---:|---:|---:|---:|
| One line of a function | Blood | 199.9 ms | 233.5 ms | 726.5 ms | 28.97 s |
|  | Blood, x64 backend | 64.6 ms | 97.3 ms | 431.8 ms | – |
|  | Rattled, new process | 20.0 ms | 54.9 ms | 340.3 ms | 11.37 s |
|  | Rattled, new process with disk cache | 26.8 ms | 68.3 ms | 174.4 ms | 4.01 s |
|  | Rattled, `--watch` | 4.3 ms | 5.4 ms | 6.0 ms | 4.13 s |
|  | Rattled, `--incremental` | 2.4 ms | 3.6 ms | 5.2 ms | 4.04 s |
| Comment added at the top | Blood | 180.8 ms | 339.6 ms | 1.30 s | 51.25 s |
|  | Blood, x64 backend | 49.6 ms | 72.4 ms | 189.6 ms | – |
|  | Rattled, new process | 19.8 ms | 54.8 ms | 343.7 ms | 11.28 s |
|  | Rattled, new process with disk cache | 27.1 ms | 68.7 ms | 172.5 ms | 4.01 s |
|  | Rattled, `--watch` | 5.1 ms | 8.0 ms | 11.3 ms | 4.14 s |
|  | Rattled, `--incremental` | 3.6 ms | 6.6 ms | 9.0 ms | 4.05 s |
| Shared constant | Blood | 287.2 ms | 585.0 ms | 2.71 s | 130.66 s |
|  | Blood, x64 backend | 423.4 ms | 765.8 ms | 3.52 s | – |
|  | Rattled, new process | 20.1 ms | 55.0 ms | 342.8 ms | 11.23 s |
|  | Rattled, new process with disk cache | 38.6 ms | 71.3 ms | 432.9 ms | 12.74 s |
|  | Rattled, `--watch` | 7.0 ms | 32.4 ms | 72.9 ms | 12.85 s |
|  | Rattled, `--incremental` | 5.3 ms | 30.8 ms | 69.5 ms | 12.70 s |
| From scratch | Blood | 361.5 ms | 814.0 ms | 5.21 s | 207.51 s |
|  | Blood, x64 backend | 1.05 s | 1.60 s | 6.37 s | – |
|  | Rattled, new process | 18.4 ms | 53.9 ms | 342.0 ms | 11.43 s |
|  | Rattled, new process with disk cache | 36.0 ms | 70.0 ms | 391.6 ms | 12.84 s |

The new process with `--disk-cache=on` fills its cache on the build from scratch. The constant has 15 readers at the smallest size and 100 at the other sizes.

**Memory explains the jump at the last size.** By default, a session [changes how it builds](../rattle/docs/REFERENCE.md) once it holds a quarter of the machine's memory or a quarter of the container's limit, whichever is smaller. It releases the program and uses a helper for each build. At 3,608,391 lines the session processes themselves peaked at 3.55 to 3.58 GiB and held at most 51 MiB at the ends of the edit series. These figures exclude helpers. The disk cache occupied about 1.3 GiB.

### When there is room in memory

For the largest program, [a second trial](https://github.com/bmarti44/rattled/actions/runs/52669582949) on four logical processors of a Xeon 6973P-C with a 14 GiB limit compared two settings for `rattle build --unproved --incremental`. With the default the session reached its threshold of 3,583 MiB, released the program and used the disk cache. With `--session-memory=11811160064` (11 GiB) it kept the program. In each session we measured memory after each of the three changes in the table and after a fourth series with no change, before trying type errors. With the higher threshold it held 7.1 GiB at those points and its recorded peak was 7.6 GiB. With the default it held at most 36 MiB at those points. All these readings exclude helpers.

| Change | Until built, default | Until built, 11 GiB | Until run, default | Until run, 11 GiB |
|---|---:|---:|---:|---:|
| One line of a function | 3.11 s | 5.4 ms | 3.16 s | 62.4 ms |
| Comment added at the top | 3.08 s | 7.6 ms | 3.13 s | 64.5 ms |
| Shared constant | 10.11 s | 157.2 ms | 10.16 s | 214.3 ms |

[The script](https://github.com/bmarti44/rattled/blob/630cb85db3b427da17e5d97d4dd3e4959c00c10d/trial/memory-pair.py) started four sessions, each starting its first build with the same source text and an empty disk cache for crates. The first and last used the default. Each time in this table is the median of ten edits, five in each of two sessions. When an edit put a value of the wrong type in a function, the median time to report it over ten attempts per setting was 358 ms by default and 4.4 ms with the program in memory.

### A small program on two Macs

In a [trial of the Mac linker](https://github.com/bmarti44/rattled/actions/runs/52672521586), [the test](https://github.com/bmarti44/rattled/blob/39765e2a5f09438ad54d6b8310564a793855cd96/trial/sizes.sh) changed one function three times in each of two sessions. Each time, it waited for `--watch` to report that it had built the program. These are medians from just before writing the edit until that reply, excluding the first build. Signature checks and running the programs came afterwards.

| Setting without proofs | macOS 15 | macOS 26 |
|---|---:|---:|
| Keep the program in memory, `--disk-cache=auto` | 241 ms | 121 ms |
| Keep the program in memory, `--disk-cache=on` | 86 ms | 132 ms |
| Pass each build to a new process, `--session-memory=1` and `--disk-cache=auto` | 457 ms | 585 ms |

All three ways produced 233,072-byte files. Each passed `codesign --verify --strict` and gave the same answer as a fresh build. The settings ran in the order shown. We cleared the disk cache before each setting's first session and left it in place for the second. With six edits each the difference between the first two rows tells us little about which setting to use when there is room for the program.

### Checking the edit

Blood has a separate `check` command. Rattled also writes the executable after a good edit. The second change below puts a value of the wrong type in a function. Both have to refuse it and point to the right line.

| Change | How checked | 1,000 lines | 10,000 | 100,000 | 3.6 million |
|---|---|---:|---:|---:|---:|
| One line of a function | Blood | 23.1 ms | 27.2 ms | 28.6 ms | 92.3 ms |
|  | Rattled, new process | 19.5 ms | 54.3 ms | 338.4 ms | 11.32 s |
|  | Rattled, new process with disk cache | 26.3 ms | 67.7 ms | 172.5 ms | 3.96 s |
|  | Rattled, `--watch` | 3.4 ms | 4.3 ms | 3.6 ms | 4.08 s |
|  | Rattled, `--incremental` | 1.5 ms | 2.5 ms | 2.8 ms | 3.99 s |
| Mistake | Blood | 20.6 ms | 28.6 ms | 38.3 ms | 161.3 ms |
|  | Rattled, new process | 13.2 ms | 37.4 ms | 238.9 ms | 7.81 s |
|  | Rattled, new process with disk cache | 19.1 ms | 46.4 ms | 81.2 ms | 416.1 ms |
|  | Rattled, `--watch` | 3.7 ms | 4.9 ms | 4.0 ms | 515.7 ms |
|  | Rattled, `--incremental` | 0.8 ms | 1.8 ms | 2.2 ms | 427.7 ms |

In [Blood's own repository](https://github.com/anomalyco/blood/tree/5e39bf1df33b6f948a10ad29dc8060682bf0233d), with 4,622,751 lines, Blood checked a body edit in `cli.blood` in 158 ms and in `link_policy.blood` in 117 ms. Building and running its new compiler took 7.87 s and 7.95 s respectively. We didn't time Rattled's own compiler this way.

### A small function with a contract

In a separate program, after a change to `midpoint`, Blood checked the text in 21 ms and built and ran the program with its run-time contract check in 154 ms. In new processes `rattle-run --only midpoint` took 1.33 s to prove the function, and proving and running the whole program took 5.04 s. With an incorrect body Blood stopped when it ran, and Rattled refused the proof. These trials used the earlier launcher. [The trial with the newer launcher](#separate-runs-of-the-first-program) records whether it loaded the earlier proof cache.

### Keeping proofs between edits

In [a trial for 0.3](https://github.com/bmarti44/rattled/actions/runs/52653624052) we changed the body of one function four times after opening each program. We timed the proof step alone, with the compiler and library [packed from `9c64cf25fc`](https://github.com/bmarti44/rattled/commit/9c64cf25fc0b951322bf6d12f5b7c7332d98ebac). Each entry is the median of those four edits on the same x86-64 Linux machine, a Xeon 6975P-C with four processors.

| Lines | Functions | Threads | Fresh process | Library in memory | Records per function |
|---:|---:|---:|---:|---:|---:|
| 91 | 11 | 4 | 1.640 s | 0.635 s | 1.449 s |
| 1,153 | 80 | 4 | 4.138 s | 1.648 s | 2.338 s |
| 11,305 | 737 | 4 | 23.057 s | 8.679 s | 5.736 s |
| 91 | 11 | 1 | 2.711 s | 0.684 s | 2.071 s |
| 1,153 | 80 | 1 | 8.760 s | 2.187 s | 2.945 s |
| 11,305 | 737 | 1 | 59.853 s | 15.168 s | 7.814 s |

Both sessions ran `rattle theorem --incremental`. With `--holds-library` each step ran in a copy of a process that held the library. That was fastest for the two smaller programs. Without it the compiler kept records for unchanged functions and remade those of the edited function. This saved more time on the largest program. The first edit can still cost much more than the median. On 11,305 lines with four threads, the slowest of the four edits with records took 19.078 s. Even the smallest example missed the [goal of 0.2 s](../ROADMAP.md#faster-builds-release-03).

[The comparison](https://github.com/bmarti44/rattled/blob/c52f6ca557d62ec9e7383a37514df5a44bb63e58/trial/forms.py) checked the six sequences of five texts above and 66 more texts, including changes of imports and an empty file at the start. On all 96, each session gave the same answer, diagnostics and theorem bytes as a fresh check, allowing for the names of their working folders. The 23 refusals left no theorem at the output.

#### Separate runs of the first program

In [another trial](https://github.com/bmarti44/rattled/actions/runs/52656989039) we changed a comment at the end of the file that defines `midpoint`. We used the same package with [a newer launcher](https://github.com/bmarti44/rattled/blob/79e765ac1cf3eb3ef458ce07291aaa393409d96e/rattle/rattle-run). Each time below is the median of three edits after the first build, in separate runs of `rattle-run` with `--disk-cache=off` and `--disk-cache=on`.

| Where the cache goes | Prove `midpoint`, off | On | Prove and build the program, off | On |
|---|---:|---:|---:|---:|
| Default in the home folder | 1.15 s | 0.87 s | 4.31 s | 4.19 s |
| Private `XDG_CACHE_HOME` | 1.16 s | 0.88 s | 4.32 s | 4.21 s |

In all 12 repeat runs with the cache on, the launcher reported loading the earlier proof cache. That message comes before the proof step and gives no count of the proofs used. Each program was byte for byte the same as with the cache off and printed the expected numbers. The times end before running the program. Creating the cache directory with mode `700` lets it work even where the parent would have given it group write access. An existing directory with such access still rules out reuse.

### Two compiler crates on GitHub

We asked for `//compiler/resolve:resolve_test` and `//compiler/typeck:typeck_test` with `--checked-by=main`. Both jobs ran both tests on an AMD EPYC 9V45. They used the same published compiler on separate machines. The second job fetched the 32 proof steps eligible for reuse in two files, 454 MB for the logic and library and 66 MB for the compiler. Fetching and unpacking took 21 seconds, included below.

| Job | Waiting for a machine | On the machine | Total |
|---|---:|---:|---:|
| [Make all 32 eligible steps](https://github.com/bmarti44/rattled/actions/runs/52682571209) | 1 min 14 s | 16 min 45 s | 17 min 59 s |
| [Take all 32 eligible steps](https://github.com/bmarti44/rattled/actions/runs/52684974692) | 14 min 10 s | 2 min 49 s | 16 min 59 s |

These trials answer an author. Using the published compiler leaves changes to the compiler itself untested. Full branch runs can take [compiler theorems](#compiler-theorems-on-x86-64) from a separate archive. Releases make them anew.

[Another trial](https://github.com/bmarti44/rattled/actions/runs/52679436684) on four processors of one AMD EPYC 9V74 measured the same targets after an edit. [The script](https://github.com/bmarti44/rattled/blob/40462e555b6d75795e3993004c691cb9bf011404/trial/selective-186.sh) cleared Bazel each time, ran both tests and compared their results and the SHA-256 hashes of 176 files, the theorems included. It made one archive on that machine. Packing took 12.7 seconds and unpacking 13.1, outside these times.

- Making the proofs and keeping them took 1,192 seconds. Building again took 104. All 176 files matched.
- Inserting a comment before the list in `resolve/proofs/Lib.antt` made the compiler prove `resolve` again. It took the theorem of `typeck` from disk. The build took 446 seconds, against 1,131 starting from nothing after the same edit. All 176 files matched again.

## The full run

Compare each job from runner start to finish. Report the wait for a runner separately. For the whole build, follow the longest chain of dependent jobs and count each job's running time once. The historical totals below also show how long the author waited from dispatch, including queues.

| Run | What finished | Elapsed |
|---|---|---:|
| [Large machine with GitHub runners](https://github.com/bmarti44/rattled/actions/runs/52594148863) | `all tests` | 63 min 20 s |
| [Ordinary GitHub machines, 0.3 candidate](https://github.com/bmarti44/rattled/actions/runs/52696929288) | `all tests`, 5,154 tests passed and 5,058 other targets built | 3 h 00 min 43 s |

The 20-minute goal applies to the full run. The release has additional work, including independent builds, native tests, packaging, rechecks and installation. These measurements give no release time.

**Where the x86-64 time goes.** In that ordinary run and [a second full run](https://github.com/bmarti44/rattled/actions/runs/52712225967), each set of 21 numbered jobs used about 55 processor-hours in total. In the second run about 54% went to theorems, 19% to running tests, 10% to verdict checks and 11% to contracts and types. Processor times overlap between machines and cores. Elapsed time falls when the last job finishes sooner. Starting that job earlier can help as much as shortening it.

The first ordinary run spent 14,534 sampled processor-seconds on `core.theorem` and 13,620 on `std.theorem` across parts. Together they account for 28% of the 101,443 seconds sampled in theorem actions. Those counts exclude proofs run inside tests. [Time the individual phases](#where-a-proof-spends-its-time) before deciding which pass to change.

**How much work fits in 20 minutes?** At the measured processor speeds the two sets took 55.2 and 55.4 processor-hours. Even with perfect balance over 21 four-core machines, that takes about 39½ minutes. Twenty minutes holds 28 processor-hours on those 21 machines. The 17-part layout has room for 22 hours 40 minutes of processor time in that window. Measure its total work again, since some crates move from two jobs to one. A compiler change can invalidate all the earlier proofs.

In those 21-part runs, even subtracting the measured time for contracts, typing and theorems, the remaining work in parts 4, 7 and 21 would take at least 43, 38 and 27 minutes respectively on four cores in both runs. Balance the variants and the tests by measured cost. Compare total processor time too, since splitting a group can repeat the builds it needs.

**Time waiting for a runner.** Follow the compiler, the last part and the final result in the two runs above. From each job's creation to its start those three waits added up to 14 min 40 s and 20 min 27 s. In a [repeat during the release checks](https://github.com/bmarti44/rattled/actions/runs/52729479256) on December 30, twelve parts were still queued after 163 minutes. That wait overlaps work in other jobs. Record both the waits and the work before attributing improvements to a cache.

In two later 21-part runs, part 2 checked the whole compiler and was the last numbered job to finish. Other jobs could overlap the intervals shown. These four consecutive intervals add up to the time from dispatch to the final result.

| Elapsed (h:mm:ss) | [ARM64 test repair](https://github.com/bmarti44/rattled/actions/runs/52761602609) | [Inference repair](https://github.com/bmarti44/rattled/actions/runs/52768169404) |
|---|---:|---:|
| Dispatch to creation of part 2 | 0:08:32 | 0:07:40 |
| Part 2 waiting for a runner | 1:04:40 | 1:15:39 |
| Part 2 running | 2:18:23 | 2:25:02 |
| Part 2 finished to final result | 0:09:38 | 0:00:25 |
| **All tests** | **3:41:13** | **3:48:46** |

For the inference repair, the 21 parts reported 52.5 processor-hours in Bazel actions, 28.2 of them in theorem actions. In [part 2](https://github.com/bmarti44/rattled/actions/runs/52768169404/job/163330411153), 21,778 of 27,795 processor-seconds went to theorems.

**Inside part 2.** For the inference repair, the 226 theorem actions used the equivalent of about 91 minutes on four fully occupied cores. The work below accounts for another 28 min 37 s at that rate. Both estimates describe work within the 2 h 25 min 02 s job. The difference includes time when fewer than four cores were busy and steps with no processor measurements.

| Work in part 2 | ARM64 test repair | Inference repair |
|---|---:|---:|
| Checking contracts | 2,843.5 | 2,926.1 |
| Compiling Rust | 1,825.1 | 1,736.7 |
| Checking types | 725.9 | 730.4 |
| Checking the logic | 438.3 | 435.3 |
| Other actions with processor times | 115.7 | 188.5 |
| Checking the compiler verdict, sampled | 615.0 | 852.3 |
| **Total outside theorem actions** | 6,563.5 | 6,869.3 |

We took the processor times for each kind of action from Bazel's report for each job. The totals omitted the compiler verdict, so we added the sampled processor time for that one step. The estimate leaves out the queue, setup, idle time and any other steps without processor times. For the inference repair, 20 minutes on four cores would allow 4,800 processor-seconds for the entire job. Checks of contracts and the Rust build alone took 4,663.

The profile for the inference repair shows at least one theorem command running for **1 h 44 min 41 s** of part 2's 2 h 25 min 02 s. That counts all 226 commands, counting simultaneous work once. A command can use fewer than four cores. This explains why the elapsed time with a theorem running exceeds the 91 minutes at full utilization.

Bazel’s system CPU counter averaged **3.69 busy cores out of four** over 6,281 one-second samples during those commands. Those figures include other processes on the runner. Multiplying the unused capacity by the time sampled gives about 1,922 idle core-seconds, equivalent to eight minutes on four cores. That calculation covers only the observed intervals with at least one theorem command running. It does not predict how long a different schedule would take.

| Most expensive theorem commands in part 2 | Sampled processor-seconds | Seconds running | Seconds waiting for resources in Bazel |
|---|---:|---:|---:|
| `simplify` | 2,217.2 | 611.85 | 4.76 |
| `proof_terms` | 2,121.0 | 596.28 | 0.96 |
| `resolve` | 1,683.5 | 459.32 | 1.64 |

These three accounted for about 28% of all theorem processor time. [Read the profile](#where-a-proof-spends-its-time) to find the largest costs after an edit.

**Selected compiler proofs.** In [a cold trial](https://github.com/bmarti44/rattled/actions/runs/52720686028), 204 proof files common to parts 2 and 12 agreed byte for byte. Ranking by sampled processor time per compressed byte selected 80 of 212 compiler theorems in 1.25 GB. They accounted for 17,818 of 18,743 processor-seconds in the sample. The [runs with that selection](#compiler-theorems-on-x86-64) finished 102 min 41 s sooner in part 2 and 39 min 06 s sooner in part 12. Part 2 used different processor models, so the comparison includes their speed difference. The release repeats the proofs from scratch.

### Running seven parts as three

We [grouped the targets of seven jobs](https://github.com/bmarti44/rattled/actions/runs/52770125125) from the [ordinary 21-part run](https://github.com/bmarti44/rattled/actions/runs/52696929288) into three. Each job used the original compiler, four processors and fresh proofs. The trials ran all the tests in the original jobs with test caching off. They used different processor models. For part 16, the table uses [the trial with grouping alone](https://github.com/bmarti44/rattled/actions/runs/52781497471).

| Old parts | New part | Bazel action processor-seconds before | After | Longest old part | New elapsed | Tests | File hashes |
|---|---:|---:|---:|---:|---:|---:|---:|
| 14–16 | 14 | 11,223 | 6,038 | 22.4 min | 33.4 min | 1,471 | 1,607 |
| 17–18 | 15 | 14,537 | 9,996 | 40.2 min | 47.2 min | 996 | 1,299 |
| 19–20 | 16 | 13,377 | 8,201 | 38.4 min | 40.2 min | 955 | 1,859 |

All 5,999 target results matched. We combined the file lists of the old jobs in each group and compared them with the new job. All 4,765 entries matched, counting files separately in each new job. Bazel reported 4.14 fewer processor-hours across the actions (38%). The theorem actions alone went from 17,490 to 8,071 processor-seconds. Each new job took longer than the longest of the jobs it replaced. Finishing the whole run earlier depends on what can start sooner with four fewer jobs. Part 14 used up to 25.9 GiB of memory including swap. The large-values test in old part 16 already needed swap.

[A separate build of part 16](https://github.com/bmarti44/rattled/actions/runs/52770125125/job/163332496808) also checked program variants together. It matched the same results and hashes and took 33.8 minutes and 6,690 processor-seconds. Bazel took another 24 minutes 51 seconds to rebuild 602 executables independently. That time excludes setup and the byte comparison. The two builds ran on different processors.

## Sharing the library between test jobs

[Three machines](https://github.com/bmarti44/rattled/actions/runs/52688613977) tried the same compiler. The first, a Xeon Platinum 8573C, took 746 s to build the library and 8 s to pack 38 steps into 631 MB. Each of the other two first took the library, then proved it again. [The script](https://github.com/bmarti44/rattled/blob/bd621283bc997c4099e74e44d25fbecdab4532d8/trial/one-library-190.sh) cleared Bazel before each build and ran all the named tests both times. The times below leave out the download and about six seconds to unpack on each machine.

| Tests | Processor | With the library | From scratch | Files compared |
|---|---|---:|---:|---:|
| `resolve`, `typeck`, `library_held`, `cat` | EPYC 7763 | 942 s | 1,602 s | 183 |
| Group 9 of 18 of `variants_test` | Xeon 6975P-C | 359 s | 823 s | 94 |

The results of the tests and the hashes of the files, including theorems, agreed. Waiting for the first machine would have cost more than either saving. Instead an ordinary branch run could use an earlier copy while part 4 checked the library afresh. It still does if its parts [hand each other nothing](WORKING.md#fast). [Two jobs in parallel](https://github.com/bmarti44/rattled/actions/runs/52697341791) tried the second row that way. All 23 steps taken matched the fresh ones on both the input key and the hash of the archive. The 94 files agreed again. Those jobs had different processors. The archive omits the standard-library crates' individual `.oantt` files. A [four-job trial](https://github.com/bmarti44/rattled/actions/runs/52705046663) compared all 23 steps that two compiler tests reused with a fresh build. The other two jobs ran `names_test` and part of `variants_test`. Both tests needed those files and made them from scratch, as they do in the full suite.

## Moving a proof job to another machine

A second run often gets an empty machine. We tried two ways to repeat the job that checks the compiler for macOS with plain loads. Each used four processors on x86-64 Linux. Each ran all 34 tests, built another 12 targets and compared the results and the SHA-256 of 716 files, including the theorems. They all agreed.

| Files sent to the next machine | First job, including upload | Compressed size | Download alone | Second job, including download and comparison |
|---|---:|---:|---:|---:|
| [Proof steps](https://github.com/bmarti44/rattled/actions/runs/52700139609) | 73 min 08 s | 3.44 GB | 42 s | 15 min 56 s |
| [Bazel's disk cache](https://github.com/bmarti44/rattled/actions/runs/52705867307) | 51 min 31 s | 9.32 GB | 453 s | 14 min 15 s |

The first pair went from a Xeon Platinum 8573C to an EPYC 7763. The second went from a Xeon 6975P-C to a Xeon Platinum 8370C. The times include the rest of each job, excluding the queue. The machines differ too much for the gap between the rows to say which would run faster on the same machine.

The smaller archive had 296 steps. In that trial the second machine repeated 25 of them, matched them to the earlier proofs and took the other 271. The rule in Tests now sets aside a tenth rounded up, which would be 30 of those 296. In the second pair Bazel reported 590 hits. We ran the tests twice on the second machine of that pair, first fetching only the outputs Bazel needed, then fetching all the outputs for comparison. We use the smaller kind of archive in [Tests](../.github/workflows/tests.yml). Each step has its own key, so the job can set aside a sample to prove again and always check the logic and run the verdict steps.

**A tenth set aside.** Four more pairs tried the sampling rule. Each used the same compiler (`e7af68bd0973`) and AnTT (`6c48a5b4403a`) on four processors of x86-64 Linux. We named the first job's archive in the second job to measure a hit. These times include packing or restoring the proofs and exclude the queue and the build of the compiler. The jobs with ordered loads predate the addition of `verified_verdict_test` to those two suites.

| ARM64 target | Loads | First machine | Archive | Second machine | Steps taken | Proved again | Tests rerun | Files compared |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Linux | plain | [49 min 57 s](https://github.com/bmarti44/rattled/actions/runs/52716772299/job/163152334624) | 3.57 GB | [19 min 59 s](https://github.com/bmarti44/rattled/actions/runs/52729303602/job/163194484535) | 289 | 33 | 47 | 791 |
| macOS | plain | [77 min 36 s](https://github.com/bmarti44/rattled/actions/runs/52716772299/job/163152335392) | 3.44 GB | [15 min 59 s](https://github.com/bmarti44/rattled/actions/runs/52729303602/job/163194484926) | 266 | 30 | 34 | 716 |
| Linux | ordered | [28 min 27 s](https://github.com/bmarti44/rattled/actions/runs/52723572103/job/163175152197) | 1.76 GB | [10 min 10 s](https://github.com/bmarti44/rattled/actions/runs/52723572103/job/163194439420) | 195 | 22 | 12 | 493 |
| macOS | ordered | [35 min 29 s](https://github.com/bmarti44/rattled/actions/runs/52723572103/job/163175151846) | 1.73 GB | [14 min 02 s](https://github.com/bmarti44/rattled/actions/runs/52723572103/job/163194439516) | 184 | 21 | 1 | 467 |

All target results and file hashes agreed, including the theorems. Each second job also tried a wrong hash in a separate comparison. All four refused it and wrote the notice to stop reuse. Restoring the proofs took 24 to 147 seconds. The two machines in each row had the same model of processor except for macOS with plain loads, which went from an EPYC 7763 to an EPYC 9V45. These trials tell us how long each job took once. They don't set a bound on a full run.

**After an edit.** On a single machine we inserted a comment before the list in `resolve/proofs/Lib.antt`. We cleared Bazel between passes. The times here are for the test command, excluding packing and transfer. Each row used one machine for both passes. Again the statuses and the 716 files agreed.

| What the same machine had after the edit | With earlier results | From scratch |
|---|---:|---:|
| [Proof steps](https://github.com/bmarti44/rattled/actions/runs/52691212796), 255 taken, 41 made, 40 compared with earlier copies | 15 min 23 s | 46 min 40 s |
| [Bazel's disk cache](https://github.com/bmarti44/rattled/actions/runs/52692050120), 589 hits | 9 min 55 s | 68 min 45 s |

These are times for one job, with the same compiler. A change to the compiler leaves no hits in the proof archive. Release jobs and independent rechecks still build from scratch.

## Compiler theorems on x86-64

The [full test](WORKING.md#fast) can save one archive from part 2, which proves the whole compiler. Four parts can take its theorems on an ordinary branch whose parts [hand each other nothing](WORKING.md#fast). Each job still runs all its tests. Each step is keyed on the compiler, command and inputs, so changing the compiler itself costs a fresh run.

We [made two parts from scratch](https://github.com/bmarti44/rattled/actions/runs/52720686028) and sent their results to other runners. The larger archives were separate for each part and included contracts and types. The smaller one held only selected compiler theorems from part 2. The times below cover running the part and restoring its archive, where applicable. They exclude the queue, compiler setup, upload and final comparisons. Theorem CPU counts only Bazel's theorem actions.

| Part | Archive | Time | Theorem CPU | Steps taken | Fresh matches |
|---|---|---:|---:|---:|---:|
| 2 | None | 155 min 01 s | 6.00 h | 0 | — |
| 2 | [5.99 GB](https://github.com/bmarti44/rattled/actions/runs/52745819668/job/163250164145) | 49 min 31 s | 0.73 h | 408 | 46 |
| 2 | [1.25 GB](https://github.com/bmarti44/rattled/actions/runs/52751161346/job/163275236877) | 52 min 20 s | 0.99 h | 72 | 8 |
| 12 | None | 105 min 10 s | 3.55 h | 0 | — |
| 12 | [4.68 GB](https://github.com/bmarti44/rattled/actions/runs/52745819668/job/163250163732) | 57 min 29 s | 0.92 h | 1,867 | 208 |
| 12 | [1.25 GB](https://github.com/bmarti44/rattled/actions/runs/52751161346/job/163275236831) | 66 min 04 s | 1.52 h | 39 | 4 |

Every test result and file hash agreed, with 1,529 files in part 2 and 4,295 in part 12. The comparisons also rejected an altered sample hash. Part 2 ran on three different AMD EPYC models, so its times include differences between processors. All three machines for part 12 had the same Xeon 6975P-C. Sharing the 1.25 GB archive cost that part 8 min 35 s over its own archive and saved 39 min 06 s over a fresh run.

## What costs the most in a full run

The last job of a [full run](WORKING.md#fast) ranks everything that ran, over all its jobs, by processor time. The run's page shows the 30 costliest steps, tests and programs with the cost of making each once and how often it was made. Below them it shows what stays unexplained, and what each job's processors did while they weren't busy. Pick the next thing to make faster from there.

| Column or line | What it says |
|---|---|
| Processor minutes | A step that keeps three processors busy for a minute costs three. |
| Made | How often it ran, over all jobs and for all targets. A step for ARM64 or macOS has the same name as the one for x86-64. Only another making for the same target is work that jobs could hand each other. |
| Idle while a step waited | Something could have run, but other steps held the memory or the processors that it asks for. |
| Unexplained | What the kernel says that the processors did, less all that the table names. |

`measure.py` keeps a ledger for each command that it runs, `costs-NAME.json.gz`. It looks at all processes every 2 seconds and gives what each used to its step, test or program. A Bazel that a test starts counts for that test, which Bazel's own figures leave out. When a process ends, Linux adds its whole time to its parent's, so what it used after the last look counts too. If several children of one process end between two looks, their last seconds are split by what each used just before. The ledger says in the job's log what it cost itself.

To get all of it as `costs.json`, for a comparison with another run, or to rank a run whose last job didn't get that far, run

```sh
gh run download RUN --dir costs --pattern 'part-[0-9]*' --pattern 'arm64-*' --pattern macos-std --pattern 'costs-*'
gh api --paginate "repos/bmarti44/rattled/actions/runs/RUN/jobs?per_page=100" --jq '.jobs[]' > jobs.jsonl
python3 tools/ci/costs.py costs jobs.jsonl
```

Without the artifact `costs-all-tests` the report is incomplete, and its total can't be compared with another run's. The upload may have failed, or the workflow is older than it. What `.github/workflows/tests.yml` says at the run's commit tells which. Before that artifact, the last job's measurements are missing or in `part-rest`, and those of a large machine's first tests are in `first`. The command leaves out both.

A run from before there were ledgers has Bazel's own figure for each kind of step. The report splits it between the steps by the samples in `proofs-PART.json.gz` and by how long each ran. Bazel used to name only the 20 kinds with the most steps, so for the others only the samples count there. We tried this on [a run](https://github.com/bmarti44/rattled/actions/runs/52930074350) of 22 such jobs. The table came to Bazel's 224,231 processor seconds for the kinds that Bazel named, and 4.7% of what the processors did stayed unexplained.

### What all proofs of a run cost inside

`./dev test --proof-times=on` starts a full run whose x86-64 parts ask each proof step where its time went. The last job adds that up over all of them, by family of declarations and phase. So the page names a target that no single theorem shows, such as what the kernel spends on `needs.lemma` in the whole run.

| How it is known | What it is |
|---|---|
| Measured | How long AnTT's workers elaborated a family, and how long they prepared its terms for the kernel and checked them. AnTT doesn't split these two. |
| Split by steps | A family's measured elaboration, by the steps that AnTT counted in each phase. A step of one phase can take longer than one of another. |
| A difference | What `prove` took beyond AnTT's check, which is mostly generating the proofs, and the time in which workers waited. |

A worker's time is by the clock and includes waits for a processor. Contracts, verdicts, typing and logic have no families, so each kind has a row of its own. The jobs for ARM64 and macOS don't ask, nor do the builds that tests start. The option is part of a step's key, so such a run takes no proof from an ordinary one and keeps its own archives. Each part keeps the rows as `times-NAME.log.gz`. To rank the theorems of one part, run `gzip -dc times-part-2.log.gz | python3 tools/ci/proof_ranking.py`.

### Asking AnTT both ways

A kept answer of AnTT's would save a check whose question hasn't changed. None is kept so far. First, full runs have to show that the bytes of a question, which would give an answer its name, ask the same as the project that the compiler hands over. `./dev test --both-ways=0` starts such a run, from a commit of its own: `git switch -c trial/both-ways && git commit --allow-empty -m "Ask AnTT both ways"`. If its commit got into `main`, [the merge command](../tools/dev/merge.py) would take the run for a red one of all tests. Each proof step asks AnTT as usual and then by the bytes, and is red if the two answers or any of their files differ. Half of the questions go by the bytes first, and `--both-ways=1` swaps the halves. For a few targets, use `./dev test --define=both_ways=0 --define=checked=off //library/core:core`. Such a trial takes no proof from earlier ones and keeps none for later ones.

In such a run the 17 numbered jobs only build, while `macos-std` and the four ARM64 jobs still run the tests that they name. Its last job is `both ways`. Such a run counts only in its first attempt. If you start any of its jobs again, the last job is red, since the new attempt can't know what the first one found. So start a new run, also after GitHub has lost a machine. Each job says how many of its steps went both ways, what that took, and what the process held before and after each way. If the two ways differ, the last words of its log name the step and what differs, and so does a note on the run's page. Both outputs of the first few such steps are in the artifact `differs-PART`. A job is also red if a step wasn't compared that had to be, and the last one if a target has no result from its part. [tools/ci/both_ways.py](../tools/ci/both_ways.py) names the few steps that needn't: of the two parts that prove a shared crate, only one asks both ways, and the last job compares their files. Both write all [module files](#how-much-does-a-theorem-step-save-without-module-files), since a step compares those too.

The last job also compares the answers of all jobs. If two steps asked the same question, both have to keep the same of AnTT's answer, or the run is red. It says how many questions were asked in more than one job. If those are few, this shows little. It also names steps that asked another question in another job of the same target, and in which fields. Those are no fault, but a kept answer would be of no use to them.

If two jobs got different answers, their machines are gone by then. The last job can name both steps and the part of the answer, but it can't keep the outputs. If a job handed the step to others, its files are in the artifact `steps-PART` or `given-TARGET-LOADS`, which such a run keeps for 14 days. For any other step, build both targets again.

The artifact `both-PART` has more for each question: a sum of each of its fields, and one in which only those checked files of the logic count that AnTT opened. By the first you can see why a question is new after a change. By the second you can see which questions differ only in parts of the logic that AnTT didn't open. Don't make that sum a key. It says nothing about a module that AnTT looked for and didn't find, or about a file that another version of AnTT would open.

## Where a proof spends its time

Start with the files that a test job already keeps. Use the profile and processor samples from **the same job and part**. From the repository root, with the two downloaded files in the current directory, run

```sh
python3 tools/ci/theorem_times.py profile-2.gz --proofs proofs-2.json.gz
```

The report ranks theorem commands by sampled processor time. Without `--proofs` it ranks by elapsed command time. Each action includes the time waiting for Bazel resources, running the command and handling its files. A zero in the wait column means the profile recorded no such wait. The reader counts an action only if it can match a single subprocess on the same thread inside that action. A short command can fall between samples. An incomplete profile can omit entire actions. An archive lookup can run a command too, so check which proofs were taken before comparing fresh work.

If Bazel’s system CPU counter covers the commands at one-second intervals, the report estimates how many cores were busy while those commands ran. It treats each timestamp as the start of a second and includes that sample if the midpoint falls inside any matched command. Each sample counts once. The counter includes Bazel and other processes in the environment it measures. Use the per-command CPU samples to rank individual commands.

Run a named test on a commit with timing support. Use `--define=checked=off` for fresh proofs. A trial that keeps timed proofs uses separate archives so they do not displace ordinary proofs. Read the log from the root of the checkout, replacing `RUN` with the run number.

```sh
./dev test --define=proof_times=on --define=checked=off //compiler/resolve:resolve_test
gh run view RUN --log | python3 tools/ci/proof_times.py
gh run view RUN --log | python3 tools/ci/proof_ranking.py --crate resolve
```

The second reader has one ranking for each theorem: the phases of the command by the clock, and inside AnTT's check the families by phase. It says of each row whether that was measured or [split by steps](#what-all-proofs-of-a-run-cost-inside). `--total` adds up all steps in the log.

On a Linux checkout with a timing-capable `build/rattle`, run the following in `rattle/`. This builds prerequisites and the proofs of `resolve` with and without its tests. Both variants can appear as `resolve`.

```sh
bazelisk build --define=proof_times=on --define=checked=off --output_groups=own_proofs //compiler/resolve 2>proof.log
python3 ../tools/ci/proof_times.py <proof.log
```

Timing is off by default. The option sets `RATTLED_PROOF_TIMES=1` for proof actions. In the usual contracts, theorem and verdict commands the compiler writes completed intervals in microseconds to standard error. It reports crate names and short forms of module and declaration names. Keep that in mind before sharing a log. A refused step may report only the phases it finished. Each `.prove` interval ends when the prover returns, before the caller formats errors. The separate typing action has no Rattle intervals. A repeated Bazel action can come from cache, including its old log. Use a fresh output base for each measurement.

- In contracts and theorems, `.assemble` includes collecting constants, `.files` reads local specs or proofs and records inputs, `.read` brings in earlier contracts, and `.merge` combines their input lists. A theorem with a held library can check the saved inputs during `.read`.

- `theorem.tests` looks for test code. `theorem.check` checks the program. `theorem.typed` prepares typed bodies again for the proof. `theorem.prove` includes AnTT. The reader sums elapsed times across actions and shows the slowest crate in each phase. Actions can run together. Use the job clock for the time you waited.
- AnTT reports up to eight slow modules and eight slow declarations per completed proof check. The reader shows the ten slowest reported entries of each kind and the fraction of declarations reused. The timer stops before ranking and writing this report. The enclosing compiler phase includes that overhead. The first check of a held library excludes preload. The separate load to describe axioms has no AnTT row. The counts include reports from abandoned attempts and modules it opened but did not need. Loading a reused declaration can take both elaboration and kernel time. Worker times overlap and a module includes its declarations. On reuse, the first declaration of a group can carry the time to load the whole group. Do not add these times to the compiler's or read them as CPU time.
- Compare changes on the same machine with the same inputs. Check the results and hashes alongside the times.

#### Include short declarations

The slowest eight declarations can miss work that repeats thousands of times. From `rattle/`, use the same log to rank groups of declarations by their combined time on the workers.

```sh
python3 ../tools/ci/proof_families.py <proof.log
python3 ../tools/ci/proof_families.py --crate resolve --steps <proof.log
python3 ../tools/ci/proof_families.py --total <proof.log
```

The compiler writes a group report when a timed check includes generated obligations and reports at least one declaration. A module loaded from a checked file can supply obligations without reporting any individual declarations. Its historical counts stay out of the totals. The names of modules and declarations suggest what each group does. The groups do not affect which proofs the compiler checks. A dash in place of a crate name means several crates contributed obligations. Checks of the same crate stay separate unless you ask for `--total`, which counts every occurrence. Use the printed label for `--crate`. The compiler shortens names to 160 characters and replaces unusual characters with `?`, so a label may match several crates. Repeat the option to select several labels.

The first report includes work on reused declarations. `Kernel` includes preparing terms for checking. The last two columns give the time in declarations shorter than 10 ms and the time of the slowest single declaration. Worker times overlap. For command duration use the Bazel profile above. With `--steps`, the order stays the same, but the counts cover only fresh declarations. The reader checks for missing boundaries, overlapping headers and inconsistent totals. It cannot detect a missing whole report or distinguish fragments with the same process ID and totals. Compare the check count and reuse figures with `proof_times.py` and the expected targets.

### What the first four theorems cost

[The first trial](https://github.com/bmarti44/rattled/actions/runs/52765203935) ran with four processors and `--define=checked=off`. The build with timings took 21 min 42 s. The next build, without timings, took 20 min 56 s. All 424 recorded file hashes agreed. The second build could share earlier work outside the timed actions. One pair of runs cannot isolate the cost of timing.

| Crate | Prepare typed bodies | Prove | Of that, AnTT | Elaboration on workers | Kernel on workers |
|---|---:|---:|---:|---:|---:|
| `simplify` | 0.26 s | 391.36 s | 320.33 s | 741.55 s | 238.63 s |
| `resolve` | 0.49 s | 295.26 s | 245.11 s | 543.55 s | 222.27 s |
| `core` | 0.25 s | 185.83 s | 153.12 s | 240.31 s | 175.32 s |
| `std` | 0.25 s | 183.53 s | 148.48 s | 240.61 s | 149.87 s |

For these four theorems, AnTT took 867 of the 1,056 seconds summed over `theorem.prove`. Preparing typed bodies again took 1.25 seconds in all. Elaboration accounted for 69% of the two worker columns. These workers ran together. In `simplify`, the slowest reported declaration was [`values-known-product-overflow_sub-zeros`](../rattle/compiler/backend/codegen/optimizing/passes/simplify/proofs/Answers/Values/Known/Product.antt). Elaboration took 9.77 seconds and kernel admission about one millisecond.

### Which part of checking takes the time?

[A trace of four crates](https://github.com/bmarti44/rattled/actions/runs/52794852098) counted 997,948 declarations, including work on modules opened but unused. Of the time reported by AnTT workers in the two columns below, 71.5% went to elaboration. This includes finding proofs. The other column includes preparing terms for the kernel and passing them to it, so the kernel itself takes only part of that time.

| Crate | Declarations | Elaboration on workers | Preparing and checking terms on workers | Elaboration share |
|---|---:|---:|---:|---:|
| `simplify` | 306,997 | 1,212.71 s | 343.58 s | 77.9% |
| `resolve` | 216,150 | 911.41 s | 321.66 s | 73.9% |
| `core` | 267,670 | 373.49 s | 261.29 s | 58.8% |
| `std` | 207,131 | 360.43 s | 210.97 s | 63.1% |

In the original proof of `values-known-product-overflow_sub-zeros`, the first two alternatives took 6.73 s and 7.82 s and failed. The third, `search bounds`, took 9.38 ms and supplied the proof. The [edited proof](../rattle/compiler/backend/codegen/optimizing/passes/simplify/proofs/Answers/Values/Known/Product.antt) calls `search bounds` directly.

We repeated the build on the same machine with tracing off. The compiler and all 24 named output hashes agreed. Bazel reported 74 cache hits in the repeat. The profiles show that each of the four theorem commands actually ran both times. Their worker times overlap, and this comparison does not measure a speedup from changing any proofs.

[A separate run on the same four crates](https://github.com/bmarti44/rattled/actions/runs/52809036815) timed the work of admitting terms. The workers spent 3,044 s in elaboration and 1,215 s preparing and checking terms. They reused none of the 997,948 declarations. A second timer followed 2,176,167 parts of declarations through the checker. It covered a slightly different interval, so do not add it to the worker times.

| Work on those parts | Summed time |
|---|---:|
| Decode terms on the host | 106 s |
| Write terms for the judge | 41 s |
| Load finished entries in the judge | 96 s |
| Run tasks in the judge, including setup and retries | 887 s |
| Other work and exchanges | 88 s |

Of the 887 s in tasks, 696 s went to entries called `holder`. These can include checking a statement and checking its body. The measurement does not separate the two. The build took 34 min 36 s with the timers and 33 min 44 s without them in another output directory. Profiles show both the theorem and test theorem commands ran for each crate in each build. The compiler and all 24 recorded files matched by hash. The tests for refusing invalid records and axioms passed with tracing off.

### Where the work falls across nine crates

[On four Linux processors](https://github.com/bmarti44/rattled/actions/runs/52811414133) we grouped declarations by module and name. The workers counted 1,653,588 declarations and reused none. They spent 3,306 s in elaboration and 1,558 s preparing and checking terms. The times overlap across workers.

| Group | Elaboration | Preparing and checking terms | Both |
|---|---:|---:|---:|
| Generated `needs` | 1,225 s | 1,152 s | 2,378 s |
| Generated `answers` | 1,064 s | 71 s | 1,135 s |
| `proofs` | 675 s | 86 s | 761 s |
| Other modules | 342 s | 248 s | 590 s |

The `needs` modules accounted for 49% of the combined time. Within that row, names ending in `-lemma` took 1,091 s, including 620 s preparing and checking terms. The biggest cost depends on the crate. In `proof_terms`, 650 of 835 worker seconds went to `needs`. In `x64_backend`, 348 of 437 went to generated answers. In `simplify`, those two groups took 397 s and 350 s respectively.

Here are the largest groups for the three most expensive targets from [part 2](https://github.com/bmarti44/rattled/actions/runs/52768169404/job/163330411153). The table uses worker time from the nine-crate trial, which ran before the direct answers below. The compiler generates `answers`. The crate supplies `proofs`. Each `needs.lemma` combines results for one function.

| Crate | Largest group | Second | Third |
|---|---|---|---|
| `simplify` | `answers` 350 s | `needs.lemma` 197 s | `proofs` 169 s |
| `proof_terms` | `needs.lemma` 251 s | `needs.callee` 140 s | `needs.cuts` 102 s |
| `resolve` | `proofs` 220 s | `needs.lemma` 157 s | `answers` 96 s |

The build took 39 min 11 s with tracing and 37 min 30 s without it. Each build used its own Bazel output directory. The profiles show that all nine theorem commands ran in each build. The compiler and all 54 output hashes matched. These runs used the same proof sources.

### Where a single worker spends time on `types`

On a Mac with an M1 and 16 GiB, we ran the [`types` proofs](https://github.com/bmarti44/rattled/tree/6528550c5361a4780b53f854d0d0c274720cdc03/rattle/compiler/types) with `theorem --trial --threads 1`, all 178 proof files and an empty cache. The command stops before writing the final theorem. Extra timers in the compiler's interface to AnTT measured the project and each batch of definitions. These local timers are separate from the usual CI report. The checker worked through all 106,402 declarations afresh.

| Part of the command | Elapsed |
|---|---:|
| Generating proofs | 251.98 s |
| Elaborating declarations in AnTT | 83.13 s |
| Preparing and checking terms in AnTT | 40.18 s |
| Rest of the AnTT check | 76.76 s |
| Other work in the process | 38.82 s |
| Whole command | 490.88 s |

The 78 batches of generated definitions were active for only 5.99 s of the 251.98 s. We measured their combined duration by counting overlaps once. Another 236.52 s passed between batches. That makes the work between batches the first place to look. The 40.18 s include preparing inputs for the kernel as well as running it.

Use this breakdown to choose what to measure next. Extra timing changed the compiler library and the digests of 1,854 of 6,230 inputs and all 1,080 module files compared with an earlier run. Both runs agreed on declaration counts and work counters by group. The runs cannot establish a speedup.

### Trying two direct proofs locally

On Apple Silicon we checked the four `values-known-product` answers in `simplify` with one worker. We ran the edited answers, the originals twice, then the edited answers again. Each trial used the same 864 prerequisite files and checked 564 declarations afresh. Only the Product file differed among the five compiled proof modules. Replacing either answer with a value of type `Unit` produced an error at that answer.

| Bound | Original elaboration steps | Edited elaboration steps | Original kernel steps | Edited kernel steps |
|---|---:|---:|---:|---:|
| Subtraction | 9,513,821 | 9,239 | 261 | 261 |
| Multiplication | 4,551,461 | 640 | 692 | 230 |

The multiplication answer uses the bound on the product of the upper endpoints. Monotonicity gives the bound on the lower endpoints. The median AnTT check took 13.88 s with the originals and 6.93 s with both edits. The median for the whole command went from 94 s to 118 s. A second series with the ordinary checker and tracing off ran in the opposite order and took 115 s and 85 s respectively. Other jobs were running during both series. The steps show a reduction in proof work. The elapsed times give no reliable estimate of the change in CI.

### Where a later tactic supplied the answer

In [a second trace](https://github.com/bmarti44/rattled/actions/runs/52809047797) we matched the alternatives at all 685 uses of the same five-tactic list in the [resolver's answers](https://github.com/bmarti44/rattled/tree/677bc4d2dabbc199a571303102ed4eb9e05ebc5d/rattle/compiler/resolve/proofs/Answers). We matched each attempt to its declaration and byte range. At 411 sites the first choice failed. Most of the time lost on earlier choices came from the 172 sites where the fourth choice worked.

| First tactic to succeed | Sites | Time in earlier attempts |
|---|---:|---:|
| `grind_qf` | 274 | 0 s |
| `grind usual` | 227 | 6.44 s |
| `search bounds` | 8 | 4.24 s |
| `grind (usual, common_steps)` | 172 | 139.65 s |
| `grind (usual, elements)` | 4 | 19.23 s |

At 188 sites the earlier choices took over a quarter of a second per site. Together they accounted for 164.45 s of the 169.55 s spent on failed attempts in these lists. Those intervals overlap across workers.

Both `resolve` and `simplify` reported zero reused declarations during the trace. We rebuilt in a separate Bazel output directory on the same machine with tracing off. Bazel reused seven actions in each build. Its profiles show a fresh process for each theorem in each build. The compiler, 5,308 files for the backend logic and 12 outputs for the two crates matched by hash. Both builds used the original proofs.

### Giving the successful answers directly

For the resolver we [replaced 188 tactic lists](https://github.com/bmarti44/rattled/commit/adca90c24fc53f4c8aa702f5d19fce35754ab88b) with the answers that had worked at those sites. Two sites belonged to one declaration. We checked all 257 proof files on an Apple M1 with 16 GiB and three workers, in both orders. Each traced trial started with an empty cache and the same 6,051 dependency files. AnTT checked 217,166 declarations afresh each time.

| Run order | Proofs | Elapsed | Processor time | Peak memory |
|---|---|---:|---:|---:|
| First pair, first | Original | 1,142 s | 1,946 s | 3,179 MiB |
| First pair, second | Edited | 736 s | 1,670 s | 3,518 MiB |
| Second pair, first | Edited | 780 s | 1,673 s | 2,783 MiB |
| Second pair, second | Original | 949 s | 1,665 s | 3,671 MiB |

The 187 declarations took 242,078,863 elaboration steps before the edit and 31,324,814 after it in both pairs. Kernel steps rose from 677,168 to 680,059. Only the 60 changed modules differed among the 117 compiled proof modules we compared. In a separate check, replacing the answer for the variants of `mark_default` with a hole gave one error at that hole.

Elapsed time fell in both pairs. Other builds ran alongside these checks and the checker sometimes reported too little free memory to use all three workers. Processor time and peak memory moved in different directions between pairs. The local `--trial` command stops before writing the theorem.

We also tried [seven library answers](https://github.com/bmarti44/rattled/commit/2a806c026ad4b39a9990f097d856e9f85dd28c6f) on the same Mac with one worker. The selection covered three functions, including the loops that convert byte slices to lower and upper case. It kept all 72 required obligations. Both runs checked 93,920 declarations afresh. Compared with [the first direct answers](https://github.com/bmarti44/rattled/blob/39a2c490669774baf7a179410f4efb780ef5367e/rattle/library/std/proofs/Text/ByRules.antt), using the length of the remaining slice explicitly reduced elaboration of the two loop proofs from 1,973,755 steps to 4,266 and from 1.439 s to 0.002 s. The other five answers took the same number of steps. Under different loads the whole commands took 222 s with the first answers and 301 s with the shorter ones. Replacing the lower case loop proof with a value of type `Unit` caused one error at that answer.

### How much did direct answers save on Linux?

This separate benchmark built the proofs of three crates and their tests, six theorem actions in all. With prerequisites, it took 24 min 45 s before the edits and 23 min 39 s after them. The [full runs above](#the-full-run) predate the edits. We have yet to measure their effect on a full run.

[Two builds on one Xeon Platinum 8573C](https://github.com/bmarti44/rattled/actions/runs/52836499962) used the same four processors and the same compiler. We ran the [edited proofs](https://github.com/bmarti44/rattled/commit/8e1605049837f87a47af3bd532b607f7cf37d32e) first, then restored the 71 changed proof files from [the earlier commit](https://github.com/bmarti44/rattled/commit/6528550c5361a4780b53f854d0d0c274720cdc03). Each build had a new Bazel output directory. The [script](https://github.com/bmarti44/rattled/blob/ecd46186e34c0f0f8ccb1cf205317bdbe2223bcd/trial/job.sh) asked for `own_proofs` with `--define=checked=off --define=proof_times=off`. The Bazel profiles show a fresh subprocess for each theorem, including the three test theorems that wrote empty markers.

| Time on the same machine | Earlier proofs | Edited proofs |
|---|---:|---:|
| `resolve` theorem | 407.30 s | 347.30 s |
| `simplify` theorem | 525.22 s | 511.95 s |
| `std` theorem | 236.01 s | 229.77 s |
| Three test theorems in all | 3.42 s | 3.40 s |
| Elapsed for the build, including prerequisites | 1,484.97 s | 1,418.64 s |
| Processor time for the build | 5,359.03 s | 5,074.27 s |

The build took 66 s less, a reduction of 4.5% in this pair. The resolver accounted for the largest change. One pair gives little precision for the smaller differences. The steps can overlap, and a full test run has many more steps. All 12 contract files matched by SHA-256, as did the three typing results and the theorem files except for `std.theorem`.

We traced that difference to one of the seven library answers. In a separate comparison on the Mac, writing out the proof that `Take<R>::read_to_end` could call `append_rest` reduced elaboration from 2,431,969 steps to 83,127. Both answers took 872 kernel steps. But the theorem for `read_to_end` acquired 82 implicit parameters, growing from 3 parameters to 85 and from 959 bytes to 9,776. The other 167 theorems matched. We [restored the generated proof](https://github.com/bmarti44/rattled/commit/fef9eec531b21fde09bcb48be23704da8916706d) to keep the original three parameters. The Linux measurement includes the answer we dropped. It doesn't tell us how much the six remaining library edits save on their own.

### Which proof searches should run first?

[On a Xeon 6975P-C runner with four CPUs](https://github.com/bmarti44/rattled/actions/runs/52844880702) we built the theorems of ten crates and their test code twice. For a direct return, the usual order tries the facts at hand with `grind_qf` before applying a set of lemmas with `grind`. The [experimental compiler](https://github.com/bmarti44/rattled/commit/6a36081c96e56ea9381b63dfff9e490b7a2c8fc6) tried the lemmas first. We ran that compiler first, then the [earlier compiler](https://github.com/bmarti44/rattled/commit/afb2e1e40fac66827585d398d6d8a6ca4bd8d2c8). Both builds used the sources from the experimental commit. We turned tracing off, started with fresh output directories and used `--define=checked=off`. All 20 theorem commands ran in each build.

| Time on the same machine | Facts first | Lemmas first |
|---|---:|---:|
| `x64_backend` theorem | 121.37 s | 52.94 s |
| `simplify` theorem | 365.44 s | 378.65 s |
| `proof_terms` theorem | 387.47 s | 376.71 s |
| `resolve` theorem | 244.62 s | 246.39 s |
| All 20 theorem commands, overlaps counted once | 1,988.61 s | 1,931.93 s |
| Whole build, elapsed | 2,818.45 s | 2,791.75 s |
| Whole build, processor time | 10,097.99 s | 9,913.97 s |

In this pair `x64_backend` took 68 seconds less and `simplify` 13 seconds more. Across the build the largest resident set reported by `time` rose from 8.58 to 10.67 GiB. We [made the new order optional](https://github.com/bmarti44/rattled/commit/019ed19ed909efd38ae2bec5a45458cf9d69dfe1) and requested it in `x64_backend` alone. The times above are for the earlier experiment across all ten crates. The compilers differed. All 40 recorded contract files and 18 of the 30 theorem and typing files differed by hash. The [trial](https://github.com/bmarti44/rattled/blob/7bf997d1a80dd0a5b80c583339eeab4bfbafeba6/trial/job.sh) also ran seven tests of advice, refusals and proof reuse with the experimental compiler. All passed.

In a separate step we alternated [three handwritten answers](https://github.com/bmarti44/rattled/commit/7239fbfd579ec51419fdb270205915e117827332) with the original answers using that same experimental compiler. We built `x64_backend` once, then edited, restored, edited and restored the files. Each of the five builds checked the theorem afresh. After the first build, the two original runs averaged 51.74 seconds in the theorem command and the two edited runs 51.45 seconds. The contract, theorem and typing files agreed byte for byte across all five builds.

### How much did the simplifier searches cost?

With an instrumented compiler on Apple Silicon, we ran the full set of `simplify` proofs on three workers. Both runs tried lemmas first for automatic direct returns. We compared the [earlier answers](https://github.com/bmarti44/rattled/tree/cccbba4b3e6e88d145f5d011c28282d1bad9674b/rattle/compiler/backend/codegen/optimizing/passes/simplify/proofs) with [87 direct answers](https://github.com/bmarti44/rattled/commit/963e4006c22c5e853a5a040c710ab46f93a331aa). We called the successful tactic directly in 72 answers and supplied it for 15 goals previously answered by the compiler. Both runs checked 339,678 declarations with no reuse.

| Work in the local trial | Original | Edited |
|---|---:|---:|
| Elaboration steps for the 87 answers | 151,814,835 | 15,977,404 |
| Kernel steps for those answers | 281,029 | 281,029 |
| Time in the AnTT check | 430.16 s | 343.68 s |
| Rest of `theorem.prove` | 334.97 s | 336.73 s |
| Whole command, processor time | 1,758.93 s | 1,680.99 s |
| Whole command, elapsed | 771.13 s | 689.06 s |

The checked bodies of all 87 answers matched. All 5,907 theorem signatures and their step counts agreed. Replacing the proof of `ssa-build-propose-requires` with the record of facts alone produced one type error there. The checker left that answer unadmitted. These were `theorem --trial` runs, which stop before writing a final theorem. AnTT warned that some workers had to wait for memory in both runs. It reported 595 MiB left in the first run and 795 MiB in the second when it issued the warning. Use the steps to assess the work saved and measure CI separately.

### How much does a theorem step save without module files?

AnTT can write a file of every module that it checked, for a later check to go on from. No step of a build reads those of a theorem. So where [two parts of a full run on a branch](WORKING.md#fast) prove the same crate of the compiler, one of them leaves these files out. We measured this [on GitHub's machines with four CPUs](https://github.com/bmarti44/rattled/actions/runs/53122016820), one machine for each crate. Each step ran twice with the files and twice without, and these are the means:

| | `simplify` | `resolve` | `proof_terms` |
|---|---:|---:|---:|
| The whole step, with files | 330.0 s | 242.4 s | 607.9 s |
| Without files | 302.0 s | 221.6 s | 563.4 s |
| Change | -8% | -9% | -7% |
| Processor time | 1,200 s → 1,100 s | 901 s → 820 s | 2,195 s → 2,036 s |
| Highest use of memory | -338 MiB | -337 MiB | -484 MiB |

Two equal runs differed by at most 8.5 s by the clock. Their highest use of memory differed by up to 306 MiB in `simplify`, so the third of a gigabyte there is uncertain, but by no more than 118 MiB in the other two. The theorem was the same in all runs, byte for byte, and so were the counts of declarations, steps and kernel steps of every group of declarations. In `simplify` and `resolve` this saves more than [an earlier profile](https://github.com/bmarti44/rattled/actions/runs/52981936955) had led us to expect, 8.3% and 9.0% of the processor time rather than 6.8% and 7.7%. Time in the kernel of Linux explains 7 s and 4 s of that. About 11 s of processor time in `simplify` and 7 s in `resolve` remain that we can't explain. They are time in the program itself, outside what AnTT counts as elaborating or as its kernel.

In a full run this should save about 14 minutes of processor time, 42 s by the clock in the part that ends last. That is calculated from the [times of each crate](../tools/ci/shares.json), with the 7% of `proof_terms` for every crate that we didn't measure.

The same run measured two small changes to AnTT's elaborator, together. It now looks for a generated name from the last one back, and it no longer copies a group of declarations that the compiler gives away. They took 13.6 s of processor time off `resolve` (1.5%) and 37.2 s off `proof_terms` (1.7%). For `simplify` the run shows nothing, because its first step was disturbed. The two compilers are separate builds, so a part of this may come from where their code lies in memory.

### Where did the time go in `proof_terms`?

On the same Mac we ran all the [proofs of `proof_terms`](https://github.com/bmarti44/rattled/tree/cccbba4b3e6e88d145f5d011c28282d1bad9674b/rattle/compiler/proving/proof-terms/proofs) with three workers and an empty cache. The trial took 842.74 s elapsed and 2,156.12 s of processor time. AnTT checked 250,247 declarations and reused none. It reported 838 MiB left when it warned that some workers had to wait for memory.

| Time within the command | Elapsed |
|---|---:|
| Outside `theorem.prove` | 13.24 s |
| Inside `theorem.prove`, outside the AnTT check | 556.43 s |
| In the AnTT check | 273.07 s |

The middle row includes generation and other work on either side of the check. On the workers, the three largest groups in the check were `needs.lemma` at 154 s, `needs.callee` at 86 s and `needs.cuts` at 69 s. Those times overlap. The [earlier Linux trial](#where-the-work-falls-across-nine-crates) had the same three groups at the top. There the AnTT check took 281 s of a 384 s command. The compiler builds, proof sources, processors and worker counts differed. Measure each phase on the machine of interest before using local results to estimate a saving in CI.

### How much does it save to list a function's uses without their terms?

A crate's plan lists what each of its functions uses. It also wrote the term of every call, and then threw the terms away. Now it leaves them out, and finds just once what an item offers to all of its callers. We measured the theorem of `proof_terms` [on an EPYC 7763 runner with four CPUs](https://github.com/bmarti44/rattled/actions/runs/53131495672). The order was after, before, before, after. Each run started with an empty swap and page cache. These are the means:

| | Before | After | Change |
|---|---:|---:|---:|
| Generation and setup | 147.3 s | 122.0 s | -17% |
| The same in processor time | 481.2 s | 403.0 s | -16% |
| The AnTT check | 431.9 s | 430.2 s | about the same |
| The whole command | 581.8 s | 554.9 s | -5% |

Generation and setup is the part of `theorem.prove` outside the AnTT check. The two pairs saved 26.2 s and 24.4 s there, and two equal runs differed by at most 1.1 s. The whole command took 30.2 s and 23.7 s less, and equal runs differed by up to 6.3 s. The check took 4.0 s less in one pair and 0.6 s more in the other. The highest use of memory stayed about the same.

In [an earlier trial](https://github.com/bmarti44/rattled/actions/runs/53099493565) the check took 16 s longer after the change in both pairs, although its input was the same. That trial ran in the order before, after, after, before, and didn't empty the swap between runs. The newer trial doesn't show this, and we don't know what caused it. The earlier one also measured `resolve`. Generation and setup took 72.7 s there instead of 78.2 s, 7% less.

The newer trial also compared 22,677 files that the two compilers wrote: for `simplify`, `resolve`, the library and 14 small crates. They were the same, byte for byte.

### How much does it save to state the goals side by side?

The theorem step stated the goals of a crate's functions one after another. Now its threads share the functions out, and the goals keep their order. We measured three theorems [on an EPYC 9V74 runner with four CPUs](https://github.com/bmarti44/rattled/actions/runs/53129668204), in the order before, after, after, before. These are the means by the clock:

| | `simplify` | `resolve` | `proof_terms` |
|---|---:|---:|---:|
| Stating the goals | 1.80 → 0.80 s | 2.12 → 0.89 s | 7.90 → 3.61 s |
| The rounds of proofs after it | 63.96 → 65.73 s | 41.73 → 41.55 s | 69.53 → 69.60 s |
| All of generation and setup | 78.68 → 79.57 s | 56.22 → 53.65 s | 97.90 → 92.96 s |

Only `proof_terms` clearly reaches the AnTT check sooner, by 4.9 s. It was proved last in all four runs. In `resolve`, two equal runs differed by more than one of the two pairs saved.

**For `simplify` the run shows no gain.** Its rounds took 2.0 s and 1.6 s longer after the change, and equal runs differed by at most 1.0 s. That is more than the goals saved. We don't know whether the change is the reason. Bazel chose which theorem came first: it proved `simplify` after `resolve` in both runs before the change, and ahead of it in both runs after. In [an earlier trial](https://github.com/bmarti44/rattled/actions/runs/52989174856) the same compiler took 0.3 s and 3.4 s longer for generation and setup when `simplify` came first. So its place may explain all of it, or nothing. Only a run that proves each theorem by itself can tell.

None of the three whole commands is shown to be shorter, since equal runs differed by 4 to 31 s. Stating the goals takes 1 to 4 s more processor time than before.

Both compilers wrote the same files for these three crates, byte for byte: the contracts, the types, the theorem and each module that AnTT checked for it. So they did for eight small crates, 620 files in all. **The crates below the three weren't compared.** The script stopped at a link while it listed their files, so the run is red.

### Preparing the inputs and waiting for proofs

In [two builds with the same compiler](https://github.com/bmarti44/rattled/actions/runs/52772622572), we asked for the theorems of `core`, `resolve` and the `rattle` command. The second build assembled the declared types once and enabled the index for large lists of AnTT inputs. The compiler timed both builds.

| Build | Elapsed | Assemble contracts, 217 actions | Prove contracts, 217 actions | Prove theorems, 3 actions |
|---|---:|---:|---:|---:|
| Original | 30 min 18 s | 0.951 s | 1,504 s | 744 s |
| With both changes | 30 min 31 s | 0.926 s | 1,495 s | 750 s |

All 1,306 recorded file hashes agreed. The next build of `core` with timing off produced the same theorem and no timing rows. Action times overlap. The second build had 229 Bazel cache hits and still finished slightly slower. This run gives no evidence of a shorter build. The proof actions use `--untracked`, so the lists of tracked inputs were empty. Each theorem took only 1 to 3 microseconds to merge them. A build that records file dependencies needs its own measurement.

In a [separate trial](https://github.com/bmarti44/rattled/actions/runs/52779942027) we timed the thread that chooses work for AnTT's workers. Each row covers just the named crate's theorem action.

| Crate | Prove | Of that, AnTT | Coordinator choosing work | Coordinator waiting |
|---|---:|---:|---:|---:|
| `core` | 278.16 s | 231.17 s | 0.46 s | 207.76 s |
| `std` | 260.37 s | 211.29 s | 0.48 s | 187.77 s |
| `rattle` | 77.78 s | 60.40 s | 0.74 s | 47.28 s |

The coordinator can wait for work to finish while several workers are running. Treating the wait as idle processor time would overstate the saving. The next place to measure is the work the workers do on the expensive declarations.

## Earlier comparison of 0.1.0 and Blood 0.0.25

**In short, after an edit, and without proofs:**

- **Until the new program has run,** Rattled's session is faster than Blood after each kind of edit and at every size, also with Blood's daemon.
- **Until the edit is checked,** Blood with its daemon is faster at 100,000 lines, and at 10,000 for an added line. At 3.6 million lines Rattled's session is faster, but not for the first edit of a file. That takes it 122 ms, and Blood 71.9 ms.
- **Without a running session of Rattled's,** Blood checks an edit in a large program much faster. At 3.6 million lines that takes it 0.1 to 0.3 seconds, and Rattled 10 to 14.

The next tables give the earlier measurements. The [trial for 0.3](#the-trial-for-03) above uses a newer version of each language and adds the disk cache.

What the tables show, and what they don't:

- **No proofs.** Both programs are built with the checks that they make while they run. [One function with a contract](#one-function-with-a-contract) is a table of its own.
- **Linux on x86-64,** in one job on one of GitHub's free machines, with 4 processors.
- **A generated program,** the same in both languages.
- **Rattled 0.1.0 against Blood 0.0.25.** Both have a newer release, which came out while the race ran: Rattled 0.2.0, and [Blood 0.0.26](https://github.com/anomalyco/blood/releases/tag/v0.0.26), which has no daemon any more. The next race takes the newest of both.
- **Both can keep a process running** from edit to edit. Rattled's session does with `--watch`, and Blood's daemon with `BLOOD_DAEMON=1`. The daemon was off by default, and [Blood's authors have removed it](https://github.com/anomalyco/blood/commit/d48df7b26b7d01000c6e78bdc3a676ca17904ba6) since. Without one, both start a new process for each command. Blood's finds its store on the disk, and Rattled's starts from nothing.

### Until the new program has run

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

### Until it's checked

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

### Memory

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

### Where Blood is faster

- **Any check after an edit in a large program, if Rattled has no session running.** Also without its daemon, Blood is ahead from about 1,000 lines on for an added line, 3,300 for a function's body, 8,000 for a mistake and 19,000 for the constant. That is computed from the sizes on both sides of it. At 100,000 lines it's 3 to 18 times as fast, and at 3.6 million 44 to 159 times.
- **Every check at 100,000 lines with its daemon, also against the session.** An added line takes 13.0 ms there, and 40.2 with Rattled. A function's body takes 21.3 against 33.4, the constant 72.2 against 81.8, and a mistake 35.9 against 39.3. Of these, only the added line is faster without the daemon too, with 23.4 ms.
- **A file's first edit, also against the session.** Computed in the same way, Blood checks it sooner from about 5,000 lines on with its daemon, and from about 61,000 without.
- **Two builds at 100,000 lines with Blood's own backend,** against a new process of Rattled's. After an added line the program has run in 228 ms, or 163 with the daemon, and Rattled needs 413. For a function's body it's 396 ms with the daemon, against 410.
- **Memory,** as the table above shows.

### How the times grow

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

### One function with a contract

**These are two promises, and not one race.** Blood has contracts too. [Its authors write](https://github.com/anomalyco/blood/blob/427981f4d5a53da52eaa1f70b75170bd23c2de46/.github/SECURITY.md?plain=1#L31): "`requires` and `ensures` are checked while the program runs. They are not proofs." Before a program runs, Blood checks types, ownership, which services a function uses, and ranges of whole numbers where a type asks for one. It may also [refuse a call](https://github.com/anomalyco/blood/blob/427981f4d5a53da52eaa1f70b75170bd23c2de46/skills/blood/references/language.md?plain=1#L184) whose number plainly breaks a `requires`. Rattled proves the contract for all values before the program runs.

The function returns the middle of two numbers, in a small program of its own. Blood ran without its daemon here.

| Edit | Blood has checked it | Blood's program has run | Rattled has proved the function | Rattled has proved everything, and the program has run |
|---|---|---|---|---|
| One line of its body | 29.2 ms | 195 ms | 1.3 s | 5.3 s |
| A comment line above it | 17.0 ms | 169 ms | 1.3 s | 5.3 s |

If the body is wrong for some numbers, as `low / 2 + high / 2` is, Rattled refuses the program and names such numbers. Blood's program stops when it meets some.

To prove the function alone, we used a newer `rattle-run`, from the script's commit, with the compiler of 0.1.0. All other times of Rattled's are of the release as it is.

### In Blood's own repository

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

### How we measured

- **The program.** [One script](https://github.com/bmarti44/rattled/blob/f2909ed1c8f87df3b00800796f47072e1d11f769/trial/race.py) writes it in both languages, line by line, with the same numbers in it: loops over arrays, structs, enums, generic functions, constants, and calls between functions, files and packages. Its sizes are 1,055, 10,170, 100,549 and 3,608,391 lines without blanks and comments, and Blood's copies have up to 180 more. Blood's own `lint` finds nothing in its copy. We wrote the script, and Blood's authors haven't looked at it.
- **The edits.** An edit of a body changes a number in it, at five places in turns. The script works out what the program has to print after each one. After an added line, a function that only moved has to name its new line when it stops, and on both sides it does.
- **The samples.** The two sides take turns in three rounds, with 50 ms of rest before each edit. Most medians are of 30 edits. In the session's, a file's first edits are apart: 12 or 15 of the 30. At 3.6 million lines Blood's builds after an edit are 5, and 3 for an added line and the constant, and a new process of Rattled's has 9, or 13 for a mistake. From nothing it's 5 builds, or 1 at 3.6 million lines, and always 3 for the session.
- **The commands.** Blood: `blood check` and `blood build --dev`, installed by its own installer at commit `427981f4d5`. Rattled: `rattle build --unproved`, with `--watch` for the session, from the release at commit `5255d2786b`. For our program, `blood check FILE` was slower than `blood check`, with 38.7 to 244 ms after an edit of a body.
- **The daemon.** It was allowed 14 GiB of memory, as our session was. If nothing is said, its limit is 1 GiB. Its own status shows that the commands reached it.
- **The checks in the programs.** Both have their default ones. Both stop at an index that is too large, a sum or a difference that doesn't fit, and a division by zero. A cast that changes the number stops Rattled's program, and Blood's keeps the low bits.
- **The machine.** An AMD EPYC 7763 with 4 processors and 16 GB of memory. Neither side has a network.
- **The log,** with the fastest and slowest sample of each row: [the job](https://github.com/bmarti44/rattled/actions/runs/52357576308).

### What this doesn't show

- **A real program of ours.** Only Blood has one here so far, its own repository. Rattled's own compiler would be the counterpart.
- **A Mac,** and any other system than Linux.
- **Blood's language server,** `blood lsp`. It keeps a process running too, for editors.
- **Another machine.** Times and ratios change with it. [An earlier race](https://github.com/bmarti44/rattled/actions/runs/52336851458) without the daemon ran on a faster one, an EPYC 9V45. From there to here, at 10,000 lines and more, Blood's times grew 1.2 to 1.8 times, those of Rattled's session 1.0 to 2.0 times, and those of its new process 1.7 to 2.0 times. So this machine is the worse one for Rattled's new process, and for the checks of its session. It isn't for the session until the program has run: at 3.6 million lines, that was even a little faster here after an edit of a body or an added line.
