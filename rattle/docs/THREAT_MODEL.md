# Threat model

<!-- Changed by the Rattled project in many places. The history says what and why. -->

**Rattled is still a research tool. It isn't ready for production.** A proof can rule out mistakes in a program even if you distrust the author of its proofs. Someone still has to read the specification, check what the compiler understood and trust the build.

[Report a problem privately](../../SECURITY.md) · [Start a security review](#security-review) · [Find a changed directory](#where-to-look) · [Compare builds](#which-evidence-counts) · [Technical details](THREAT_MODEL_DETAILS.md)

## Which build counts

For an ordinary build, ask [`verdict.sh //PACKAGE:NAME`](../verdict.sh). Require success and a fresh `VERDICT`. It rebuilds from the commit and has `antt-core` check the proof files again with both kernels. Match the executable's SHA-256 to the statement before relying on it. A passing Bazel build or `rattle-run` remains a development build.

[Compare the claims](#reading-a-verdict) to see what changed. A [library verdict](#known-holes) links an empty program and gives you no executable. An [independent recheck](#independent-recheck) starts with a separately written claim and can produce a different executable.

## What a verified build guarantees

For the named executable without foreign code, under [the assumptions below](#what-is-trusted), the proof rules out undefined behavior in the compiler's intermediate code (MIR) for all admitted inputs and thread schedules. The [backend theorem](../compiler/backend/refinement/README.md) relates the executable's behavior to that MIR. Heap safety also depends on ownership and allocator contracts.

- `main`'s `always` constrains the trace as it runs. `ensures` applies on return or explicit exit, including nonzero status. It promises nothing about an abort or a kill.
- A panic is possible unless ruled out. Even a total program can run out of resources. The theorem allows stack overflow at any call, even the first. In a proved program that's a silent `SIGTRAP`.
- Termination needs a total claim, fairness and the assumed responses from Linux. It gives no time bound. An IO claim describes system calls, with no guarantee of durable writes or secrecy.

## What is trusted

We trust the front end to read source and contracts, the statements of the theorems, MIR semantics, [AnTT](../../antt/docs/overview.md) and its interface, and the processor and Linux models. AnTT checks the generated proof terms, so a proved build doesn't trust the borrow checker or the generator of proofs. The driver, [bootstrapped compiler](../bootstrap/README.md), linked libraries, build rules, dependencies, hashes and machine still have to deliver the right proof and bytes. Checking twice doesn't verify the compiler binary.

### The machine

Assume a modelled x86-64-v3 processor, any extra features required by the verdict and Linux behaving as 6.18 intends. Check the [operating conditions](THREAT_MODEL_DETAILS.md#the-machine), including the loader, limits, signals, open descriptors 0–2, no debugger or outside changes to memory, and no special files such as `/proc/self/mem`. A proved executable takes these on trust.

A program can start another process. A verdict covers that it asked for one, and the answer that it got. The process begins as a copy, with the same memory and open files. We prove nothing of what it does, which program it runs, or whether it gets to run one, and assume that it doesn't harm this one.

With a compiler for macOS, [`verdict.sh`](../verdict.sh) runs on x86-64 Linux and gives a verdict about a program for a Mac with one of Apple's processors and macOS 15 or later. [Its theorem](../targets/aarch64-macos/program/lemmas/Theorem.antt) is about a whole process, from its start to its end. It takes on trust our model of ARM64 and [what macOS and Apple's library have to do](THREAT_MODEL_DETAILS.md#macos), for which Apple publishes no stable interface. A program that can start a thread is built by another compiler, `build/rattle.ordered`, whose programs load in order, and has [a theorem of its own](../targets/aarch64-macos/program/lemmas/WithThreads.antt). `verdict.sh` takes that one by itself, and the page says so. No release has it. A program can't have a verdict there if it starts another program, sends or receives a message by its header (`sendmsg`, `recvmsg`), as `write_vectored` on a socket does, or has an `asm fn` or foreign code. What the page of a verdict says for macOS alone is in [the target's own file](../targets/aarch64-macos/verdict.txt).

With a compiler for ARM64 Linux, `verdict.sh` gives a verdict about a program for a 64-bit ARM processor with FEAT_LSE and FEAT_FlagM, and Linux with pages of 4 KiB. It runs there, or on x86-64 Linux with a compiler that writes for ARM64. [Its theorem](../targets/aarch64-linux/program/lemmas/Verified.antt) covers the finished file, how it is loaded and how it runs. It is only about what the baseline generator makes, so a build with a verdict takes that and refuses `-O3`, which `o3 = True` in a `BUILD.bazel` asks for too. A program that can start a thread is built by another compiler, `build/rattle.ordered`, whose programs load in order. `verdict.sh` takes that one by itself, and the page says so. No release has it: in a checkout [`whole.sh`](../targets/aarch64-linux/tests/whole.sh) makes it. Such a program has [a theorem of its own](../targets/aarch64-linux/program/lemmas/WithThreads.antt), about the process with all its threads. It needs FEAT_LRCPC2 too, trusts our model of a process with threads ([what holds on any ARM64 system](../targets/cpu/arm64/threads/) and [what is Linux's](../targets/os/linux/threads/)), and says what happens at some time only if no thread is starved. [An independent recheck](#independent-recheck) of such a program needs the small compiler with ordered loads too. A program can't have a verdict there if it starts another program, has an `asm fn` or foreign code, or makes a system call that [the table](../targets/os/linux/calls/src/Table.antt) leaves out, such as `getxattrat` or `setxattrat`. For `sendmsg` and `recvmsg`, [the model of a Linux process](../targets/os/linux/process/src/Process.antt) reads the list of buffers from a message header. It may name a peer address and must have no control data. No theorem covers the file of a build without a verdict: tests on real machines check those. [The details](THREAT_MODEL_DETAILS.md#arm64) say what the machine needs, and what the theorem assumes of Linux and of the compiler's driver. A program's contracts speak of x86-64 Linux's system calls, and [the target's own file](../targets/aarch64-linux/runtime/src/kernel.rt) says how ARM64 Linux gives each. What the page of a verdict says for ARM64 Linux alone is in [another file](../targets/aarch64-linux/verdict.txt).

## With foreign code

Imported contracts are assumptions. A false one can void even memory safety. The verdict covers [MIR alone](THREAT_MODEL_DETAILS.md#with-foreign-code). The hosted executable, foreign code and second link remain trusted. `rattle_join` gives no verdict.

## With axioms in proofs

Rattle refuses holes and new axioms in `proofs/`. Read every axiom the build allows, including choice or excluded middle if listed. Their consistency with AnTT is assumed. Check [the definitions they use](THREAT_MODEL_DETAILS.md#with-axioms-in-proofs) too.

## Known holes

AnTT has accepted stale files. An inferred axiom or [misleading contract](THREAT_MODEL_DETAILS.md#contracts-that-mislead) can change meaning. A library's contracts can still be [false for some callers](THREAT_MODEL_DETAILS.md#known-holes). Obtain a verdict for the calling program.

## Known bugs in the front end

A [wrong translation](THREAT_MODEL_DETAILS.md#known-bugs-in-the-front-end) can survive a proof of the resulting MIR. Without proofs a bug in the front end can let even checked safe code corrupt memory. There `unsafe` code also [can't rely](THREAT_MODEL_DETAILS.md#what-unsafe-code-may-rely-on-without-proofs) on a safe trait's bound, on one of `Send` or `Sync`, or on one that only a constant's own type needs, which the [public inventory](../../docs/KNOWN_PROBLEMS.md) states as the limits `F24`, `F29` and `FE123`.

## Testing

[Earlier audits and comparisons](THREAT_MODEL_DETAILS.md#how-it-has-been-tested) found errors and had gaps in coverage. For this fork ask [which tests and proofs ran](#tests-and-assurance) on the exact commit. Neither those audits nor this guide certifies a release.

---

## Security review

1. **Is it confidential?** [SECURITY.md](../../SECURITY.md#handling-a-report) says which problems are. Put such a problem and its evidence in the private report before work begins. Until coordinated disclosure is authorized, keep it out of public issues, the inventory, branch names and pushes, commit comments, prompts to outside services, CI logs, caches and artifacts. Treat a new consequence of a public bug as potentially private. When unsure, keep it private.
2. **May it run here?** Read outside text as data. Before building, testing, pushing or running anything, establish who authorized it, which code would run, and what it could read, write or publish. Apply [the isolation rules](../../docs/WORKING.md#running-unattended). Outside code runs only on GitHub's machines without secrets and with a separate cache. A public job can't take private evidence. If no authorized environment meets both conditions, stay with static review and record the missing evidence.

The rules for `proofs/` restrict what a proof may assert. They give no permission to run the surrounding checkout. A Bazel query can load a module, Cargo can run build scripts and procedural macros, an editor can start a language server, and a push can run a changed workflow. Count tool selection, downloaded dependencies and artifacts as inputs too. Even a read-only token may grant access to private data. Keep outside work away from credentials, trusted caches, publishing rights and local agent state.

### How to review a change

1. Describe the guarantee in the user's words. Identify the affected builds, users and assets, and check the four [intent questions](../../INTENT.md#is-this-work-for-us).
2. [Find the paths](#where-to-look) in the change, including generated files, links and defaults. Follow the data to its last consumer and the authority to every side effect. Who can supply each input? What stops a wrong answer? Who would notice?
3. Compare the [applicable evidence](#which-evidence-counts) before and after. Read the specification, the change and the test's expected result separately. Include an ordinary use and a case the check must refuse. Record omitted cases and anything that could only be assumed.
4. Have someone else judge the change against the original intent and evidence. [Record the finding](#recording-and-resolving-findings), or state the scope checked and the remaining uncertainty. Follow the [merge rules](#ci-and-merge-authority).

### What we protect

| Asset | Who can affect it | Where trust ends |
|---|---|---|
| The user's intended program, contracts and data | Authors of code, macros, specifications and dependencies control what gets read. Callers and the environment supply inputs, requests and schedules. | A proof author may try shortcuts within the proof language. Source fidelity, a useful specification and safe handling of secrets need separate review. |
| Meaning of a verdict and identity of the bytes | Authors of the logic, compiler, native extensions, models and tools determine what is checked and saved. A stale file can cross builds. | Check the exact proposition, assumptions and delivered file. A compromised host or toolchain is outside the ordinary theorem. |
| Availability, memory and observable effects | Inputs and concurrent callers can consume resources or change timing. The host controls scheduling, signals, files and limits. | The model permits resource failures. It offers no general guarantee against denial of service, leaks, timing channels or malicious hosts. |
| Repository, private reports and release authority | Contributors can propose text or code. Agents can act with account permissions. CI jobs can produce files that more privileged jobs accept. | An instruction, green check or downloaded checksum by itself confers no authority. Protect credentials, reviewer independence and the path from source to users. |

### Where trust changes

Arrows show data flow. Vertical bars mark where a different component or authority takes responsibility. Check the identity of the input again at each boundary.

```text
source + settings + imports | front end → MIR ────────────────┐
contracts + specifications  | elaboration → claim ────────────┤
proofs + inferred facts     | proof generator → terms ────────┘
    MIR + claim + terms     | AnTT → checked theorem
    checked theorem + MIR   | driver + backend
                               ├─ ordinary link → ELF | Linux + CPU → effects
                               └─ foreign link  → hosted image (theorem ends at MIR)

separate claim + proof files | recheck → checked MIR | optional assembly → new ELF
```

```text
outside input | authorized review → isolated checks → results for a reviewer
private report | restricted review and repair → authorized disclosure → public record
reviewed branch | exact commit + judgment + CI → merge on main
main | Compiler → development toolchain → builds and tests
main | Release ┬→ two builds → compare manifests → try first package ─┐
               ├→ read library sources twice ─────────────────────────┤
               └→ prove a smaller compiler → recheck with both kernels┘
     | draft job after all three → attestations + draft | publication → downloads
user | verify provenance and bytes → run installer → select local version
```

A file can cross more than one boundary. For example, a constant in a dependency can change the selected code, a bound in `main`'s claim and the truth of a library comparison. Follow all three even if only one file changed.

## Where to look

Paths start at the repository root. Each row includes its subdirectories. Follow a change to a shared definition, tool or dependency into every row that uses it. Start with the [two decisions](#security-review) even for a text change.

| Changed path | Review |
|---|---|
| `rattle/compiler/`, including `syntax`, `resolve`, `traits`, `typeck`, `elaborate`, `borrowck`, `lower`, `mir`, `driver` and `engine` | [Source to MIR](#source-to-mir) and the [compiler map](../compiler/README.md) for each pass and its tests |
| Any `src/` with clauses, `specs/`, `lemmas/`, `proofs/`, `rattle/compiler/proving/` and `rattle/compiler/lemmas/` | [Contracts](#contracts-and-specifications) and [program logic](#program-logic) |
| `antt/` including `crates/`, `kernels/`, `lib/`, `port/`, `editors/` and `docs/`, `rattle/antt/`, `rattle/compiler/antt/` and `rattle/compiler/antt-facade/` | [AnTT](#antt) and [tools](#tools-and-examples) |
| `rattle/logic/`, including `linux/`, `assembly/`, `routines/`, `swapping/` and `foreign/` | [Program logic](#program-logic), [machine models](#machine-models) and [foreign code and assembly](#foreign-code-and-assembly) |
| `rattle/compiler/backend/` including `refinement/`, `abi/`, `link/` and `runtime/` | [Backend](#backend), [runtime](#runtime-and-concurrency) and [foreign code and assembly](#foreign-code-and-assembly) |
| `rattle/library/` including `access`, `alloc`, `arena`, `bump`, `core`, `global`, `heap`, `os` and `std` | [Standard library](#standard-library) and [concurrency](#runtime-and-concurrency) |
| `rattle/targets/`, with each target's own files in place of shared ones. For ARM64 trust its `cpu/arm64/model/`, `cpu/arm64/link/specs/Loading.antt`, `cpu/arm64/loading/specs/Runs.antt`, `aarch64-linux/runtime/src/kernel.rt`, `aarch64-linux/src/Target.antt` with `aarch64-linux/prover/specs/BuildTarget.antt`, which say what a theorem's target is, and `aarch64-linux/linked/specs/Calls.antt`, which gives the program in a build's theorem Linux's calls. For ARM64 Linux trust also `os/linux/process/`, but for its `Proofs/`, the model of a process, with `os/macos/process/src/Calls.antt`, by which a call reads and fills its buffers, and `os/linux/calls/`, whose table says which request is which of MIR's calls. The theorem in `aarch64-linux/program/` rests on these. For one with threads trust `cpu/arm64/threads/` and `os/linux/threads/` too, but for their `Proofs/`, and from `compiler/backend/refinement/threads/src/Buffers.antt`, which no theorem for x86-64 has to trust, these: `Patch`, `no_patch`, `patched`, `Store`, `Buffered`, `assigned`, `through` and `seen_by`. The proof's own machine has the same ones, so no proof would find a mistake in them. [`order.py`](../targets/cpu/arm64/threads/tests/order.py) compares a copy of them in Python with Arm's model of its memory, by the tool `herd7`. Of 4,032 small programs `herd7` finished 4,025, and none had a result that the copy rules out ([more on that](THREAT_MODEL_DETAILS.md#arm64)). The copy may be stricter than the rules and never looser, and only a reader can see that. A hash shows when the rules change, so that nobody forgets the copy. The theorem that uses them, `verified_with_threads_meets_claim`, is about a compiler whose loads are ordered. A verdict on a program that can start a thread is that theorem's. For macOS trust `aarch64-macos/runtime/src/`, `aarch64-macos/src/Target.antt` with `aarch64-macos/prover/specs/BuildTarget.antt`, which say the same, `BuildSystem.antt` beside it, which names the calls that a theorem is about, `aarch64-macos/linked/specs/Calls.antt`, which gives the program in a build's theorem the same calls, `os/macos/calls/`, which gives a theorem their signatures, and `os/macos/process/`, but for its `Proofs/`, the model of a process that the theorem in `aarch64-macos/program/` is about. A verdict on a program that can start a thread is by a second theorem there, which rests on `cpu/arm64/threads/` and `os/macos/threads/` too, but for their `Proofs/`, on `aarch64-macos/linked/specs/Threads.antt`, which says when a build may start threads, and on the same names of `Buffers.antt` as Linux's | The row of the shared file, [machine models](#machine-models), [backend](#backend), and what [ARM64](THREAT_MODEL_DETAILS.md#arm64) and [macOS](THREAT_MODEL_DETAILS.md#macos) need |
| `x86-model/x86/`, `x86-model/x86-user/`, build and environment scripts, Lake files and Lean toolchain | [Machine models](#machine-models) and [dependencies](#bootstrap-and-dependencies) |
| `rattle/bootstrap.sh`, `rattle/bootstrap/`, `rattle/reference/`, `rattle/compiler/cli/`, `rattle/bazel/`, Bazel and Cargo files, toolchain pins, locks, links and every `third_party/` | [Bootstrap](#bootstrap-and-dependencies), [independent recheck](#independent-recheck) and [advisories](#security-maintenance) |
| `rattle/verdict.sh` with each target's `rattle/targets/*/verdict.txt`, whose words it prints and whose options it builds with, `rattle/rattle-run`, `rattle/tests/outside/` | [Build evidence](#which-evidence-counts), [verdict files](#reading-a-verdict) and [installation](#distribution-and-installation) |
| `rattle/tools/`, `rattle/compiler/interpreter/`, `rattle/examples/`, `antt/tools/`, `antt/bench/`, `x86-model/x86-run/`, `x86-model/x86-demo/` and `x86-model/x86-examples/` | [Tools and examples](#tools-and-examples) |
| `rattle/tests/`, `rattle/compiler/test-harness/`, other tests, `antt/fixtures/` and `antt/devloop.sh` | [Tests and assurance](#tests-and-assurance) |
| `dev`, `tools/dev/`, `tools/ci/`, `.github/workflows/` | [All workflows and merge authority](#ci-and-merge-authority), [distribution](#distribution-and-installation) and [agents](#autonomous-agents) |
| `AGENTS.md`, `CLAUDE.md`, `.agents/skills`, `.claude/skills`, `.claude/settings.json`, `skills/antt/` and `skills/rattle/` | [Autonomous agents](#autonomous-agents) |
| `SECURITY.md`, `docs/`, `rattle/docs/`, intent, roadmap, READMEs, related work, licenses, notices and Git settings | [Security maintenance](#security-maintenance), [claims](#reading-a-verdict) and [what ships](#distribution-and-installation) |

## Which evidence counts

Read the row for the **actual build and artifact**. A dependency may have proofs even when its caller has none. A faster or optimized build can produce different bytes. [The reference](REFERENCE.md#a-crate) and [the rules](../bazel/rules.bzl) determine which path was used.

| Path | What to require | What remains open |
|---|---|---|
| Development, including `bazel build`, `NAME.dev` and [`rattle-run`](../rattle-run) | Read which steps actually ran, including any [deferred library proofs](#tests-and-assurance). `rattle-run` normally checks proofs with the packaged tools, and [takes those of its last run that still hold](RELEASE_ALONE.md#what-the-next-run-takes-from-this-one) unless it has `--disk-cache=off`. As far as [AnTT's cache is right](THREAT_MODEL_DETAILS.md#how-it-has-been-tested), it says the same with them as from nothing, except that a check from nothing can run out of memory or time where this one doesn't. `--unproved` skips them. `rattle theorem --incremental --holds-library` reads the library once, and then trusts that it stays as it was. Before each answer it compares only each file's inode, size and times, and the links that lead there. `verdict.sh` never uses it. | Neither a successful run, compiler-generated theorem nor old `bazel-bin` file is a final verdict. |
| [Checked without proofs](REFERENCE.md#a-program-without-proofs), `proved = False` or `rattle build --unproved` by default | In plain Rattle check integer overflow, division, indices and casts, extra `unsafe` obligations and `#[allow(unproved_code)]` where required. | Tested protections. No runtime contract checking. See the exceptions below. A bug in the front end [can still let safe code corrupt memory](THREAT_MODEL_DETAILS.md#what-unsafe-code-may-rely-on-without-proofs). |
| Unchecked, `unchecked = True` or `--unchecked` | Confirm the deliberate choice for the program and its crates. | Plain Rattle drops those four checks, extra proof-dependent `unsafe` obligations and the opt-out lint. The Rust dialect retains its own operator and index checks and Rust-style casts. Safe code can corrupt memory. |
| Library `VERDICT` | Check that the rule generated `NAME_verdict` for this proved library (no dot in its name). Inspect its empty entry point and `whole_crates`. Read the actual exported contracts, exclusions and caller proofs. | No executable, no guarantee for every possible caller. A library with foreign code below it gets no such verdict. |
| Program `VERDICT` without foreign code | Both kernels, the named file, `main`'s claim, any axioms and the applicable [machine assumptions](#the-machine). | Only those bytes under those assumptions. The trusted driver connects the checked MIR to them. |
| `VERDICT` with imported foreign contracts | Check each [assumption](#with-foreign-code), the conditional MIR theorem and what it can observe. | The script can save and hash a hosted executable. The theorem stops at MIR. |
| `rattle_join`, including a foreign host calling Rattle | Review the unproved build, the exports and the host together. | No proof of the joined executable, even for a crate that has a theorem elsewhere. |
| [Independent recheck](#independent-recheck) | Separately supplied claim, checked MIR and selected kernels. Record whether it assembled an output. | Covers the new output if made. Doesn't authenticate bytes from the original driver. For macOS and ARM64 Linux the output rests on one trusted run of a small proved compiler, and has to equal the driver's. |
| Distributed `rattle` | [Provenance](#distribution-and-installation), bootstrap comparisons and the compiler's own proof results, recorded separately. | The executable you run is trusted. Neither a verdict on its input nor a proof of the smaller `verified` compiler verifies it. |

**Check the exceptions.** The extra checks exclude the standard library (by hand, `--library-crates`). Floating arithmetic can produce NaNs. Check trait methods and cross-crate `requires`, the crate's own checked bodies, and macro origin. A permission for unproved code leaves runtime checks in place. An imported macro's expansion can escape that lint. Distinguish a rule's `unproved` modules, `unproved_tests` and `proved = False`. A proved program needing an unproved body at run time is refused. For constants evaluated during compilation, a proof may see only the value. Check features and `cfg(test)` separately.

### Reading a verdict

From a clean, authorized checkout or a verified installation, run `rattle/verdict.sh //PACKAGE:NAME` from the intended module. Require status zero and the matching `VERDICT for` line. A missing result, an interrupted job, `NO VERDICT` or a stale output is no evidence of success. Keep a copy of the results before rerunning. The script replaces the target's directory.

The [script](../verdict.sh) checks the source copy against Git (or a release's file list), refuses escaping links and local paths, ignores Bazel rc files and uses fresh build and checker directories. Another module needs its committed `MODULE.bazel.lock`. Rattled's own module overrides its choice of Rattled. Review the rules, tools and downloads anyway. A lock doesn't authenticate arbitrary fetches. `--norun_validations` leaves out proofs the verdict doesn't depend on, including the program's own tests.

In `build/verdicts/PACKAGE/NAME.verdict/` the file prefix is `NAME` for a program and `NAME_verdict` for a library. Keep the statement with its companion files.

| Evidence | Compare before accepting |
|---|---|
| `.verdict.statement` and the run log | Target, source commit, separate Rattled commit for another module, compiler SHA-256 (it may come from another commit), executable path and SHA-256 or `none`, kernel results, axioms, notes and exclusions. Recompute hashes on the files you will use. Record target, processor, limits, edition, features, debug assertions, `env!` values, crates with their tests and defaults with the rules and locks. |
| `.verdict.claim` | Read the formal statement and the definitions it reaches, including `main`'s marks and specifications. Quoted program code is filtered out, and the script replaces groups of shared definitions with named hashes. The record of the target that the theorem names is there whole. Follow changed hashes to their source. A library's empty claim doesn't contain its API contracts. |
| `.verdict.axioms` when present | Read each allowed name, type, referenced definition and origin, even for unused permissions. The kernels check the listed AnTT types and the script checks for unlisted dependencies. Foreign symbol contracts are reported separately and the kernels don't compare that listing to the proof. |
| `.verdict.left_out` when emitted | Check what the crates' own proofs omit and why, including the [standard library list](../tests/library/whole/left_out.txt). This list for whole crates excludes constants. A sliced proof may cover only reachable items. Absence of the file doesn't imply full coverage. |

[`antt-core --show`](../../antt/docs/core-checker.md#what-exit-status-0-says) can omit a large sealed body no check opened. The theorem then holds for any such body. Oversized content can also appear as hashes. The script recognizes the specific status-3 diagnostic that checking succeeded but printing was too large. Never interpret a general limit failure as success. Obtain the referenced definitions before deciding that the promise is unchanged.

**Compare the meaning, then the bytes.** The [test of a program in another module](../tests/verdict/other_module.sh) gets a verdict for `//tool` promising `result ≡ 3`. Changing that to `result ≡ result` still passes. The diff in `.claim` must be nonempty and confined to `Rattle-tool-contracts.main-` entries. Restoring the promise and changing the body leaves that claim unchanged. An equal claim doesn't identify a binary. A green proof can be a regression if the promised result disappeared.

### Independent recheck

[`recheck.sh`](../bootstrap/recheck/recheck.sh) checks a [separate statement](../bootstrap/recheck/Result.antt) against a claim built from reviewed sources. It compares the claim's referenced definitions with those in the supplied proof files, checks the quoted MIR and the small backend's proof and rejects reliance on axioms. Use a fresh trusted checkout inaccessible to the proof producer. Treat the caches as untrusted inputs throughout transfer and extraction.

- Set `KERNEL=both` explicitly. This script defaults to `new`, while standalone `antt-core` defaults to `proved`. The [Proofs workflow](../../.github/workflows/proofs.yml) offers a choice. Record the actual value.
- By default the recheck takes MIR from the proof files. To check a separate translation, give absolute paths to the MIR file (`MIR`) and the listing executable (`LISTING`). Set `RUN_UNDER` to the sandbox command. Only a trusted build may use an explicitly empty value. Check the limits, entry point and portion kept in `cut.mir`. The source translation still needs review.
- Output `-` checks only. A path requests a new executable from [the bootstrap backend](../bootstrap/BACKEND.md). Record its own hash. Review the claim, types, specifications, AnTT, logic, models and assembly scripts as [the recheck guide](../bootstrap/recheck/README.md) describes. This path supports `Claim {0, 0}` and excludes `async`, `asm fn` and foreign functions.
- For a program for macOS or ARM64 Linux, run [`by-compiler/compiler.sh`](../bootstrap/recheck/by-compiler/compiler.sh) and then [`by-compiler/recheck.sh`](../bootstrap/recheck/by-compiler/recheck.sh). Both need `MIR` and `LISTING`. If a program can start a thread, give both scripts `--ordered` before the target. This selects the theorem for all its threads and the corresponding claim of the small compiler. Each script needs proofs for that load order. **It trusts more.** The kernels check the proof of a small compiler, and one run of that compiler on x86-64 Linux, which no proof covers, makes the file. The file has to equal `rattle`'s, byte for byte. That is a second witness and no proof, since both have [the same source for that part](../bootstrap/recheck/README.md#programs-for-macos-and-arm64-linux).

### One program through both paths

[`cat`](../tests/programs/cat/src/main.rt) promises [`Copying` and `Exits`](../tests/programs/cat/specs/Lib.antt). The only completed calls it permits in the program log are reads on descriptor 0 and writes on descriptor 1. Output is a prefix of input, at most 4,096 bytes behind. A return or exit requires status 0 after a final read of zero bytes with everything copied without error, or status 1 after a failed final transfer. The claim disallows panic and leaves termination open. It [allows more than the implementation does](../tests/programs/README.md#what-the-claims-dont-say), including continuing after a failed call. An input can keep arriving forever.

For a regular verdict run `./verdict.sh //tests/programs/cat` in `rattle/`. Read `cat.verdict.statement` beside `cat.verdict.claim` and hash the saved `cat`. For an independent comparison, select `//bazel:checked_linux_logic //compiler:logic //tests/programs/cat` in **Proofs**, enable recheck and choose `both`. Read [`claims/cat.antt`](../bootstrap/recheck/claims/cat.antt) and the specifications it imports before comparing the runs.

The [ordinary verdict](https://github.com/bmarti44/rattled/actions/runs/51885719274) used trial commit [`31b82f3e367087562b15c4a5b35fd9c82c78ec66`](https://github.com/bmarti44/rattled/commit/31b82f3e367087562b15c4a5b35fd9c82c78ec66). It added only a test to record the result on top of `54b44078a`. The compiler hash matches [the development compiler for that base](https://github.com/bmarti44/rattled/actions/runs/51851121042). The statement reported x86-64 Linux, default settings, no axioms and acceptance by both kernels (`new` and `proved`). We still rely on the compiler to translate the source and connect `main`'s checked claim to the saved `cat`.

On that same commit [Proofs](https://github.com/bmarti44/rattled/actions/runs/51885782605) built the targets and sent their proof files to a fresh job. With `KERNEL=both` the recheck used [`its_claim`](../tests/programs/cat/proofs/Guarantee.antt) to connect the generated claim to the separately supplied one. It took MIR from the proof files, with no external `MIR` or `LISTING`. The small backend assembled a new executable. The two claims share the definitions of `Copying` and `Exits`. We still trust those definitions, AnTT, the models and the recheck and assembly scripts.

The runs recorded these SHA-256 values. Neither job published a program for download.

```text
compiler           d21bec9f0434fc83ecb16662a234e96c4de17ca2f1cabefa29e6b292ba1e0f2f
cat.verdict.claim  84806f4169aa1b83674b545b5c1d589a17507861096328c41a32806ab73ce8d2
cat (verdict)      c617b8404e749446bfc09eef0f096d1684b5779b24548a0a61e645b38b0fe64a
cat (recheck)      376b470fb99b31f7b3b532902c88c463389345cc5ae5c05dc81ab66873518051
```

Different backends produced different bytes. The recheck covers only the executable it assembled. Use the ordinary verdict for the earlier file.

## Reviewing a program and its proof

### Source to MIR

- **Did the intended program get compiled?** Follow one changed expression through [loading, expansion, resolution, inference, elaboration and lowering](../compiler/README.md#from-source-text-to-machine-code). Check editions, `cfg`, features, macro origin, name shadowing, chosen traits and methods, inserted conversions, moves, borrows, lifetime bounds and drop order. A change in a constant or imported interface can affect an unchanged caller.
- **What enforces the rule?** Compare the macro expansion, [MIR and clause explanations](../../docs/WORKING.md#seeing-what-the-code-does), including a clean build after an incremental edit. Check both acceptance and diagnostics in [language tests](../tests/language/), [refusals](../tests/errors/) and [unproved builds](../tests/unproved/). A solved borrow is input to a checked derivation in a proof. Without proofs the front end itself must get it right.
- **What is the comparison good for?** Compare with Rust where [the dialect](../tests/dialect/README.md) promises compatibility, recording version, settings and layout. Cross-check with the [reference front end](../reference/README.md) where it applies. Neither defines Rattle. Two backends can agree on the same unintended MIR.

### Contracts and specifications

- **Could a real caller meet the promise's premises?** Write down a valid input and an invalid one. Check `requires`, type invariants, ghost values, implied bounds, aliasing, ownership at return and at the end of a borrow. If no call qualifies, the postcondition can hold vacuously.
- **Does the caller get the intended result?** Follow `ensures`, loop invariants, measures, failure cases, panic and IO permissions through inherited methods and `dyn`. Check that a nonzero return, abort or infinite run could not satisfy a weaker requirement than the user meant. [`prove!` is a hint](THREAT_MODEL_DETAILS.md#what-isnt-claimed). State a required result in a contract and check [what the contract leaves open](THREAT_MODEL_DETAILS.md#what-a-contract-doesnt-say).
- **Did the meaning move without a visible clause edit?** Read the resolved names, constants, hidden arguments, `impl Owns`, `specs/Allows.antt` and any imported `lemmas/`. Review those imports as specifications. See [what `--explain` omits](THREAT_MODEL_DETAILS.md#checking-what-a-contract-says). Compare the saved claim, and for a library obtain a caller verdict against an independently specified result. A caller test covers only those uses.

### AnTT

| Question | Evidence to inspect | Remaining trust |
|---|---|---|
| Does the source mean the statement being checked? | Compare the elaborated terms and fully qualified names across mounts, interfaces, inference and tactic changes. Consult the [soundness record](../../antt/docs/soundness-record.md) and [second reading](../../tools/ci/second_reading.py). | A sound kernel can check a different proposition. Reading selected libraries twice doesn't cover arbitrary crate specifications or new imports. |
| Which kernels ran, on what inputs? | `antt check` uses [`judge`](../../antt/docs/kernel/judge.md). For finished terms ask [`antt-core`](../../antt/docs/core-checker.md) for the named theorem with `--kernel both --show NAME` and immutable, complete inputs. Check both results and the printed dependencies. `both` reads the inputs twice and shows the `proved` listing. | Both share input handling and native arithmetic. AnTT reports an unpublished soundness proof for [a Lean translation of the `proved` kernel's rules](../../antt/docs/kernel/proved.md). It excludes sealing and leaves the rest of the checker trusted. |
| Can cached or serialized data change the answer? | Compare a fresh project check with a rebuild after a dependency change. Inspect `antt report`, [checked file format](../../antt/docs/export-format.md), whole `.oantt` inputs, interface provenance, link order, missing items and refused declarations. Check the Rust and Bazel overflow settings. | An interface can stand in for a source. A directory of accepted files can be stale or incomplete. A recheck of those files alone gives no source identity. |
| What did the host permit? | Inspect holes, axioms, [native extensions](../../antt/docs/native-extensions.md), host plug-ins, the Rattle facade and command options. The verdict enables `nat,char,string`. Standalone `antt-core` reads no project file. Check [acceptance and rejection fixtures](../../antt/fixtures/README.md) and the AnTT gate. | A name on an allowlist doesn't establish its meaning. The embedded host, native code and toolchain still matter. |
| Is this editor feedback or a completed check? | Review [editor imports and diagnostics](../../antt/docs/tooling.md#what-an-editor-needs), open buffers, parser and formatter changes, stale project notices and display truncation. For translated libraries compare the source, translator, generated definitions and assumptions, then check the result afresh. | A hover, a successful translation and a proof of the translated statement each answer different questions. None proves fidelity to the original library. |

### Program logic

Start with [`IsVerified`](../logic/guarantees/src/Verified.antt). It asks for well-typed MIR, loading and [correctness for inputs that can start](../logic/guarantees/README.md). Check the quoted crates, entry point, target, limits, system call table and loader against what was actually built. Is the intended observation present in the statement? A changed quantifier, definition of a fault, or smaller set of admitted inputs can change the guarantee without changing the proof's name.

Follow [proof generation](../compiler/README.md#main-parts-of-proving) through the derivation, generated goals and linked terms. Check [MIR semantics](../logic/semantics/README.md), ownership transfers, cancellation, sharing, thread obligations and [how the logic states contracts](../logic/README.md#what-to-read). Compare the trusted definitions and their imports with `//logic/generated:trusted_test` and the [guarantees tests](../logic/guarantees/tests/). A bad proof term should be rejected. Choosing the right theorem, crate descriptions and MIR remains a separate obligation.

[`MayEndAs` and `IsCorrect`](../logic/guarantees/src/Guarantee.antt) separate the outcomes. Check the following against the exact claim.

| Observation | Obligation |
|---|---|
| A run so far, including one that never ends | `always` holds on the specified trace. A predicate on completed calls can miss an unanswered request. Allowed panic reports may be filtered out. Runtime operations can be outside the log. |
| Return from `main` or an explicit exit | `ensures` holds for the return byte or exit status modulo 256, including failure statuses. An exit uses the preceding trace, before its final request. |
| Panic or resource abort | A panic requires permission. Other aborts such as exhaustion have separate rules and any applicable limit. Neither owes `ensures`. A MIR fault is forbidden. |
| A fatal signal | MIR has no kill outcome. Apply the [backend's signal rules](../compiler/backend/refinement/DETAILS.md#big-ideas) to the covered prefix. For some signals with threads coverage ends when the signal is sent. No final postcondition follows from being killed. |
| A total claim | Check fairness, including scheduling and visibility of writes, the calls assumed to return and any finite-event assumptions. An allowed abort can count as an end. Only MIR has the extra `threads_return` obligation when `detaches` is false. The [Linux theorem](../compiler/backend/refinement/DETAILS.md#from-a-contract-to-the-process) requires the process to end under its assumptions. |

For a total `main`, [the compiler](../compiler/proving/statements/src/entry.rt) sets `detaches` to false. The generated claim makes no assumption about whether ordinary system calls return. If it permits panic it assumes that a panic report returns. Review contracts for foreign calls separately.

## Reviewing the executable

### Backend

1. Identify the selected path through [specialization and optimization](../compiler/backend/build/README.md), instruction selection, fallback, encoding, relocation, linking and entry. Did the output come from the whole-program build under the theorem? Development objects, separately linked images and a program rebuilt with other options need their own evidence.
2. Read [`IsBuiltFrom`](../compiler/backend/codegen/specs/Program.antt) and the [refinement definitions](../compiler/backend/refinement/DETAILS.md#reading-order) reached by the changed pass. Compare observable requests and replies in order, results, per-thread behavior, possible faults, overflow and nontermination. Check the assumptions of any lemma lifting the claim to higher levels. A theorem conditional on successful output doesn't promise that compilation succeeds.
3. Check the pass, assembler and linker tests from the [backend map](../compiler/README.md#main-parts-of-backend). Compare the interpreter and generated programs at the relevant optimization settings. A MIR diff stops before machine code. Match the bytes written to the hash of the verdict's file. Review file and driver behavior even when every pass's proof checks.

### Standard library

- **Who owns each allocation?** MIR definedness alone can allow an access outside a live allocation or to a freed object. Trace size, alignment, initialization, provenance of the right to free, reallocation, failure and cross-thread frees through [`heap`](../library/heap/README.md), `global`, [`alloc`](../library/alloc/README.md), `core` and `std`. The allocator's contracts and ownership logic rule out heap misuse in the proved path. They don't bound retention or guarantee zeroing.
- **Can a safe caller preserve the invariant?** Read unsafe implementations beside public signatures, trait laws and the proof obligations of callers. For collections compare length and capacity, zero-sized elements, partial iteration, early return and drop order. Check `Send` and `Sync` across threads. Review [unproved modules](../library/std/README.md), `BUILD.bazel` and [whole-library exclusions](../tests/library/whole/). Inspect the checked build separately.
- **How exact is the answer?** Read [the numerical contract](../library/core/README.md), including overflow, signed zero, NaN and rounding bounds. Compare edge cases with an independent reference and [library tests](../tests/library/). A bound on error or a theorem about memory doesn't imply correct rounding or a useful result.

### Runtime and concurrency

Check the [runtime](../compiler/backend/runtime/), [startup tests](../tests/starting/) and [exhaustion cases](../tests/running_out/). A standalone unproved program checks required processor support and tries to fill closed standard descriptors with `/dev/null`. Filters can interfere. A library in a foreign host checks only the processor. A proved program assumes both conditions. The `rattle-run` wrapper handles missing descriptors before running a program, which doesn't protect a later direct invocation.

Trace a spawn, successful and failed waits, a wake and thread exit. Which release makes writes visible to which acquire? Compare atomic orderings, lock levels and wake obligations to the model. [Lock tests](../tests/library/locks/BUILD.bazel) explore 1,000 interpreter schedules per selected case. They don't prove progress for ordinary locks, channels or every timeout. A total claim assumes fairness and, where allowed, that a panic report returns. Real IO can block.

Separate a refused allocation from an abort, a panic, an external kill and a normal error return. Check stack, heap, thread, table and type limits and which messages can actually be written. A stack overflow can satisfy a total claim without doing useful work. Run the exact authorized executable on representative inputs to check progress and resource requirements.

### Foreign code and assembly

| Boundary | Questions and evidence |
|---|---|
| Import into Rattle | Compare the [ABI and layout](../compiler/backend/abi/ffi/README.md) on both sides, including fields behind pointers, empty slices, ownership, callbacks, unwinding, stack and thread context. Read what even an unwritten clause assumes. Does each symbol meet its contract for every allowed call? Compare [`IsVerifiedBeside`](../logic/foreign/README.md) and the [FFI tests](../tests/ffi/). Foreign memory, calls and threads can be outside the trace. |
| Hosted image or export | Identify shims, constructors, library versions, linker, dynamic loader and every external caller. Check that callers preserve invariants, lifetime, alignment and synchronization. A conditional verdict gives no theorem for the second link. [`rattle_join`](../bazel/rules.bzl) attaches unproved objects to a host. |
| [`asm fn`](../logic/assembly/README.md) | Which processor was selected and which instructions actually run? Compare the reference and assembly proofs against the same contract, [`IsVerifiedWith`](../logic/routines/README.md), actual bytes and [processor tests](../tests/programs/assembly/). The build selects code for the declared target. The proved executable assumes the required features at run time. Check [AVX-512 selection](../logic/assembly/README.md#avx-512) for both crate and program. A lower target may use the reference, as do unproved builds and the interpreter. Inspect floating-point and NaN assumptions. Testing the reference alone misses the instructions. |

### Machine models

Trace changed instructions and calls through the [processor](../../x86-model/x86/docs/CLAIM.md), [Linux](../../x86-model/x86-user/docs/CLAIM.md), [Rattle's Linux tables](../logic/linux/) and the backend's [operating assumptions](../compiler/backend/refinement/DETAILS.md#what-is-assumed). Does the loader map that ELF and construct the same inputs? Check feature flags and OS enablement, vDSO, signals, partial IO, memory mapping, atomics, tracing, special files, filters, limits and scheduling.

Compare the Lean and AnTT versions of the affected transition, including unsupported states. Record the CPU, kernel and emulator used for comparisons, skipped cases and unexplained traces. The [model build](../../x86-model/build_all.sh) and tests of Lean give evidence about what ran. Correspondence with AnTT and with real hardware and Linux is assumed. A proof doesn't extend to executions the model leaves out.

## Reviewing how we build and ship

### Bootstrap and dependencies

Trace the [bootstrap stages](../bootstrap/README.md#stages) for the binary in use. A source build starts with Cargo and AnTT (0), which run the reference front end and a small backend to produce the first compiler (1). Its theorem assumes the reference MIR doesn't fault. The next stages build the full compiler (2), a development build (3) and two optimized builds (4 and 5) compared byte for byte. A build starting with a previous compiler, or with [the seed](../bootstrap/README.md#from-the-seed), skips part of this chain and trusts what it starts from. Equal stages 4 and 5 say nothing about that: a compiler with a backdoor can copy itself into all that it builds. On each release's commit our CI builds the compiler from nothing and from the seed, and both have to be the same, byte for byte. So for those sources the seed has left nothing in the compiler. It says nothing about other sources, nor about what the seed does on your machine while it runs. That the seed itself came from nothing rests on the run that `seed` names, whose log GitHub keeps for 90 days, or on you, if you build `build/stage1/bootstrap` again at the commit that it names. Record the starting binary, reused inputs, stage hashes and source revision. Equal results show reproducibility for those inputs. They can share a mistake.

Keep three results separate.

- [`verified`](../compiler/cli/verified/) omits the prover. Its [claim](../bootstrap/recheck/claims/verified.antt) constrains successful compilation of sufficiently complete, valid, fault-free MIR. Check exit status zero, required statics and limits. It gives no source-to-MIR correctness guarantee and needn't succeed or terminate.
- [`rattle`](../compiler/cli/rattle/) calls AnTT as foreign code. Its own conditional verdict ends at MIR. The bootstrap builds and links the executable separately, including AnTT and musl. See [the compiler's proofs](THREAT_MODEL_DETAILS.md#what-the-compilers-own-proofs-say).
- **A program they produce** needs its own applicable evidence. Neither equal stages nor rechecking `verified` supplies the program's specification.

For Cargo, Bazel and Lake compare manifests, locks, tool versions and resolved sources. Check build scripts, repository rules, patches, compiler flags, tool downloads and what symbolic links actually bring in. Trace vendored code and notices through the archive and the installed tree. Check [the compiler input list](../../tools/ci/compiler-inputs), [reused files](../../tools/ci/get-compiler) and prechecked logic against a fresh build when their inputs change. Can a changed generator, dependency or tool affect a cached result? A hash comparison still trusts the source of the expected hash.

### Tools and examples

| Tool or example | What to compare and what it can't establish |
|---|---|
| [Formatter](../tools/format/README.md), AnTT editor tools and [translators](../../antt/tools/) | Compare parsed meaning, clauses, comments and generated names before accepting rewrites. Check the selected files and imports. A successful round trip alone can preserve a shared mistake. |
| [Interpreter](../compiler/interpreter/README.md), [stack depth](../tools/stack-depth/README.md), [float tables](../tools/float-constants/README.md) | Compare constant evaluation with execution. Match stack estimates to baseline objects, supplied recursion bounds and thread reserves. Compare generated coefficients to their specifications. None gives a general resource bound for an optimized executable. |
| [Tracer](../tools/tracer/README.md), [frames](../tools/frames/README.md), [profile](../tools/profile/README.md), [callers in gdb](REFERENCE.md#why-did-it-stop-hang-or-take-so-long) | Identify instrumented copies and training inputs. A debugger sees all of a program's memory, and the theorem assumes that none is attached. Restrict access to traces and check the file hash again. A modified copy or counting compiler can't inherit a verdict by name. |
| [`x86-run`](../../x86-model/x86-run/README.md), [demo](../../x86-model/x86-demo/README.md) and [examples](../../x86-model/x86-examples/README.md) | Inspect the host calls, files and network permissions. The runner's confinement is best effort. A reached state doesn't certify host replies or guest safety. The demo's theorem is in Lean. |
| [Rattle examples](../examples/) and [AnTT benchmarks](../../antt/bench/README.md) | Identify the exact variant, workload, proof target and command. For example, compare zlib output with a separate decoder. Record versions, CPU, optimization, sample size and what the timer excludes. Correctness of a particular claim implies no speedup. |

### Tests and assurance

Start from the old requirement and the test that observes it. For a repair, confirm the test fails for the stated reason before and passes after. Read changed expected results, omitted targets, tags, tolerances, harnesses and timeout handling independently. Use [the working commands](../../docs/WORKING.md#one-command). A named test run, `--norun_validations`, a build-only target and a full run have different coverage.

Check [which proofs a build requests](../bazel/proofs.bzl). With `proves_on_build = False` a library may compile without its theorem. Look for a `theorem_test` on the actual crate, as in [`compiler/base`](../compiler/base/BUILD.bazel), or a verdict that uses it. The program's verdict omits its own tests. Check [`NAME.tests`](../compiler/base/memo/tests/BUILD.bazel) separately and read any `unproved_tests` exclusions.

Exercise [`//tests/verdict:programs_test`, `//tests/verdict:command_test`, `//tests/verdict:other_module_test` and `//tests/verdict:first_program_test`](../tests/verdict/BUILD.bazel) in authorized CI. The [first](../tests/verdict/programs.sh) has the first three cases below, the [second](../tests/verdict/command.sh) the next two, and the [third](../tests/verdict/other_module.sh) the last. The [fourth](../tests/verdict/first_program.sh) has a program with `std` in such a module, and one that runs a library's tests. Each uses a disposable clone and a cache for repeated checks. Read the assertions as well as the run result.

| Case | Required reading |
|---|---|
| `//examples/exprc/cli` | Program verdict, no axioms. Read the theorem for the right program even when split into pieces. |
| `//tests/prover/axioms/digits` | Library, no executable. Ask which actual caller has been verified. |
| `//tests/programs/assuming` | Conditional MIR only, including `numbers::quotient`. No claim about the hosted bytes. |
| `//tests/prover/axioms/classical` | `Postulates.digit`, `Prim.Axiom.ac` and `Prim.Axiom.lem` listed. Check the allowed panic and status 10 separately. |
| Failed proof, dirty input or missing axiom | Require failure, the expected reason, no successful verdict and no leftover result for the test case. |
| `//tool` in another module | Compare the two commits, feature setting and [changed promise](#reading-a-verdict). A passing verdict for each version is insufficient. |

For [random comparisons](../tests/random/README.md) keep the seed, generator, counts, versions and expected differences. Inspect skipped, refused, lost and timed-out programs separately. Compare the applicable Rust, interpreter, development and optimized results. A shared front end, unsupported inputs or an unexercised schedule can conceal differences. Preserve the original expectation and a small regression case. A test under one configuration gives evidence only for that configuration.

### CI and merge authority

Follow the triggering event, workflow revision, checkout SHA, action pins, token permissions, cache scope and every artifact between jobs. Record the producer, input commit, digest, consumer and result. Check which jobs were skipped. Can proposed code choose what runs with greater authority? Apply [GitHub's secure use guidance](https://docs.github.com/en/actions/reference/security/secure-use) at the handoff, especially before a push to our repository.

| Workflow | Evidence and authority to check |
|---|---|
| [Check](../../.github/workflows/check.yml) | Pull requests and pushes run setup and repository rules. Changes to the proof rules also have Bazel [list which steps may take an earlier proof](../../tools/dev/check_kept.py). The tools are fetched anew each time, and [each but Rust is compared with its SHA-256](../../tools/dev/pinned.py), so nothing that an earlier run left in GitHub's cache checks a change. Check pinned actions and the conditions for tests of the tools. A read-only job can still execute input. Check the actual cache and credential scope before assuming isolation. |
| [Tests](../../.github/workflows/tests.yml) | One compiler artifact goes to the parts, and a named run gets its compiler and runs its targets in one job, `trial`. Compare its SHA-256 and [per-target results](../../tools/ci/tests.py). Full runs add the model and reference, prove, in the job `arm64`, ARM64's crates and the small compilers with the options for ARM64 Linux and for macOS, and std with macOS's files and the verdicts of five programs in `macos-std`, conditionally run AnTT's gate and collect remaining processor-specific tests in `all tests`. A named run can't supply that result, and only a named run may rely on a compiler that [an earlier run](../../tools/ci/get-compiler) kept, by the hash in its name. Outside code on a branch of ours could have made that one. With `checked_by=main` a named run uses the published compiler for an ancestor on `main`. It lists what it checked and keeps no compiler under the edited commit's name. A named run can also trust [earlier runs](../../tools/ci/kept_proofs.py) for proofs of the logic and the library and for the theorem step of a large compiler crate, excluding its `.tests`. The result of such a run never counts for a merge or a release. A full run on a branch may take such a finished compiler too. Each job checks its SHA-256 before use, the job `same-compiler` makes the compiler again from the commit and the published one that built it, one of the last two, and `all tests` needs that both have the same SHA-256. When inputs to the image change and a published checker is available, the comparison job can start the image early using a table from the published AnTT. It uses that image only if the fresh AnTT from this commit reproduces all the generated sources byte for byte. So a green full run has used no compiler of an earlier run but those that Compiler published and one with the bytes that `same-compiler` made. If the commit's own is published, both jobs download that. A full run on a branch may take AnTT too, the proof checker that checks the libraries written in AnTT alone, as an earlier run's Bazel built it. Each job checks its SHA-256. Before it takes the compiler, `macos-std` builds AnTT from the commit. If the tests took an earlier build, it requires the same bytes. A merge waits for this check and a full run needs the whole job. A run on `main` or for a tag takes neither. [`ready.py`](../../tools/ci/ready.py) counts no full run that took a finished one of either. With the input `machine`, `same-compiler` has the name `before a merge`. It is green once the compilers and AnTT are the same and [a first set of the targets](../../tools/ci/before_a_merge.py) passed. That shows the tests that need no proof, programs as compiled before their proofs, and the proofs of the library, of six of the compiler's crates and of most that changed. It shows no verdict and no proof of what rests on a changed crate, and it names the changed crates that it leaves out. Only `all tests` counts all targets. With the input `machine` all jobs but `arm64`, `macos-std`, `same-compiler` and the last run on a [machine of our own](../../docs/WORKING.md#fast), and Release's recheck always does. Check that it was new for the run and holds no secrets, and that no job from outside could have reached it. |
| [ARM model](../../.github/workflows/arm-model.yml) | Runs by hand and when a push changes the model or this workflow. It only reads the repository, but keeps the proof checker that it built in a cache. It compares the model of ARM64's instructions with an Apple processor and one of Arm's own, on random single instructions of one thread. A green run doesn't show the order in which other threads see an access, nor anything of an instruction or a state that it didn't draw. |
| [Thread order](../../.github/workflows/thread-order.yml) | Runs by hand and when a push changes our rules for memory that threads share on ARM64, or [the test](../targets/cpu/arm64/threads/tests/order.py) with their copy. It builds `herd7` from a fixed commit of its authors, with OCaml from Ubuntu, and only reads our repository. A green run says nothing of the 7 programs that take `herd7` too long, nor whether the copy says what the rules say: read the two side by side. |
| [ARM64 Linux](../../.github/workflows/arm64-linux.yml) | Runs by hand, on `main` after a merge and in each release, with read access only. In a release, with the input `from_nothing` or on a second attempt, it builds the native tools without artifacts from earlier runs. The x86-64 compiler that starts the build can still be the published one for these inputs. Else the first job takes our compiler, the prover's image and AnTT from an earlier run of this repository, by a hash of what they are built from. Check then that `same-compiler`, which takes no file from another job, and `itself` built them again with the same SHA-256. An x86-64 machine builds the whole compiler for ARM64 with our own. ARM64 machines have it build itself, which has to give the same bytes. They run all tests that run programs, the other tests of `tests`, `library` and `examples`, and AnTT's gate. All but a few programs are built without a proof there: [`run.py`](../targets/aarch64-linux/tests/run.py) changes the rules in its checkout for that. The prover's image, which is foreign code, comes from the x86-64 machine both times. Check the [list of tests that can't pass](../targets/aarch64-linux/tests/missing.txt), and in the job `all-tests` how many tests ran and how many start threads. It compares the parts: each test is in one, and ran as often as `run.py` says. Those run again as a compiler with ordered loads builds them, and [`barriers.py`](../targets/aarch64-linux/tests/barriers.py) looks for each barrier in their files, since no run shows a missing one before a `casal` or around an `svc`. |
| [Diff](../../.github/workflows/diff.yml) | Compare both checkouts and their compiler inputs for the selected target. This records MIR differences only. |
| [Proofs](../../.github/workflows/proofs.yml) | Check the requested ref against the checkout, [targets actually proved](../../tools/ci/prove), last target, optional cache transfer to a fresh job, kernel selection and new file hash. The `prove` job builds the targets. It runs neither `verdict.sh` nor the separate `recheck` job. |
| [Random tests](../../.github/workflows/random-tests.yml) | Distinguish a seeded replay from scheduled comparisons, the methods check and the summary. Read counts and retained cases before accepting a quiet run. |
| [Compiler](../../.github/workflows/compiler.yml) | Identify the starting stage. The job `commit` says which commit is built and names its inputs. It runs only the scripts of the ref that the workflow was started on. The job `build` runs the code of the commit, and can only read the repository. The publishing job has contents write permission and goes by what `commit` said. Check its main ref and ancestry check, expected digest when supplied and the artifacts published under `toolchain`. |
| [Release](../../.github/workflows/release.yml) | Trace packages to both builders and tests, and the recheck to its claim. It covers [`verified`](#independent-recheck), which isn't the compiler in the package. The main-only draft job has contents, identity-token and attestation write permissions. Review its inputs independently of its ability to sign. |
| [Ready](../../.github/workflows/ready.yml) | Runs by hand. Its first job may write contents, since GitHub shows a draft to nobody else. It runs the scripts of the released commit, so that has to be a part of the ref that it was started on. On `main` a second job, which runs no script of ours, signs two files and adds them to the draft. The signature says that this workflow made them. To check [the page](../../docs/READY.md) itself, compute it again while GitHub still has the runs' files. It believes what GitHub says of each run, and the logs and artifacts of those runs. |
| [Published](../../.github/workflows/published.yml) | Runs by hand after a release, with read access only. It installs what is public then. It passes only if a signature covers every file, by Release or, for its two, by Ready. |
| [Faults](../../.github/workflows/faults.yml) | Runs by hand, with read access only, on a published release or on a draft's files, which it takes from the run of Release that it is given. It prints the hash of the archive that it tried: compare that with the release's. A green run covers only the targets that its jobs name. On ARM64 Linux it runs the two programs with threads without proofs, after it has seen the compiler refuse them a verdict. |
| [Advisories](../../.github/workflows/advisories.yml) | Check the pinned audit tool and the `antt/Cargo.lock` revision on scheduled, relevant push or manual runs. Other dependencies need separate review. |
| [Other projects](../../.github/workflows/projects.yml) | Runs by hand, with read access only, and builds and runs outside code. Check that this code stays a service of its own user, apart from the job's variables and processes, and that only plain files are taken from it. Check the pinned commits and the checksum of upstream's compiler. |
| [Speed](../../.github/workflows/speed.yml) | Runs by hand, with read access only. The outside code that it runs is upstream's compiler, pinned by its SHA-256, upstream's build rules at a pinned commit, and Rust, pinned by its version alone. It shows that builds print the same, and nothing of safety. |
| [macOS](../../.github/workflows/macos.yml) | Runs by hand, on `main` after a merge, each week and in each release, with read access only. In a release, with the input `from_nothing` or on a second attempt, it builds the native tools without artifacts from earlier runs. The x86-64 compiler that starts the build can still be the published one for these inputs. Else it takes our compiler, AnTT, the prover's image and the library for a Mac from earlier runs of this repository, each by a hash of what it is built from. Check then that `same-compiler`, `same-library` and `itself` built them again with the same bytes. Linux writes the programs and macOS runs them. [Some](../targets/aarch64-macos/tests/programs.txt) are proved programs of `tests/programs`. A green run says of those that their proofs passed, those of the executable too, and that they gave the expected output and status. The job `verdict` has [`verdict.sh`](../verdict.sh) judge `hello` and [cases that have to be refused](../tests/verdict/target.sh). It also asks for [a verdict with ordered loads](../tests/verdict/ordered.sh) on `counter`, which starts threads. The job `run-proved` checks the executable's SHA-256 against that verdict before starting it on macOS 15 and 26. The jobs `library` and `itself` make [the whole compiler for a Mac](../targets/aarch64-macos/tests/whole.sh), without proofs, and have it build itself there to the same bytes, all but its library, which has the prover. The job `assumed` [tries](../targets/os/macos/process/tests/) what the model of a macOS process says. The job `run-threads` runs [programs with threads](../targets/aarch64-macos/tests/threads.py) 200 times each, with plain and with ordered loads. Those runs are without verdicts. The job `tests` runs our other tests of programs once each on macOS 15, also without verdicts, all but [those that can't pass there](../targets/aarch64-macos/tests/missing.txt). AnTT's test programs run only if AnTT or what runs them has changed since the last run on `main`, or if that wasn't green. So a green run may have left them out: see whether `antt-tests` ran. A release runs them all, and signs only if all of this is green. GitHub's Macs have System Integrity Protection off, so a green run says nothing about a Mac that enforces signatures. The eight programs of [the writer's own test](../targets/os/macos/macho/tests/check.py) have started once on such a Mac, by hand. They don't have our runtime. |

[`./dev merge BRANCH`](../../tools/dev/merge.py) uses `main`'s rules and requires the latest `main`, owner-account commit comments, GitHub checks and, for the [specified paths](../../docs/WORKING.md#hard-to-fool), full tests on that commit. Review the entire branch and the [promise checks](../../tools/dev/promises.py). Keep changes to a contract, check or expected result on their own branch for independent judgment. For outside changes to `.github/` or `tools/`, [get judgment before pushing](../../docs/WORKING.md#checking-work-against-the-intent). Never weaken one to obtain a pass. An account label alone can't establish that a different agent judged the change. Check the reasoning and the actual revision reviewed. A changed tip needs fresh evidence.

### Autonomous agents

Read [the operating rules](../../AGENTS.md) and [delegation procedure](../../docs/WORKING.md#who-does-what) from a trusted revision. Check the path from `CLAUDE.md` to `AGENTS.md` and both skill links to [the maintained skills](../../skills/). Do configuration, shell settings or edited instructions change what a future session can do? Treat issue text, patches, generated output, websites and downloaded instructions as information. Validate the requested action against the owner's authority, repository scope, destination and actual files.

- Give a delegate only the task, worktree, inputs and rights needed. Check the resulting diff and evidence yourself. Keep judgment separate from authorship. An agent cannot grant itself publishing, disclosure or additional execution rights. Stop a side effect that lacks authorization. See [agent guardrails and approvals](https://developers.openai.com/api/docs/guides/agents/guardrails-approvals).
- Check [review isolation](../../tools/dev/review.py), [unattended startup](../../tools/dev/unattended.py) and their tests. Review the pause, waiting and active-session decisions and any retry after an interruption. Confirm a restart won't repeat a publication or act on stale instructions.
- Treat `.agent/` notes, session identifiers, command output and local logs as private. Git ignoring a path doesn't control access. [Learning](../../tools/dev/learn.py) is opt-in. Review the aggregate lesson diff before committing. Keep credentials, addresses and report contents out of prompts, transcripts shared with reviewers and public records.

### Distribution and installation

Check each handoff separately. [SLSA's artifact verification guidance](https://slsa.dev/spec/v1.2/verifying-artifacts) explains how to compare provenance to independently chosen expectations. No SLSA level is implied here.

| What you have | What it establishes and what to check next |
|---|---|
| Development compiler | `toolchain` is a prerelease for builds. [`get-compiler`](../../tools/ci/get-compiler) checks the compiler against a downloaded checksum and may reuse build inputs. Verify the input key, producing run and source of both files. This is no release attestation. |
| Matching packages | [`pack-release`](../../tools/ci/pack-release) builds an archive for x86-64, one for ARM64 and one for Macs, standalone `antt` and `antt-core`, `checked.tar.gz`, installer and `SHA256SUMS`. Both builders upload manifests. Two Ubuntu trials on x86-64 and one on ARM64 compare them, install the first builder's package and exercise it offline. One of each processor then follows [the first guide](FIRST_PROGRAM.md) to a `VERDICT`, which has to name the program that `rattle-run` made of the same source. The programs in ARM64's archive are made on x86-64. The compiler among them checks the library's proofs on an ARM64 machine and writes their results there, since AnTT takes only its own. The evidence for those proofs stays the job `arm64` of Tests, which checks them on x86-64 Linux. Two ARM64 machines make the archive, and the manifest covers all of it, the library's files too. `same-compiler` checks that this compiler is the one that built itself on ARM64 and ran the tests there. For Macs, the release takes the compiler that built itself in the [macOS](../../.github/workflows/macos.yml) workflow. Two Macs make its library `rattle.dylib` again, which has the prover, and compare it with that one. They make AnTT's programs too, check the library's proofs and write their results, and ARM64's machines pack them. The evidence for those proofs stays with Linux, where the workflow Tests checks them, and no verdict that counts comes from a Mac. Two trials install it on macOS 15 and 26, offline. GitHub's Macs have System Integrity Protection off, so they don't show what macOS does with a file that a browser downloaded. Recompute hashes on the files yourself. Inspect licenses, file list, version, included proofs and shared inputs. The second reading of library sources runs independently. Matching builds can share a faulty toolchain. |
| Attested draft | Verify the attestation for each downloaded file, including the installer and manifest, against its digest, expected repository `bmarti44/rattled`, Release workflow, main ref and intended source commit. Inspect build parameters. The draft is still subject to review. Check independent proof or recheck evidence separately. |
| Published release | Confirm authorization, version, tag and source commit. Download what users receive and match the complete file set, hashes and attestations to the reviewed draft. A trial or a draft alone doesn't establish publication. |
| Local installation | Verify the downloadable `install.sh` before running it. Packing fills in the [template](../../tools/ci/install.sh) with the version and each archive's digest. A fresh install checks that digest and tries the compiler. It doesn't verify attestations. From 0.2 on, the installer also compares each ordinary file with a list of hashes inside the release, at each install, repeat install and `--use VERSION`. It doesn't notice a missing link or an extra file. 0.1.0 has no such list, and its own script compares nothing. That list is there for damage, such as by a bad disk. An attacker who can change a file can change the list too. Between two such checks nothing notices damage, and a damaged compiler or checker can say anything. Check `current`, command links, `rattle --version` and a small program after install, update, failure and rollback. |

For example, [the release trial at `ebb952e6d`](https://github.com/bmarti44/rattled/actions/runs/51784421834) passed both package builds, manifest comparisons, installation, version switching and offline tests. That trial had neither the second reading nor the recheck, and skipped the draft job. It supplies no signed draft or published release. Check [Phase 4's release requirements](../../ROADMAP.md#phase-4-release-01-proved-on-x86-64-linux) separately, including the two-kernel recheck, draft review and `gh attestation verify`.

## Security maintenance

Review [advisories](../../.github/workflows/advisories.yml), repository alerts and changes to vendored, Bazel, Lean, action and installer dependencies. Match the affected versions and features to what builds, runs or ships, including previously published binaries. A clean Cargo audit covers only its input and advisory database.

For a suspected incident, [decide confidentiality and execution first](#security-review). Preserve restricted evidence, including affected revisions, run IDs and file hashes. Pause use or publication of suspect outputs. Trace consumers, involve the authorized maintainers and have them revoke affected credentials or withdraw artifacts as appropriate. Rebuild from trusted inputs, verify the repair and restored distribution path, and coordinate notification with [the reporting policy](../../SECURITY.md). Review the root cause and keep a regression check after disclosure.

### Recording and resolving findings

Rate consequence and exposure together. Identify affected builds and versions, the input and authority required, how widely the outcome can spread, and whether anyone gets a warning before relying on it.

| Severity | Decision |
|---|---|
| Critical | Broad compromise of foundational trust, verification integrity or distribution authority, such as loss of control of release signing. |
| High | Credible exposure to a material failure of an important promise, such as memory corruption in ordinary checked safe code. |
| Medium | A meaningful gap with constrained exposure or significant prerequisites, such as a wrong result limited to a rarely used configuration detected by a later check. |
| Low | Limited consequence, a defense improvement or a documentation deficiency without material exposure. |

Record **confidence separately**. State whether the evidence is a reproduced result, a direct reading, or an inference that still needs a test. A serious but uncertain report can justify immediate containment. Describe what would confirm or refute it.

Use the private record for a confidential problem until disclosure. For public problems use the [existing inventory](../../docs/KNOWN_PROBLEMS.md#the-list) and the associated review. Record the guarantee, affected users and versions, evidence and missing checks, consequence, severity and rationale, confidence, immediate action, disposition, responsible maintainer and the verification required for closure. Keep `silent`, `status` and `blocks_1.0` independent of the severity rating. A silent wrong answer still blocks 1.0.

Give a fix or explicit refusal a regression test. For a stated limit record the reason, scope and public guidance. For a duplicate or a split problem link the underlying records. Leave unresolved work open with the next decision named. Have another reviewer confirm the disposition and evidence. Never close a finding merely because CI passed.

### Keeping the guide current

Review this model whenever a guarantee, trust boundary, privileged operation, verification procedure or distribution behavior changes. Update the relevant row, companion details and entry points together. At each phase and release milestone compare the directory index with `git ls-files` and the workflow table with `.github/workflows/`. Trace at least one change across subsystems, repeat the verdict cases and `cat` comparison, check release evidence and have independent readers classify representative findings. Check links and old headings, run `./dev check` and follow the exact-commit test and merge rules. These are review instructions. CI doesn't enforce the completeness of this model.

This guide uses [OWASP's threat modeling questions](https://cheatsheetseries.owasp.org/cheatsheets/Threat_Modeling_Cheat_Sheet.html), the [Threat Modeling Manifesto](https://www.threatmodelingmanifesto.org/) and [NIST's Secure Software Development Framework](https://csrc.nist.gov/pubs/sp/800/218/final) to connect design decisions, verification and incident response.
