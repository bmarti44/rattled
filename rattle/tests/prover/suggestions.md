# Arithmetic proofs across two theorem steps

This is an experiment for one tracked crate. A small file from another run
can suggest how to close an arithmetic subgoal in a generated, opaque
answer. The compiler still reads the current sources and specs, generates
the statements and definitions, checks the answers and computes the axioms.
The file may contain only positions of rows in arithmetic problems.
It carries no definitions, terms, source, options, code or AnTT data.

## Try it on Linux

Start with the arguments of one full `rattle theorem` step. Keep its current
logic, list of hashes and local dependencies. Give the crate's source
and specs so it can make its own contracts. Leave out `--output`.
With these arguments in a Bash array named `step`, including `theorem`,
run the following commands in separate, frozen copies of the project.

```bash
rattle "${step[@]}" --output first.theorem --save-proofs first.proofs

# In the other run, copy only first.proofs, here as incoming.proofs.
rattle "${step[@]}" --output second.theorem --suggested-proofs incoming.proofs --save-proofs second.proofs
rattle "${step[@]}" --output fresh.theorem
cmp second.theorem fresh.theorem
```

Use new output paths for each command. Both options require a fresh
`OUTPUT.cache`. An existing file or link at that path stops the step.
The experiment checks any supplied `--checked-logic` list as usual and
runs the logic step again from the current files in a private folder.
Only that check's results can be used to supply a folder axiom.
Each dependency interface must come from the current build. The proof file is the only
input from the other run. Keep the working directory private, and give
the step an ordinary, immutable file. A save creates a file with mode
`0600` through a temporary name ending in `.writing`. Existing files
are never replaced. A run with no accepted theorem writes no proofs.

`//tests/prover:suggestions_test` compares the theorem with a fresh one
after a body edit and a contract edit. It also compares the diagnostics
when the caller or callee no longer meets its contract. It tries a file
with all the right keys and all the wrong rows.

## What crosses the boundary

The first line is `rattled arithmetic 1`. Each following line contains
a 64-digit hexadecimal lookup key and up to 32 signed row positions in
increasing order of absolute value, separated by spaces. The first row is
number 1. Each position selects one current constraint. A minus sign
reverses an equality. The reader limits the input to 1 MiB and 4096
entries, and rejects malformed files. Questions with more than 256
variables, 256 rows or 512 terms are left to the solver.

The key locates a possible proof. The tactic adds the selected rows of the
current question with checked arithmetic. To contradict the constraints,
the sum must have a strictly negative constant and no positive coefficient
on any of the nonnegative variables. An overflow, a missing row or a bad
sum leaves the job to the solver. Each accepted sum goes through the
ordinary proof writer, and AnTT's kernel checks the resulting term.
An answer that took a suggestion must stay out of the exported interface.

The note gives counts of accepted sums (`used`), failed attempts
(`refused`), entries without a matching attempt (`unused`), and distinct
proofs of this run ready to write (`available`). A question can occur more
than once. Unused entries are discarded. Only a successful theorem step
may save its results.

This trial makes no speed claim. It checks the logic from its files and
submits the selected answers synchronously. It leaves `verdict.sh`, release
builds and the usual commands alone. It supplies no upload or download
mechanism. A project testing CI reuse must separately control which runs
can supply a file and keep an immutable copy of every input.
