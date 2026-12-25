# Threat model

<!-- Changed by the Rattled project in many places. The history says what and why. -->

Given a correct trusted base, Rattle is designed so that you can trust a program without reading its proofs, even if their author is careless or looking for a shortcut. Proofs can't contain holes or add their own axioms, and specifications can't depend on `proofs/`.

You still need to review the contracts and specifications, including any `lemmas/` that they import. We don't defend against hostile source code, dependencies or build files, or against an attacker on the build machine. This page is a summary, and [the details](THREAT_MODEL_DETAILS.md) have the full assumptions and longer lists of known issues.

## Which build counts

Only a program for which [`verdict.sh TARGET`](../verdict.sh) prints `VERDICT` is verified, and every other build is a development build, even one that passes. The command takes the last commit, and builds the target and all below it from nothing. Then `antt-core`, a second program of AnTT's, checks all that the proof rests on again, with both of AnTT's kernels. What it prints says which executable and which commit that was, what each run promises, and what it assumes.

**To see whether a guarantee changed,** compare `NAME.verdict.claim` with the one of an earlier verdict. It is the theorem's statement as both kernels read it, with each definition that it goes through: those of `main`'s contract and of your `specs/` in full, and the logic's as hashes. It leaves out the program's code, so a change to that alone changes at most the list of crates in its last definition. `NAME.verdict.axioms` and `NAME.verdict.left_out` say in the same way what is assumed and what isn't covered. A library's claim doesn't have its contracts, so compare their source.

