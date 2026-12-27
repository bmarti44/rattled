# The model of ARM64's instructions

What this folder says about an instruction is trusted: no proof would notice a wrong rule. So `tests/` compares it with real
processors, Apple's and one of Arm's own.

- `tests/compare.py ANTT` runs random instructions from random states on the processor that it runs on. For each it asks the proof
  checker for a proof that the model ends in the same registers, flags and bytes. `--minutes` says how long. It prints its seed, and
  writes the cases that differ to `differ.json`, which `--again` runs once more.
- `tests/planted.py ANTT` puts wrong rules into copies of the model, one by one, and fails if `compare.py` misses one.

The workflow `ARM model` runs both on GitHub's machines.

It changes bits of the words too, since a model that reads a word which a processor refuses is as wrong as a false result.

It doesn't test in which order other threads see an access: each case is one instruction of one thread. What `Decode.antt` says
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
