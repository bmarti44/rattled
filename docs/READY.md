# Ready for production?

<!-- By the Rattled project. tools/ci/ready.py reads this page: the number of each condition, and its text below that. -->

This page says what version 1.0 would claim, and what has to show it. **It holds no result.** [A workflow](../.github/workflows/ready.yml) computes those for one commit, puts them into a copy of this page, and attaches that copy to the release. While the copy says "not ready", nobody should rely on Rattled for production.

## Scope

The claim is about programs that a release's own compiler built, on the systems below.

| | What the claim covers | What it leaves out |
|---|---|---|
| **Language** | What [the guide](../rattle/docs/GUIDE.md) and [the reference](../rattle/docs/REFERENCE.md) describe, in plain Rattle and in the Rust dialect, with `core`, `alloc` and `std` of the same release | Foreign code, whose contracts are assumptions, and each limit in the list |
| **Builds** | With proofs. Without them (`--unproved`), with or without `-O3`, but with the checks | `--unchecked` without proofs, which promises nothing about memory |
| **Processors** | x86-64-v3, and ARM64 with [what each target needs](../rattle/docs/THREAT_MODEL_DETAILS.md#the-machine) | Any other. A proved program doesn't look which one it runs on |
| **Systems** | Linux, which has to act as 6.18 does. The release is tried on Ubuntu 22.04 and 24.04, Debian 13 and Fedora 43. macOS 15 and later on Apple's own processors | Any other system, and Linux in a setting that [the operating conditions](../rattle/docs/THREAT_MODEL_DETAILS.md#the-machine) exclude |

**What a proof says.** For a program with [a verdict](../rattle/docs/THREAT_MODEL.md#which-build-counts), the machine code does only what the program's contracts allow, and has no undefined behavior. That rests on [what is trusted](../rattle/docs/THREAT_MODEL.md#what-is-trusted): how the front end reads the source, the statements of the theorems, the proof checker, and the models of the processor and the system.

**What no proof says.** The compiler itself is tested, not verified. Nothing is proved of a program without proofs. No proof shows that a contract asks for the right thing, or that a program is fast enough or ends in time.

## The nine conditions

They are those of [the roadmap](../ROADMAP.md#what-10-means), word for word. Each says whether its evidence is a proof, a test or a measurement. A test shows that something held where we looked, and no more.

Every run has to be of exactly the released commit, green, and with the compiler that was built from source.

### 1

No gap that blocks production is open. Every row in `docs/KNOWN_PROBLEMS.md` is fixed, refused with a clear error, or a limit that is stated with its reason.

- **Evidence:** a list, [`known-problems.csv`](known-problems.csv). No row may be open, and each limit needs its reason.
- **It doesn't show** that the list is complete.
- **Check it:** `grep -E ',open,' docs/known-problems.csv`

### 2

Under the operating conditions that each target lists, safe code can't corrupt memory in any build, unless someone chose `--unchecked`.

- **Evidence:** tests, of two kinds. The first are the tests of programs without proofs, with the memory faults that we know among them, and those in the interpreter, which stops at each undefined step. The second are the nights' programs that go wrong on purpose, such as by a bad index. Each may only return, panic with a message or run out of memory.
- On macOS the release has to show which tests actually ran in each part. Among them must be the tests of [checks without proofs](../rattle/tests/unproved/checks.sh), of [what needs permission without a proof](../rattle/tests/unproved/permission.sh), and tests in the interpreter.
- **It doesn't show** that there is no other fault. The first kind only knows faults that somebody found. The second only draws what its generator can write, and runs on x86-64 Linux alone. A review that found nothing is no evidence, and what a review finds is a row of the list. Only for a proved program is this a theorem.
- **Check it:** `bazelisk test //tests/unproved/...` in `rattle`, and `gh workflow run random-tests.yml` in a fork.

### 3

Programs, threads included, are proved down to machine code on x86-64 Linux, ARM64 Linux and ARM64 macOS. Each verdict identifies its executable by SHA-256 hash, and names its target, the checks that ran and what it assumes.

- **Evidence:** proofs. The proved programs of `tests/programs` get theirs again, and the tests of `tests/verdict` read what a verdict names.
- For macOS the release's run takes [a program with threads](../rattle/tests/programs/counter) from the checkout. Its verdict has to name the commit, compiler, target and the SHA-256 of the file that ran on macOS 15 and 26. The second compiler that orders loads is still only in a checkout.
- On ARM64 Linux the installed compiler has to give [the first guide's program](../rattle/docs/FIRST_PROGRAM.md) a verdict. The statement names the guide module's own commit and the release's commit. The executable must match the one the trial ran offline.
- **It doesn't show** that a contract says what its author meant, nor anything about a program that isn't among those tests: each needs its own verdict. It rests on what is trusted, above. On ARM64 Linux and macOS the theorem says nothing about the numbers of open files, which it does on x86-64 ([Phase 7](../ROADMAP.md#phase-7-programs-proved-on-apple-silicon-release-04) of the roadmap).
- **Check it:** `rattle/verdict.sh //tests/programs/cat`

### 4

Each release is rebuilt from source to the same bytes and signed, and upstream's independent recheck passes with both proof kernels for each target.

- **Evidence:** a measurement of the bytes, a signature, and a proof that is checked again. One run builds the compiler from AnTT's source. Another packs the release on two machines, compares the files, rechecks and signs. For ARM64 Linux and macOS, separate jobs prove the small compiler and `cat` with plain loads. A job that starts with AnTT's source builds the proof checkers and the tool that reads the compiler's and program's sources. For each target a fresh job uses these tools, checks the proofs with both kernels and compares the bytes of `cat`. The report checks the hashes against the recheck job's two files. The evidence keeps the commit and both SHA-256 hashes for each target in the release run's `run.json`. The draft's files are compared with the packaging run's.
- **It doesn't show** that both machines weren't wrong in the same way. The recheck covers [a smaller compiler](../rattle/docs/THREAT_MODEL.md#independent-recheck), and not the one that is released. For macOS and ARM64 Linux it covers a small compiler that runs on x86-64 Linux and writes for that target, and a recheck of a program there also trusts one run of that compiler. A signature says which workflow made a file from which commit, and not that the file is right.
- **Check it:** [`rattle/bootstrap.sh`](../rattle/README.md#building-from-source), then `sha256sum rattle/build/rattle`. For each file, `gh attestation verify FILE --repo bmarti44/rattled`

### 5

Every test that applies to a target passes on it, also with the optimizing generator.

- **Evidence:** tests. One run has everything for x86-64 Linux, with the proofs of the compiler's own crates. The release's run has those on ARM64 machines, with Linux and with macOS. Both have to have passed on `main` too, on that commit or on an earlier one with the same code.
- In the full Tests run, the compiler job, each x86-64 part and the four ARM64 cross builds must skip their respective proof lookups. Each numbered set of x86-64 results needs its own successful job. The `proof_checks` list in that run's `run.json` keeps the job, step and conclusion for every lookup, for AnTT's gate and for saving the compiler and AnTT. These records outlast GitHub's logs.
- On `main`, a second Mac must rebuild the compiler's library to the same bytes. In a release both Mac packers check this.
- **It doesn't show** what no test asks. There are lists of tests that can't pass on [ARM64 Linux](../rattle/targets/aarch64-linux/tests/missing.txt) and on [macOS](../rattle/targets/aarch64-macos/tests/missing.txt). A refusal or a test left out doesn't count as a passing run.
- **Check it:** `bazelisk test --define checked=off //...` and `bazelisk test //compiler:proved //compiler:verdicts` in `rattle`

### 6

It installs with one command, and the published download has been tested.

- **Evidence:** tests. Three Linux systems and two versions of macOS install the release and then prove and run programs offline, including [the first guide's program](../rattle/docs/FIRST_PROGRAM.md). On x86-64 and ARM64 Linux the trials also follow that guide to its verdict. The draft has files with the same hashes.
- **It doesn't show** that the public address works, since that exists only afterwards. The release's last step is [another workflow](../.github/workflows/published.yml), which installs from there on bare systems. Its result can't be on this page. It is under [its runs](https://github.com/bmarti44/rattled/actions/workflows/published.yml).
- **Check it:** [the README's command](../README.md#install)

### 7

Random testing of the release candidate has finished as many comparisons as 30 nights need, by the minimum for a night that Phase 2 set, without a new silent failure. The nights may run side by side, each with new programs, since those find mistakes and the date doesn't.

- **Evidence:** a measurement of how many comparisons ran, and a test in each. A night that was started again has the same programs, so it doesn't count.
- **It doesn't show** more than that our compiler agrees with Rust's and with itself on such programs. It runs on x86-64 Linux alone.
- **Check it:** `gh workflow run random-tests.yml` in a fork. Each run draws new programs.

### 8

Public Rattle programs work as they do with upstream's compiler, except for breaking changes that we want. For those, the way to adapt is written down and tested.

- **Evidence:** tests. [A list of public projects](../tools/ci/projects.json) is built with ours and compared with upstream's compiler, of which [what passed](../tools/ci/projects-upstream.json) is kept from an earlier run. The list names what may differ, and why.
- **It doesn't show** that a project is right, only that nothing is lost. The projects' own code runs there, so it could change its own results.
- **Check it:** `gh workflow run projects.yml` in a fork

### 9

When something goes wrong, users get a clear error, and the project finds, fixes and releases the repair by itself.

- **Evidence:** tests, of three kinds. The first are those of the compiler's errors. The second is [a workflow](../.github/workflows/faults.yml) that takes the release's own files on each target. It kills installations and builds, fills the disk and the memory, and flips bits, and each time there has to be an error or the right result. It also runs a network service and a program with threads for 5 hours, and checks each answer. The third is one exercise whose traces are public. Somebody files a bug, a commit names it, and a prerelease has that commit, in this order.
- **It doesn't show** what happens after a power cut, nor in a run of `verdict.sh` that is killed or finds the disk full. On ARM64 Linux those two programs run without proofs, since no release proves one with threads there. Nor does it show that no person helped with the exercise, or that the next bug goes as well.
- **Check it:** `bazelisk test //tests/errors/...` in `rattle`, `tools/ci/faults.sh` and `tools/ci/load.py` on a machine that you can lose, and the issue that the result names
