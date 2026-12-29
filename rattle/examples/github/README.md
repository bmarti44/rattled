# Try arithmetic proofs across two GitHub runs

This example is for a single crate called `systems` with `src/main.rt` and the
standard library. It follows the layout of `Andersonlimahw/rattle-verified-systems-poc`,
target `//:systems`, at `bbd2ecb828eb6d3d2e5f535f956a350d41364b9d`.
The workflow is a template. It does nothing in this repository.

**This needs an experimental compiler and `rattle-run` with both proof options.**
Release 0.2.0 lacks them. Use a development build only for a comparison.
No program runs here and no result counts as a verdict.

## Try an edit with the installed commands

Take two frozen copies of the project under `before/systems` and `after/systems`.
In the second, change `if amount > a {` in `transfer` in `src/ledger.rt` to
`if a < amount {`. Keep the name `systems` in both copies so that the crate
and its specs have the same names. From the folder with `before` and `after`, run

```bash
set -eu
here=$(mktemp -d)
there=$(mktemp -d)
rattle-run --disk-cache=off --save-proofs "$here/first.proofs" --output "$here/first" before/systems

# Only this small text file goes to the other machine.
cp "$here/first.proofs" "$there/incoming.proofs"
rattle-run --disk-cache=off --suggested-proofs "$there/incoming.proofs" --output "$there/checked" after/systems
rattle-run --disk-cache=off --output "$there/fresh" after/systems
cmp "$there/checked" "$there/fresh"
```

A saved proof file needs a new name beside the output. The runner takes
the file only for the full proof of the crate's functions. The compiler
makes the definitions and statements anew, recomputes the axioms, and
checks each suggested sum against the current constraints. The ordinary
kernel checks the resulting proof. An unhelpful sum leaves the work to
the solver. A malformed file stops the build. See the
[file format and counts](../../tests/prover/suggestions.md).

The times and the number of sums used can tell you whether this helps
on your project. A run with suggestions checks the logic again and can
take longer. Compare against a build from scratch after every edit.

## Try it in a project's own CI

Once a compatible release is available, a maintainer can copy
[rattled-proofs.yml](rattled-proofs.yml) to `.github/workflows/rattled-proofs.yml`
in the project. Keep that filename. Set the repository variables
`RATTLED_VERSION` to the approved version without `v`, and
`RATTLED_INSTALL_SHA256` to the SHA-256 of its verified `install.sh`.
See the [installer check](../../../README.md). To adapt the example, change
the repository name in the job condition and the crate name throughout.

Use a protected `main` and review workflow changes before merging. Each
job runs on a new GitHub machine. It checks the installer before reading
project files and uses a read-only copy of the sources. A previous run
must be a successful push of this workflow from this repository to
`main`. Its commit must still be on `main`. The job checks which run and
attempt produced the artifact and downloads that one by its ID. A first
run or an expired file gets a fresh build.

The job builds from scratch every time. If it gets proofs, it also tries
those and compares the two programs byte for byte. A push to `main` makes
another copy from scratch with `--save-proofs` and checks that program too.
Only when all this passes does the job upload the new text file. A pull
request saves nothing. No job takes a program, a theorem file or an AnTT
cache from a previous run.

`//examples/github:example_test` runs the selection and build steps with
local records and an argument recorder. `//tests/release:suggestions_test`
runs the same build step with the compiler and library on a small edit.
It also checks a broken contract.
