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
[model of memory](https://github.com/herd/herdtools7/blob/master/herd/libdir/aarch64hwreqs.cat) (`bob`). No rule or proof uses it
yet. Nor does it test what Arm leaves open, which `is_predictable` keeps out of the proofs.
