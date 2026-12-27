# Speed

<!-- By the Rattled project. -->

How fast the compiler is, and how fast its programs run, against upstream's compiler and Rust 1.100.0. [One workflow](../../.github/workflows/speed.yml), started by hand, measures it all on one machine. The numbers here are from [a run of December 27, 2026](https://github.com/bmarti44/rattled/actions/runs/52155643107), on an Intel Xeon 6975P-C with 4 threads. Its page has the whole table. Every sample is in its artifact `speed`, which GitHub deletes after 90 days.

## What came out

A number is a time divided by that of `rustc -O` for the same program, so less is faster. It is the geometric mean over eleven programs.

| Build | Run | Compile | Compile, processor |
|---|--:|--:|--:|
| Upstream, `-O3`, which checks nothing | 0.93 | 0.95 | 1.92 |
| Ours, `-O3`, with its checks | 0.98 | 0.99 | 2.00 |
| Ours, `-O3 --unchecked` | 0.93 | 0.98 | 1.94 |
| Ours, without `-O3`, with its checks | 1.49 | 0.09 | 0.11 |
| Ours, proved in the Rust dialect, whose checks stay | 0.98 | 29 | 65 |
| `rustc -O` | 1 | 1 | 1 |
| `rustc -O` with overflow checks | 1.19 | 1.00 | 1.01 |
| `rustc` without `-O`, its debug build | 6.01 | 0.44 | 0.45 |

"Compile" is time on the clock, with 4 threads and with the compiler's files in memory. "Processor" is what all threads took together, which counts if other work waits for the machine. **For small programs, ours at `-O3` takes twice the processor time of `rustc -O`.** It is as quick on the clock because it uses more threads.

**Three programs carry the mean of the runs.** `json`, `maps` and `words` ran in 0.4 to 0.8 of Rust's time. They allocate or hash a lot, and there the libraries differ: Rattle has an allocator of its own and a faster hash that isn't cryptographic, while Rust has glibc's allocator and SipHash. We haven't measured how much is due to that. Over the other eight, ours takes 1.23 times as long as `rustc -O`, 1.15 without checks, and 0.97 times as long as Rust with overflow checks.

- **A proof takes about 30 times as long as a normal build:** seconds, not milliseconds. Each small program took 4 to 6 s and about 1 GiB, and 7 to 8 s if nothing was in memory yet. A normal build took 0.14 to 0.19 s.
- **The quick build** without `-O3` took a fifth of the time of Rust's debug build, 12 to 18 ms against 56 to 92, and its programs ran in a quarter of the time. Neither had debug info. Upstream's goal is a tenth of the time.
- **On this processor, checks cost little in nine of the eleven programs.** `matrix` took 3.9 times as long as `rustc -O` with them, as they keep its loop from using vectors, and 1.1 times as long as Rust with the same checks. Without checks it took 0.9. [What stays slow](REFERENCE.md#what-stays-slow) says why, and what to do. `inflate` took 1.16 times as long with checks as without.
- **`files` is slow, and more so without checks:** 5.0 times as long as Rust, and 1.7 times with checks. So it is with upstream's compiler. We don't know why yet (`P10` in [the list of problems](../../docs/known-problems.csv)).
- **A proof made nothing faster here.** `inflate` is the simple decoder of [the zlib example](../examples/zlib/README.md), without its contracts. The example itself, as plain Rattle that is proved and has no checks, took 1.05 times as long as Rust, and the same code with checks and a proof 0.98.
- **A program of 11,284 lines** compiled in 0.95 s at `-O3`, 0.09 s without it, and 29 s with proofs. Rust took 3.6 s, and 0.77 s for a debug build. In processor time ours at `-O3` took 3.4 s and Rust 11.0 s, so with more lines ours is ahead there too. This program is synthetic: ten copies of the eleven, in one crate.
- **An executable has 140 to 220 KiB,** and Rust's 4.3 MiB, not stripped.

## How it is measured

- **The programs** are [eleven short texts](../../tools/ci/speed): `hash`, `sort`, `json`, `maps`, `words`, `digits`, `matrix`, `bodies`, `threads`, `files` and `inflate`. Each is the same for every compiler, but for a few lines that plain Rattle writes in another way, such as `it.join()` without an `unwrap`. Those change no work. All builds have to print the same. If not, or if a program doesn't build or run, the run is red. No time makes it red.
- **The dialects.** A program without proofs is in plain Rattle, where `--unchecked` has a meaning. The proved one is the same text in the Rust dialect, which needs no invariants by hand but keeps its checks.
- **Rust** gets `-C target-cpu=x86-64-v3`, since Rattle's programs need that processor too. All else is its default, which with `-O` is 16 codegen units and no LTO across crates. The compiler is called directly, without rustup's start.
- **Noise.** One thing runs at a time. Each round takes every build of a program once, and starts with another one. The table has the median of 5 builds and of 15 runs, with the least and the most. Before each of those builds is one after Linux has dropped its file cache, and only the artifact has those.

## What it doesn't say

- **Another processor gives other numbers.** GitHub gives AMD's or Intel's by chance. In [an earlier run](https://github.com/bmarti44/rattled/actions/runs/52146375893) on an AMD EPYC 9V45, with the same compilers and programs, ours took 1.08 times as long as `rustc -O` over all programs, 8.0 times for `matrix` with checks, and for `files` without checks no longer than Rust. There, `inflate` took as long with checks as without. Two short trials on Intel's processors gave 3.6 and 5.6 times for `matrix`, and for `inflate` 1.16 and 1.34 times as long with checks as without ([the first](https://github.com/bmarti44/rattled/actions/runs/52140732838), and [a red one](https://github.com/bmarti44/rattled/actions/runs/52140726425), in which the proved builds couldn't start and our compiler wasn't optimized).
- **Small differences mean nothing.** Where a loop lies can make 10%, and `maps` varied by a fifth and more between its own runs.
- **Eleven small programs aren't an application.** We wrote ten of them for this, and tuned none.
- **Not measured:** incremental builds, debug info, Cargo and Bazel, applications of a realistic size, one release against the next, the time to prove the library, proofs that need contracts, and any system but x86-64 Linux.

## Do it again

```sh
gh workflow run speed.yml --repo bmarti44/rattled --ref main
```

It takes a little over an hour, half of it to build the compiler as a release has it and to prove the library. [`tools/ci/speed.py`](../../tools/ci/speed.py) does the measuring.