A library can get a `VERDICT` too, but that says less, as [unlinked libraries](#known-holes) has. In a Bazel module of your own, the verdict is also of the other modules that its build fetches, and they are trusted like our own rules. The lock file holds them to their hashes, but not a file or a branch that a build file fetches without a hash. A local path outside of the commit is refused, and so is a link that leads out of it.

## What a verified build guarantees

Assuming that the trusted base is correct, every run of a verified executable:

- Has no undefined behavior, for any input and any thread schedule.
- Meets `main`'s contract, including never panicking if the contract says so.
- Terminates if `main` is total, no thread is starved, and Linux answers the runtime's calls. A system call may block, so a total program does no IO.

A verified program can still abort by running out of a resource, such as stack, heap or threads, and the backend's theorem allows a stack overflow at any call. This means that a program that overflows its stack immediately satisfies any contract, so you still need to run it to know that it makes progress. It then dies by `SIGTRAP` without a message, because the theorem allows no system call for one.

We make no claims about time, memory usage or side channels, and a contract about IO describes a program's system calls rather than what ends up on disk. A program that's built without proofs [checks itself while it runs](REFERENCE.md#a-program-without-proofs). That is only tested, and [some safe code can still corrupt its memory](THREAT_MODEL_DETAILS.md#safe-code-can-corrupt-memory-in-an-unproved-build).

## What is trusted

- **AnTT**: We trust AnTT's kernel, elaborator and cache, along with our interface to them. Its kernel and elaborator are new, and no person has read the kernel line by line.
- **The front end**: Proofs are about MIR, so a bug in lowering source to MIR or in reading a contract means that we verify the wrong program or statement.
- **The definitions**: We trust the semantics of MIR, the program logic's definitions and the statements of our theorems, including [the backend's](../compiler/backend/refinement/README.md). We also trust the standard library's contracts, which are what rule out heap overflows, use after free, and double frees.
- **The machine model**: We trust our models of x86 and Linux, whose Lean version is tested (often on an emulated processor) but not proven to match real systems.
- **The driver**: We trust the code that invokes AnTT, acts on its answer and writes the executable.
- **The** `rattle` **executable**: The backend's source is verified, but the executable that you run is not, so we also trust [its bootstrap](../bootstrap/README.md) and the AnTT and musl libraries it links.
- **The build**: We trust Bazel, our build rules, `verdict.sh` and SHA-256.

The borrow checker and proof generator are not trusted, since AnTT checks their output.

### The machine

We assume an x86-64-v3 processor that our model covers and a kernel that behaves as Linux 6.18 intends. A proved program checks none of this at run time, and can break some of it itself. One without proofs [checks its processor and its standard descriptors](REFERENCE.md#a-program-without-proofs) as it starts. The main assumptions are:

- No debugger is attached, and no other process modifies the program's memory, registers or executable.
- The program never opens a special file, such as its own memory in `/proc`, even through a symlink.
- File descriptors 0, 1 and 2 are open at startup.
- Resource limits leave enough room to start, and no seccomp filter blocks a call that the runtime needs.
- The process only receives certain signals, such as `SIGKILL`, the ones that it subscribes to, and `SIGCHLD` when a child ends that it had before `exec` or inherited, as process 1 of a container does.

The model is known to miss some rare executions, and our theorems say nothing about those. We test its Lean version and assume that the AnTT version is equivalent. See [the details](THREAT_MODEL_DETAILS.md#the-machine) and `x86-model/x86-user/docs/CLAIM.md` for the rest.

## With foreign code

Each foreign function's contract becomes an assumption of the program's theorem, and one that is false voids every guarantee, including memory safety. Verifying a program prints these assumptions, which it calls axioms, and the command keeps them in `NAME.verdict.axioms`. You should read them carefully since [a clause can assume more than it appears to](THREAT_MODEL_DETAILS.md#with-foreign-code). These programs are only verified down to MIR, so we also trust the backend's handling of them, the linker, libc and everything else in the executable.

## With axioms in proofs

A crate can opt into axioms such as excluded middle and choice, and verifying a program prints all of them. We expect AnTT to be consistent with those two, but this has not been proven. Our logic, standard library and compiler don't opt into any.

## Known holes

- **Stale AnTT caches**: AnTT has accepted false statements because of stale files, for example when an allowed axiom changed and files checked before that were still in use. Its soundness record says which of these faults are still open. `verdict.sh` starts with none, and has every checked file checked again.
- **Custom axioms in AnTT**: If AnTT infers part of one of your own axioms or the definitions beneath it, such as with a tactic, an instance, an implicit argument or an `unfold`, the axiom's meaning can depend on how its libraries are built and ordered, and its printed type may not show this. We have used a contrived axiom like this to verify a false contract, including under Bazel. Write those parts out explicitly, and list your libraries in the same order everywhere.
- **Misleading contracts**: A contract can say less than it appears to, without any warning. For example, `types.LIMIT` is whatever the code defines, so editing that constant changes each contract that names it. See [the known cases](THREAT_MODEL_DETAILS.md#contracts-that-mislead) and [what no contract says](THREAT_MODEL_DETAILS.md#what-a-contract-doesnt-say).
- **Unlinked libraries**: A library that builds can still have a false contract, since some checks only run on a whole program. `verdict.sh` makes those for a library too, with an empty program, and `NAME.verdict.left_out` lists what the library's own proof leaves out. But a contract can still be [false for some callers](THREAT_MODEL_DETAILS.md#known-holes). Only rely on a library's contracts from a verified program.

The details list [several smaller holes](THREAT_MODEL_DETAILS.md#known-holes). [AnTT's overview](../../antt/docs/overview.md) covers the known holes in the proof checker.

## Known bugs in the front end

The front end's correctness is best effort, and it [silently miscompiles some programs](THREAT_MODEL_DETAILS.md#known-bugs-in-the-front-end), for example by picking a different method than you would expect. These programs can still be verified, since the proof describes the MIR that the front end produced rather than the source as you read it.

## Testing

We have compared the front end against an independent compiler, fuzzed the backend against the MIR interpreter, and had AI agents [attack and audit](THREAT_MODEL_DETAILS.md#how-it-has-been-tested) nearly all of this folder. The audit, which didn't cover AnTT or the machine model, found no miscompilations in the verified backend for programs without foreign code, but it found dozens of bugs in the front end, foreign code support and contracts. Some are still open and unlisted, and since every search has found something, you should expect more.
