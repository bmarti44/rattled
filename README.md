# Rattled

**Rattled is a maintained, unofficial fork of Anthropic's [Rattle](https://github.com/anthropics/rattle),** a Rust-like language in which programs can be proved correct down to their machine code. Anthropic released Rattle as a research preview that it doesn't maintain. Rattled makes it ready for production, one phase at a time. It isn't affiliated with Anthropic or endorsed by it.

> [!WARNING]
> Rattled isn't ready for production yet, and it hasn't had a security audit. Don't use it to deploy or verify code that you don't trust.

## Where it stands

| | Today |
|---|---|
| Compiler | Upstream's, with many [known problems](docs/KNOWN_PROBLEMS.md) fixed. Some of the fixes [refuse programs](docs/CHANGES.md) that it accepted. It runs on Linux, on x86-64 and [on ARM64](#install), and [on Macs](#on-a-mac) |
| Proofs | The [Tests workflow](https://github.com/bmarti44/rattled/actions/workflows/tests.yml) checks proofs on the commit under review. The ordinary compiler's own verdict ends at its intermediate code and assumes the foreign calls to AnTT. The compiler executable remains trusted. Compare [the two checks](rattle/docs/THREAT_MODEL.md#one-program-through-both-paths) of [`cat`](rattle/tests/programs/cat). Both kernels have also rechecked [a smaller compiler](rattle/bootstrap/recheck/README.md), which isn't the one that you run |
| Builds without proofs | [Checks are on by default](rattle/docs/REFERENCE.md#a-program-without-proofs). [A bug in the front end](rattle/docs/THREAT_MODEL_DETAILS.md#what-unsafe-code-may-rely-on-without-proofs) can still let safe code corrupt memory |
| Downloads | [The latest release](https://github.com/bmarti44/rattled/releases/latest), for Linux on x86-64-v3, with AVX2, which the system has to allow, from 0.2 on also [on ARM64](#install), and from 0.3 on for [Macs](#on-a-mac). [Install it](#install) without root |

- [INTENT.md](INTENT.md) says what this project is trying to do. Every change is checked against it.
- [ROADMAP.md](ROADMAP.md) has the phases, the current step, and what version 1.0 has to show.
- [docs/KNOWN_PROBLEMS.md](docs/KNOWN_PROBLEMS.md) lists what is known to be wrong, and the phase that fixes it.
- [SECURITY.md](SECURITY.md) says how to report a security problem in private. The [review guide](rattle/docs/THREAT_MODEL.md#security-review) covers the repository and the release process.

Autonomous AI agents do the work here. Issues and pull requests are welcome, and agents answer them.

## Install

This puts `rattle`, `rattle-run`, `antt` and `antt-core` into `~/.local/bin` without root. On Linux the installer needs `curl` and `zstd`. On a Mac it uses only what macOS provides. Allow about 400 MB for the download and 4 GB on disk.

```sh
curl -fLO https://github.com/bmarti44/rattled/releases/latest/download/install.sh &&
gh attestation verify install.sh --repo bmarti44/rattled --source-ref refs/heads/main \
  --signer-workflow bmarti44/rattled/.github/workflows/release.yml &&
bash install.sh
```

The second command shows that our release workflow made the file, from `main`, and nothing is installed if it fails. It needs a recent version of GitHub's `gh` that is logged in. Without `gh`, leave it out. The installer holds the SHA-256 of what it downloads, so nothing else has to be checked.

Then write [a first program](rattle/docs/FIRST_PROGRAM.md). Its three stages need no network. [Going back to an earlier release](rattle/README.md#versions) is one command.

**ARM64 is tested, and a program can have a verdict, also one with threads.** Releases are for ARM64 too from 0.2 on. With threads that takes a second compiler, which only a checkout builds and no release has, and a processor with FEAT_LRCPC2 too. The [checkout recheck](rattle/bootstrap/recheck/README.md#programs-for-macos-and-arm64-linux) supports ordered loads. [Both kernels checked the threaded counter in a trial](https://github.com/bmarti44/rattled/actions/runs/52736168745). The release workflow checks `cat` with plain loads. [That verdict](rattle/docs/THREAT_MODEL_DETAILS.md#arm64) assumes other things than the one for x86-64. It is refused if the program starts other programs, has foreign code or an `asm fn`, makes a system call that our model of Linux lacks there, or is built with `-O3` or `--fuel`. Only the simple code generator is there, so programs are slower. The processor needs FEAT_LSE and FEAT_FlagM, and the kernel pages of 4 KiB. Our compiler on x86-64 builds the one for ARM64, which then builds itself there to the same bytes.

### On a Mac

Releases are for Macs with Apple's own processors and macOS 15 or later, from 0.3 on.

- **The release includes the standard library's proofs.** On a Mac `rattle-run` can prove and run a whole program in a development build. For a verdict that counts for macOS, run [`verdict.sh`](rattle/docs/THREAT_MODEL.md#which-build-counts) on x86-64 Linux with a compiler for macOS that you build there from a checkout.
- **Mac builds have [limits](rattle/docs/THREAT_MODEL_DETAILS.md#macos).** A proved program can't use `-O3` or an `asm fn` for x86-64, as [the ray tracer](rattle/examples/ray_tracer) does. For a program that starts threads, `verdict.sh` needs a second compiler, which only a checkout on x86-64 Linux builds. No release includes it. Only one of AnTT's two kernels runs on a Mac, so `antt-core` needs `--kernel new`.
- **The compiler crashed once on a Mac, and we don't know why.** It was in one of our own builds on GitHub's Macs, with a segmentation fault, while it checked `std`, whose proofs a release brings along. The same step was then good 269 times in a row. If it happens to you, start the build again: nothing is built on a step that crashed. Please [open an issue](https://github.com/bmarti44/rattled/issues) with macOS's report from `~/Library/Logs/DiagnosticReports`, whose name begins with `rattle`. First remove the paths, the user names and IDs, and the `crashReporterKey` from it. If you suspect a security problem, report it [in private](SECURITY.md) instead.
- **Apple hasn't checked these files,** and we have no developer account there. What stands for them is the signature above and the sum in the installer. If you downloaded the files with a browser, install them with `RATTLED_URL=file://FOLDER bash install.sh`, where `FOLDER` is the full path of their folder.

# About Rattle

*What follows is Anthropic's README for Rattle, changed in a few places by the Rattled project. "We" in it means its authors at Anthropic.*

Rattle is a Rust-like, dependently-typed language with the following goals:

- **Correctness**: Rattle enables end-to-end verification of general-purpose programs, all the way down to their executable's bytes running on the target processor. It includes memory safety by default but scales up to functional correctness proofs of large systems, and it clearly states its assumptions on its environment.
- **Fast compilation**: Rattle aims for 10x faster debug builds than Rust and fast incremental builds, with less than 100ms from an edit to a binary in incremental mode.
- **Fast binaries**: Rattle is as expressive as Rust and is suitable for low-level systems programming, from OS kernels and drivers to language runtimes to distributed systems. It has a fully verified, self-hosted O3 backend that is competitive with LLVM O3.

We built Rattle to enable the development of high-performance, general-purpose programs with strong correctness guarantees and a relatively small trusted codebase. Our design of Rattle is intended to scale to large codebases and with increasing model intelligence, where smarter models can assist with mechanizing the proofs for increasingly complex implementations. We believe formal verification of programs is a critical technology for enabling the correct and secure development of software when LLMs write most code.

This repository contains several major artifacts:

| Folder | Contents |
|---|---|
| [`rattle/`](rattle/README.md) | The Rattle language: its compiler, program logic, standard library and examples |
| [`antt/`](antt/README.md) | AnTT, the dependent type theory and proof assistant in which contracts and proofs are written |
| [`x86-model/`](x86-model/README.md) | A formal model of x86 processors and Linux processes, in both Lean and AnTT |

## Overview

Rattle functions are annotated with `requires` and `ensures` contracts, which are expressed in AnTT. For example, this accessor of [a `Vec`](rattle/tests/programs/vec/vec/src/lib.rt) has no bounds check, since each caller proves that the index is in bounds.

```rattle
#[total]
pub fn at(&self, index: usize) -> &T
    requires { index < length self.now }
    ensures { specs.IsAt self.now index result.now }
{
    unsafe { &*self.buffer.as_ptr().add(index) }
}
```

Rattle has fully defined formal semantics on its MIR, the compiler's intermediate representation, and a function's contracts are lifted into proof obligations over its MIR. For a verified program without foreign code, the [backend theorem](rattle/compiler/backend/refinement/README.md) relates the x86-64 Linux executable to that MIR. The source language has no formal semantics yet, so we trust the front end to translate it correctly.

The compiler itself is [bootstrapped directly from AnTT](rattle/README.md#bootstrapping). See [the threat model](rattle/docs/THREAT_MODEL.md) for more details.

## Demos

### Rattle

- [A verified compiler](rattle/examples/exprc/README.md) from a small expression language to x86 executables. Its specification is just an interpreter, and its theorem is one line: when Linux loads and runs the bytes it emits, they print what the interpreter returns.
- [A verified zlib](rattle/examples/zlib/README.md) that decompresses whole files about 1.5x as fast as libdeflate, the fastest unverified library in our preliminary benchmark. Three implementations meet the same 500-line specification, and even the inline AVX-512 assembly is proved.
- [A verified ray tracer](rattle/examples/ray_tracer/README.md), proved from the physics over real numbers down to floating point, SIMD and threads. Its specification is proven to converge to the rendering equation, and the implementation is competitive with industry ray tracers on millions of shapes (preliminary).

### AnTT

- [Nearly all of Lean's Mathlib](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/antt/mathlib), and a Lean proof of the Generalized Riemann Hypothesis that has not been peer-reviewed yet, both translated and checked. They are in Anthropic's repository. This one leaves them out.

### The formal x86 processor model

- [Linux boots on the model](x86-model/x86-examples/README.md), from reset to a shell on four processors. It can also boot a second Linux inside a virtual machine. The model is executable (in Lean) and complete enough to run a real kernel.
- [Full user-space applications](x86-model/x86-examples/README.md), such as GCC, Python, Java with its JIT, nginx and Doom run. Even Lean runs on the model, where it checks a proof about the model while running on the model.
- [A verified compiler for a small expression language in Lean](x86-model/x86-demo/README.md), the counterpart of the Rattle one, shows how to prove programs against the model.

## Getting Started

- To see what Rattle adds to Rust, follow [a first program](rattle/docs/FIRST_PROGRAM.md) through three stages: it runs safely, its safety is proved, and it does what its contract says.
- To write Rattle programs, [install a release](#install) or [build the compiler](rattle/README.md#building-from-source), and read [the guide](rattle/docs/GUIDE.md).
- To learn AnTT, read [the primer](antt/docs/primer.md).
- To work with an AI model, give it [the two skills](skills). They follow the Agent Skills format, so you can copy them into your tool's folder of skills.
- To run binaries on the x86 processor model, follow [its build instructions](x86-model/README.md#building) and look at [the demo applications](x86-model/x86-examples/README.md).

## Security considerations

[The threat model](rattle/docs/THREAT_MODEL.md) enumerates the trusted base, and lists known holes. [AnTT's README](antt/README.md#trusted-base) describes the proof checker's trusted base.

- AnTT and Rattle both have known holes, and there may be more. Please do not use either for production use cases.
- Bootstrapping the Rattle toolchain depends on AnTT, which is currently unverified, which then uses the Rust toolchain. Theorems about Rattle's compiler do not strictly carry over to the `rattle` executable since it statically links AnTT and musl.
- Our proofs end at a model of x86 and Linux. We test the model against the real ones and assume they agree. A proved executable assumes the required environment at startup. For example, it assumes the processor and kernel have no bugs, no debugger is attached, and nobody (including the program itself) writes to its memory through `/proc`. See [the threat model summary](rattle/docs/THREAT_MODEL.md#the-machine) and the full lists of assumptions for [Linux](x86-model/x86-user/docs/CLAIM.md) and [the processor](x86-model/x86/docs/CLAIM.md).
- A check does not defend against hostile build files or forged caches. Do not share AnTT's or Bazel's cache with people or jobs that you do not trust.
- A program built without proofs [checks itself by default](rattle/docs/REFERENCE.md#a-program-without-proofs). We test these protections. They have known holes and no proof of safety.
- The scripts under `tools` and `tests` folders are for trusted input only.

## Open questions

- **Effects**: Contracts can say which system calls a function makes and whether it may panic or fail to terminate, but each statement has its own mechanism. Can we unify these with an effect system in the surface language?
- **Contract legibility**: How can we make contracts legible to human readers that aren't familiar with AnTT? And how can we design the "pit of success" for adopting formal methods?
- **Proving abort-freedom with stack and heap overflows**: Rattle's semantics model stack and heap overflows but currently don't provide a mechanism to rule them out. How should resource bounds look in contracts and get passed to the optimizing backend?
- **Proving liveness and constant time**: We can prove termination but can't show liveness or security properties around timing or side channels.
- **Proving FFI**: Calls to C take their declared contract as an axiom, and no theorem covers the resulting executable. Is there a way we can easily compose theorems across languages?
- **Rattle for kernel development**: Rattle is ideal for high assurance kernel development but needs a freestanding target, model of the hardware, and assembly stubs that don't conform to the calling convention.
- **More targets**: How should library crates be proven across multiple target architectures and operating systems? We currently only support x86-64 Linux with no glibc.
- **Scaling verification**: Rattle currently verifies a single userspace Linux process. How can it scale up to theorems for large distributed systems?
- **Incremental adoption**: How can we make it easy to incrementally adopt Rattle within an existing Rust crate graph as well as from other language ecosystems, like JavaScript, the JVM, and .NET?
- **Toolchain and package management**: Rattle currently assumes a monorepo-like setup driven by Bazel and doesn't provide any package registry.

## Acknowledgments

Rattle builds on decades of work from the programming languages community. We owe the most to:

- **Rust**: Rattle's syntax, type system, MIR, and standard library all follow Rust's, and our borrow checker follows Polonius. Our design for pinning comes from withoutboats's articles, especially Pinned Places (withoutboats, 2024).
- **RustBelt and its successors**: Our program logic builds on Iris (Jung et al., JFP 2018), RustBelt (Jung et al., POPL 2018), RustBelt Meets Relaxed Memory (Dang et al., POPL 2020), RustHornBelt (Matsushita et al., PLDI 2022), RefinedRust (Gäher et al., PLDI 2024) and its follow-up (Gäher et al., OOPSLA 2026), and Nola (Matsushita et al., PLDI 2025).
- **Semantics**: MIR's semantics draw on MiniRust, Miri (Jung et al., POPL 2026), Interaction Trees (Xia et al., POPL 2020), Choice Trees (Chappe et al., POPL 2023), and VIP (Lepigre et al., POPL 2022).
- **Termination and deadlock freedom**: We follow Deadlock-Free Channels and Locks (Leino et al., ESOP 2010), Modular Termination Verification (Jacobs et al., ECOOP 2015), and Ghost Signals (Reinhard et al., CAV 2021).
- **Verified compilation**: Our backend's proofs follow the papers on CompCert (Leroy, CACM 2009) and Concurrent CompCert (Cuellar et al., Princeton TR 2020), along with Sequential Reasoning for Optimizing Compilers under Weak Memory Concurrency (Cho et al., PLDI 2022).
- **Compilers and runtimes**: We take our approach to generics from Swift, many optimizations from LLVM, our compiler's data-oriented design from Zig, and our allocator's design from Mimalloc (Leijen et al., APLAS 2019).
- **Type theory**: AnTT implements Cartesian cubical type theory (Angiuli et al., MSCS 2021) with higher inductive types (Cavallo et al., POPL 2019). It draws on cooltt, redtt, Agda, and András Kovács's cctt and smalltt, and its libraries follow Lean and Mathlib.
- **Processor and memory modeling**: We implement a standard non-deterministic operational semantics that describe x86 processors. The instruction semantics are based on the Intel and AMD manuals, as well as on synthesis of observed experimental data, similar to Stratified Synthesis (Heule et al., PLDI 2016). We implement an x86-TSO memory model (Sewell et al., CACM 2010).

See [Rattle's related work](rattle/RELATED_WORK.md), [AnTT's sources](antt/docs/sources.md), and [the notices](NOTICE) for the full lists.

## License

Copyright 2026 Anthropic PBC

The code is under the [Apache License 2.0](LICENSE), except where a folder's `NOTICE` or license file says otherwise. [`NOTICE`](NOTICE) lists the notices for the work of others.
