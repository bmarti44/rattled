# The model of ARM64's instructions

<!-- Changed by the Rattled project to describe the comparison with Sail. -->

What this folder says about an instruction is trusted: no proof would notice a wrong rule. So `tests/` compares it with real
processors, Apple's and one of Arm's own.

- `tests/compare.py ANTT` runs random instructions from random states on the processor that it runs on. For each it asks the proof
  checker for a proof that the model ends in the same registers, flags and bytes. `--minutes` says how long. It prints its seed, and
  writes the cases that differ to `differ.json`, which `--again` runs once more.
- `tests/planted.py ANTT` puts wrong rules into copies of the model, one by one, and fails if `compare.py` misses one.

The workflow `ARM model` runs both on GitHub's machines. The processor test changes bits of the words too,
since a model that reads a word which a processor refuses is as wrong as a false result.

When starting the workflow by hand, select `sail` for a third answer. On each machine
[`sail_cases.py`](tests/sail_cases.py) draws 100 cases in each of 40 groups of integer instructions, including reads and writes of SP.
It gives the processor's answers to AnTT as above. Only if those agree does another job on x86-64 Linux
compare the same cases with the [Armv9.4-A model in Sail](https://github.com/rems-project/sail-arm/tree/329d5009fe33afcf6fa2cda0e52c1c1ed3d8a1d8/arm-v9.4-a).
It checks the flags, SP and X0 to X30. On macOS X18 is reserved, so we leave it out of the instructions
and compare Sail's X18 with the initial X18, as we do for AnTT.

[`sail-cases.sh`](tests/sail-cases.sh) checks the hashes of the model's C snapshot and the
[Sail runtime](https://github.com/rems-project/sail/tree/8217b279ef55b3c32e792b9683a75f2ce0cfad29/lib)
before building them. The [driver](tests/sail-cases.c) calls the decoder for one instruction at a time.
Instruction fetch, the next PC, memory, vectors, exceptions and other threads are outside this comparison.
To repeat a draw on the same system, use the printed seed in `python3 tests/sail_cases.py record ANTT OUTPUT SEED` with the same Python
version. The workflow keeps the two `states.txt` files for three days. Give the downloaded files to
`tests/sail-cases.sh` on x86-64 Linux with GCC, the headers and libraries for GMP and zlib, and Python 3.11 or later.
The script also needs curl, gzip and network access to raw.githubusercontent.com.

Each case is one instruction of one thread, so it can't test the order in which other threads see an access. What `Decode.antt` says
of that beside loads, stores and barriers is from Arm's description of each instruction and from its
[model of memory](https://github.com/herd/herdtools7/blob/master/herd/libdir/aarch64hwreqs.cat) (`bob`). Only `KeepsOrder` in
[the theory](../theory/specs/Chip.antt) uses it, to say which loads a program with threads may have. Nor does it test what Arm
leaves open, which `is_predictable` keeps out of the proofs.

For the code of a compiler with ordered loads, one trial compared 3,114 small random programs of two or three threads with Arm's
model of memory, by the tool `herd7`. None had a result that the machine of the proof about threads can't give. In that machine a plain
store may pass older ones to other addresses. In x86-64 it can't, and 186 of the programs had a result that x86-64 can't give. The trial
says little of `DMB ISH`: without it, only 1 program of 551 had a result that the machine can't give, so for that barrier the argument is
Arm's definition, and not the trial. A later trial had 4,039 programs, with swaps, additions and compare-exchanges among them, and an
atomic load as `LDAPR`. `herd7` finished 3,938, none of which had a result that the machine can't give. The other 101 took it more than a
minute. `herd7` knows neither `LDAPUR` nor an access that isn't aligned, so each load was `LDAPR`, and none
had `DMB ISHLD` behind it.
