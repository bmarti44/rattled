<!-- Changed by the Rattled project: the memory that the bootstrap takes, the processor, a program without proofs has checks, verdict.sh, other tools, releases, versions, and how long the bootstrap is silent. -->
# Rattle

This folder contains the Rattle language: its compiler, program logic, standard library and examples. If you are new to Rattle, [install a release](../README.md#install) and then read [the guide](docs/GUIDE.md).

## How it works

- **Contracts**: Functions declare `requires` and `ensures` contracts written in AnTT. The compiler turns each function into proof obligations, discharges the routine ones from the borrow checker, and leaves the rest to a tactic or [handwritten proof](docs/BY_HAND.md).
- **Verified unsafe code**: `unsafe` blocks are verified along with everything else, so a verified program without foreign code has no undefined behavior.
- **A Rust dialect**: Rattle supports a Rust dialect, similar to how Rust handles editions. You can start from [ordinary Rust](tests/dialect/README.md) without contracts and get memory safety proofs, often without manual proof effort.
- **A verified backend**: Proofs are about MIR, the compiler's intermediate representation, and [the backend's theorem](compiler/backend/refinement/README.md) carries them down to the executable for programs without foreign code. The front end, which lowers source to MIR, is proven memory safe apart from its calls into AnTT, but we trust it to be correct.
- **Self-hosting**: The compiler is written in Rattle and [bootstraps from AnTT](#bootstrapping).

## Bootstrapping

The Rattle compiler is written in Rattle, so something else has to compile it first. We use AnTT for this, which means that you can [build the whole toolchain from source](#building-from-source) without a prebuilt Rattle binary.

1. **Build AnTT**: Cargo builds AnTT, which can run programs as well as check proofs. This currently trusts the production implementation of AnTT in Rust.
2. **Build a first compiler**: AnTT runs a small Rattle compiler that is itself written in AnTT, with a reference front end and a simple, verified backend. This compiles the real compiler's source into an executable.
3. **Self-host**: The compiler then rebuilds itself multiple times, ending with two O3 builds that must match byte for byte.

The final `rattle` executable is not verified, since it statically links AnTT and we build it without checking proofs. A [separate recheck](bootstrap/recheck/README.md) can check the smaller `verified` compiler's claim and build a new executable. It gives no verdict on this `rattle` binary. See [the bootstrap's README](bootstrap/README.md) for each stage and what is trusted.

## Limitations

Rattle supports Linux on x86-64 and ARM64, and [works on Macs](../README.md#on-a-mac), where it makes proved programs, but no verdict that counts. [ARM64 is tested](docs/THREAT_MODEL_DETAILS.md#arm64), and a program can have a verdict there. One with threads needs [a second compiler](docs/THREAT_MODEL.md#the-machine) for that, which only a checkout builds and no release has. The [checkout recheck](bootstrap/recheck/README.md#programs-for-macos-and-arm64-linux) supports the threaded counter with ordered loads. The release workflow checks `cat` with plain loads. The language and standard library are [incomplete](docs/GUIDE.md#what-is-missing).

A verified program can still abort by running out of stack or heap, and the backend's theorem allows a stack overflow at any call. [The threat model and review guide](docs/THREAT_MODEL.md) explains the guarantees, assumptions and known holes.

## When another tool is the better choice

Rattle is for programs whose machine code has to be what the proof is about. It is also young: we know of nobody who has used it in production, and its proof checker's two kernels were written in December 2026.

- **Rust**, if nothing has to be proved, or if you need another system or processor, or its libraries. Few of them build with Rattle yet.
- **[Verus](https://github.com/verus-lang/verus)**, to prove parts of a Rust project that stays one. An SMT solver finds many of the proofs. It [doesn't aim to verify the compiler](https://verus-lang.github.io/verus/guide/), and [lists the features of Rust](https://verus-lang.github.io/verus/guide/features.html) that it lacks, such as `async`.
- **[SPARK](https://www.adacore.com/languages/spark)**, if a safety standard applies, such as DO-178 or ISO 26262. AdaCore has [qualification material](https://www.adacore.com/safety-security-certification) for its tools and gives support. We have neither.
- **[Lean](https://lean-lang.org/)**, for mathematics, or to prove a design and not a program. Its library has over a million lines of mathematics, and far more people know it.

## Getting started

[A first program, in three stages](docs/FIRST_PROGRAM.md) goes from code that runs to code that is proved, with one small example.

A release has `rattle-run`, which proves and runs a program of one crate without Bazel, and [builds one of several crates](docs/RELEASE_ALONE.md#a-program-of-several-crates) without proofs. To prove that one, put it into [a Bazel module of its own](tests/outside), which uses the installed release, and the release's folder stays as it is.

To work in this folder, take a checkout. On ARM64, the folder of an installed release does instead, since the compiler can't be built there from source alone. A checkout needs Linux on x86-64-v3 (with AVX2, which the system has to allow), 16 GiB of memory, about 10 GB of disk, network access, gcc, and [Bazelisk](https://bazel.build/install/bazelisk) installed as `bazel`. First [build the compiler from source](#building-from-source), which takes two to three hours and also needs rustup. Then run the following from this folder.

```sh
echo hello | bazel run //tests/programs/cat   # prove a program that copies its input, and run it
bazel test //tests/runner/stack:stack_test    # run a crate's #[test] functions
```

The first build checks the logic and standard library, which takes about 5 minutes on 12 cores. This is a development build. `./verdict.sh //tests/programs/cat` says whether that program has [a verdict that counts](docs/THREAT_MODEL.md#which-build-counts). With a compiler for macOS in `build/rattle`, it says that of a program for macOS, still on x86-64 Linux, and [assumes other things](docs/THREAT_MODEL_DETAILS.md#macos). With one for ARM64 Linux it says it of a program for that, and [assumes others again](docs/THREAT_MODEL_DETAILS.md#arm64). See [`tests/outside`](tests/outside) for how to use Rattle from your own Bazel module.

## Versions

- **Before 1.0, any release may refuse what the one before it accepted.** [The list of changes](../docs/CHANGES.md) says what, why, and how to adapt. After 1.0, only a new major version may.
- **One release builds all of a program,** with its library, its dependencies and their proofs. Bazel makes everything again if the compiler changes. A file that you have the compiler write yourself, such as an interface or a theorem, belongs to that compiler, so make it again with the new one.
- **Releases stay side by side.** They are in `~/.local/share/rattled`, or in `rattled` of your `$XDG_DATA_HOME`. To go back to one that you have, run `current/tools/ci/install.sh --use VERSION` there. To remove one, let any other installation or change of version finish, and start none until you are done. Go to another release, then rename the old one's folder to `.old` and delete that, so nobody can go to a release that is half gone.

## Building without proofs

`rattle build --unproved` skips all proofs, which is the fastest way to iterate. By default it adds [runtime checks](docs/REFERENCE.md#a-program-without-proofs). Even then [a bug in the front end](docs/THREAT_MODEL_DETAILS.md#what-unsafe-code-may-rely-on-without-proofs) can let safe code corrupt memory.

```sh
bazel build --output_groups=code //library/{core,os,access,heap,global,alloc,std}
build/rattle build --unproved --crate-name bank --output build/bank \
    --library-crates core,os,access,heap,global,alloc,std \
    $(for c in core os access heap global alloc std; do echo $c=bazel-bin/library/$c/$c.rti; done) \
    bank=tests/first_programs/bank/src/main.rt,core,std
build/bank
```

## Building from source

The x86-64 Linux release image also needs [one pinned profile](bootstrap/README.md#the-images-profile). The first build uses `curl` unless you already have that file.

Bootstrapping the compiler took two hours on a GitHub runner with 4 cores (Intel Xeon 6975P-C) and 16 GB of memory, where it used 9.3 GiB. You will need [rustup](https://rustup.rs), network access, Bash 4.4 or later (5.1 or later lets each free processor take another crate right away), the GNU command line tools (coreutils 8.31 or later), and the x86 model in `../x86-model`. Then run:

```sh
(cd ../antt && rustup target add x86_64-unknown-linux-musl)
./bootstrap.sh
```

This builds AnTT with Cargo, uses AnTT to build a first compiler, and then rebuilds the compiler with itself four times, checking that the last two builds match byte for byte. The result is in `build/rattle`. A healthy run on 4 processors can be silent for a quarter of an hour, and it prints a harmless note that some functions aren't compiled. In a container, [set `JOBS`](bootstrap/README.md#in-a-container). Once [the seed file](bootstrap/seed) has a line that starts with a SHA-256, `./bootstrap.sh --seed` is much faster. It [trusts a first compiler that we built](bootstrap/README.md#from-the-seed). After editing the compiler or the logic, run `./bootstrap.sh build/rattle` to rebuild from your existing compiler in about 45 minutes.

## Testing

The tests run unverified programs, so we recommend running them in a sandbox. These take about 90 and 45 minutes on 12 cores, and you should allow 32 GiB of memory and 100 GB of disk.

```sh
bazel test --define checked=off //...              # tests, and proofs of the logic, library and examples
bazel test //compiler:proved //compiler:verdicts   # the compiler's own proofs
```

The `rattle` executable checks these proofs itself, and it is not verified since it links AnTT and musl. You can [recheck the backend's proofs](bootstrap/recheck/README.md) with AnTT alone.

## Layout

| Folder | Contents |
|---|---|
| `compiler/` | The compiler, as ordinary Rattle crates |
| `library/` | `core`, `alloc`, `std` and the allocators, with their proofs |
| `logic/` | The semantics of MIR and the program logic, as AnTT libraries |
| `bootstrap/`, `reference/` | The backend and front end, written in AnTT, that bootstrap the compiler |
| `examples/` | [A small store of texts](examples/store/README.md), and larger verified programs such as [a compiler](examples/exprc/README.md), [zlib](examples/zlib/README.md) and [a ray tracer](examples/ray_tracer/README.md) |
| `tests/` | Compiler tests and [smaller verified programs](tests/programs/README.md) |
| `docs/` | The guide, the threat model, and references for [macros](docs/MACROS.md) and handwritten proofs |
| `tools/` | [The formatter](tools/format/README.md), [a tracer](tools/tracer/README.md) and other utilities |
| `bazel/`, `antt/` | Bazel rules and links to AnTT's libraries |
| `third_party/` | Ported code, and the licenses of the projects that Rattle builds on |

Each crate keeps its specifications in `specs/` and its proofs in `proofs/`. See [RELATED_WORK.md](RELATED_WORK.md) and [NOTICE](NOTICE) for the work that Rattle builds on.
