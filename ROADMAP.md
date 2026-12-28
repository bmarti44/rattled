# Roadmap

Rattled takes Anthropic's Rattle from a research preview to version 1.0, ready for production. [INTENT.md](INTENT.md) says why. This page says what, and in which order.

## Now

**Phase 5: what real programs still need. Release 0.2.**

- [x] 1. Starting other programs, with a time limit, and stopping one with all that it started
- [x] 2. Contracts for what projects call most, and one list of the library's functions that have no proof
- [x] 3. Proofs that the compiler should find itself, or a guide to those that it doesn't
- [x] 4. The place of a failed check in programs without proofs, and callers in gdb. Line tables and a `Backtrace` with frames are stated limits
- [x] 5. The slow spots, made faster or stated as limits
- [x] 6. Rust libraries. 21 of the 100 most downloaded ones compile, and it is stated what stops the others

**After release 0.2:** [faster builds](#faster-builds-release-03), incremental ones first. They come with release 0.3, beside what is left of [Phase 6](#phase-6-the-two-adapters-with-arm64-plugged-in-release-03).

**Next step:** the exit test on the release's own compiler, then Astra's review. Three fresh agents, with only the files of a trial of 0.1 and its guide, have written and proved a tool that starts other programs, a network service and a program with threads, as the exit test asks. Of the seven kinds of goals that they had to prove by hand, three need only the author's own lemma in the tactic's list. For the others [the guide](skills/rattle/references/errors.md) names the lemmas, and for one of them, a loop that fills a list, the default tactic now has the step itself. What proofs still ask of their author is a stated limit (`M12`, `K16`). Of the exit test, the comparison with the public projects is left, which runs again for the release. Phases 6, 7 and 8 go on beside it, since ARM64 is the longest way to 1.0.

[Phase 4](#phase-4-release-01-proved-on-x86-64-linux) is done. [Release 0.1.0](https://github.com/bmarti44/rattled/releases/tag/v0.1.0) came out on December 27, from commit `5255d2786`, and its text names the run behind each piece of evidence. Two machines made the same bytes, upstream's recheck passed with both kernels, and in the comparison of 226 public projects, no build that succeeds and no test that passes with upstream's compiler was lost, except for those that [the list](tools/ci/projects.json) names with a reason. The exit test has passed [on the published files](https://github.com/bmarti44/rattled/actions/runs/52137910729): `gh attestation verify` accepted the installer, and bare Debian 13, Fedora 43 and Ubuntu 24.04 installed the release and then, with the network off, got to a proved, running program by the guide. Astra reviewed the phase in four rounds and gave it 98 of 100 in the last one. Its medium issue, a sentence in the release's text, was mended before the release, and what it found in the guide is mended for 0.2.

[Phase 3](#phase-3-no-silent-failures-and-memory-safe-by-default) is done. No row of [the known problems](docs/KNOWN_PROBLEMS.md) that is silent is open. Among the last were a path that a file function dropped before Linux had read it (`L52`), and types and functions that need a bound such as `'static` and didn't ask for it (`FE115`, `FE119`). The limits that stay are stated under [what `unsafe` code may rely on](rattle/docs/THREAT_MODEL_DETAILS.md#what-unsafe-code-may-rely-on-without-proofs) (`F24`, `F29`, `FE123`) and in the list (`FE118`, about definitions that Rust's compiler refuses). The exit test has passed on `fe71eac8e`: [all tests](https://github.com/bmarti44/rattled/actions/runs/52032859894), with a rebuild that fails and a module that is left out among them, and on December 27 a whole [night of random programs](https://github.com/bmarti44/rattled/actions/runs/52039351690) with that commit's compiler. It finished more than 300,000 comparisons, with bad indexes, overflows and broken requirements among them, and found no undefined step and nothing new. Astra reviewed the phase in five rounds and gave it 97 of 100 in the last one, with no medium, high or critical issue open. Its four low ones go in with a later batch: a limit that only a guide states, two outdated texts, a test that passes with the old words of a verdict, and some needless work in the compiler.

[Phase 2](#phase-2-fast-answers-that-agents-can-trust) is done. A night of random tests has to finish 300,000 comparisons. Eleven nights finished between 334,158 and 709,808. Astra reviewed the phase in 13 rounds and gave it 93 of 100 in the last one. The five medium issues that it still found are fixed. Three low ones wait: a night keeps no record if Rust's compiler crashes on all cases of a program together but on none alone, it doesn't say which case it was if Rattle can't compile the small program that the interpreter runs for it, and a rented machine without AVX-512 gets the advice for GitHub's. The exit test has passed. Planted compiler bugs ([1](https://github.com/bmarti44/rattled/actions/runs/51262603006), [2](https://github.com/bmarti44/rattled/actions/runs/51262602717)) and a [false contract](https://github.com/bmarti44/rattled/actions/runs/51262603432) failed the tests, `./dev merge` refused that contract until a judge had said why, and `tools/ci/get-compiler` refuses a compiler that isn't the one published for the commit. Three fresh agents each found their bug within two minutes and fixed it without a wrong attempt, two of them with upstream's own line. After that they waited for GitHub: 4 to 14 minutes for the tests that they named, and 27 and 36 where the proof of a whole compiler crate was among them. So one answer missed the aim of 30 minutes, beside a full run of ours.

[Phase 1](#phase-1-a-public-repository-that-runs-itself) is done. Built from source on a clean machine, upstream's commit gave the expected hash `f33002fb…`, with `antt/mathlib` and without it. [What the main steps take](docs/WORKING.md#fast) is measured. Astra reviewed the phase in three rounds and gave it 96 of 100, with no medium, high or critical issue open.

## What 1.0 means

Version 1.0 means ready for production, within a scope that `docs/READY.md` states: language features, kinds of build, processors, system versions, and what is proved. Versions stay at 0.x until Phase 11 has shown that all of these hold:

1. No gap that blocks production is open. Every row in `docs/KNOWN_PROBLEMS.md` is fixed, refused with a clear error, or a limit that is stated with its reason.
2. Under the operating conditions that each target lists, safe code can't corrupt memory in any build, unless someone chose `--unchecked`.
3. Programs, threads included, are proved down to machine code on x86-64 Linux, ARM64 Linux and ARM64 macOS. Each verdict identifies its executable by SHA-256 hash, and names its target, the checks that ran and what it assumes.
4. Each release is rebuilt from source to the same bytes and signed, and upstream's independent recheck passes with both proof kernels for each target.
5. Every test that applies to a target passes on it.
6. It installs with one command, and the published download has been tested.
7. Random testing of the release candidate has finished as many comparisons as 30 nights need, by the minimum for a night that Phase 2 set, without a new silent failure. The nights may run side by side, each with new programs, since those find mistakes and the date doesn't.
8. Public Rattle programs work as they do with upstream's compiler, except for breaking changes that we want. For those, the way to adapt is written down and tested.
9. When something goes wrong, users get a clear error, and the project finds, fixes and releases the repair by itself.

## Decisions

- **Repository:** `bmarti44/rattled`, public from the first day. Description: "Maintained, unofficial fork of Anthropic's Rattle, a verified systems language." The command stays `rattle`.
- **Not a GitHub "fork".** It is a normal repository that keeps upstream's commit as its first. Actions then work without a manual click, and an agent can't open a pull request on Anthropic's repository by accident.
- **Memory safe by default, by one rule.** Whatever safety depends on is proved, ruled out by the compiler, or checked while the program runs. Otherwise the build is refused.
  - A normal build proves it. In a build without proofs, the code gets checks, as in Ada: indexes, overflow, division and casts. What no check can show needs `unsafe`, as in Rust: a call of another crate's function with a `requires`, an impl of its trait with laws, and a change of a value whose type claims more than its fields' types do. A crate's proofs change none of this, since they are about callers that keep its contracts.
  - We start with the programs that can be checked completely, and refuse fewer as support grows.
  - As in Rust, this can't cover mistakes inside `unsafe` blocks or foreign code.
  - `--unchecked` brings today's behaviour back. The compiler's own release uses it for speed, and says so.
- **Breaking changes are fine.** Every listed project that worked still works, or there is a documented and tested way to adapt. `docs/CHANGES.md` gives the reason for each change, and the compiler's error says how to adapt. The project gets a pull request where [the rules for that](docs/WORKING.md#running-unattended) allow it. After 1.0, a breaking change needs a new major version.
- **Honest labels.** Three things are kept apart: the compiler you download, the smaller compiler that upstream's recheck proves (`verified`), and the programs that they produce. Each release says which theorem covers which. Nothing is called proved until our own CI has checked the proof on x86-64 Linux, whatever the target, because that is the only place where upstream vouches for its proof checker.
- **Files move when that makes the design clearer,** but only after the community's fixes are in, because those are patches against today's paths.
- **One folder goes:** `antt/mathlib`, a showcase that no build uses. It holds 11,491 files and 380 MB, more than half of the repository, and it floods every search. It stays in the history, so a change to the proof checker can still be tested against it.

## Architecture: two adapters

A target is one processor plus one system. Everything else in the compiler is shared, is proved once, and never names either.

| Adapter | What each one supplies | Upstream's interface |
|---|---|---|
| **Processor** (x86-64, ARM64) | What its instructions do, how the shared machine's instructions become its bytes, and a proof that it follows the shared machine. An optimizer table is optional: without one, the simple generator is used. | `Chip` and `Follows` in `rattle/compiler/backend/x86/assembler/specs/Follows.antt` |
| **System** (Linux, macOS) | The executable file and how it is loaded, start-up code, the calls that programs can see, and a proof that its real calls provide the services, such as mapping memory, starting a thread, waiting and exiting. | `Kernel` in `rattle/compiler/backend/refinement/threads/src/Kernel.antt`, `IsLinux` in `rattle/compiler/backend/runtime/theory/specs/Linux.antt` |

- New adapters live in `rattle/targets/cpu/NAME` and `rattle/targets/os/NAME`. One small file per target, such as `arm64-macos`, picks one of each and sets what depends on both: calling convention, reserved registers, data layouts and page size.
- The target is chosen when the compiler is built, so each compiler has one target and the proofs stay concrete. There is no runtime plug-in system.
- **Test that it is really pluggable:** a new target adds its own folders and one target file, changes no shared file, and leaves the programs built for other targets identical byte for byte. Its proof uses the shared theorem unchanged, with no new axioms.
- Other seams keep what upstream has: its three code generators already share one theorem, and its Rust dialect already shares everything after parsing. We add an adapter only where two real implementations exist.

## Phases

A phase is a series of small changes, and `main` moves to each one only once it has passed the checks. When the exit test passes, Astra reviews everything since the phase began. What it finds is fixed the same way, and then the phase closes. If the phase has a release, a draft is built from `main`, tested and reviewed, and those same files are published.

### Phase 1: A public repository that runs itself

1. Create `bmarti44/rattled`, push upstream's commit, and put ours on top. Keep `LICENSE` and every `NOTICE`, and mark each upstream file that we change, as the licence asks. The README opens with what this is, that it is unofficial, and what is proved and tested today.
2. Add `INTENT.md`, `ROADMAP.md` and our part of `AGENTS.md`. Link `skills/` into `.claude/skills` and `.agents/skills`, so agents load upstream's guides by themselves.
3. Add `docs/KNOWN_PROBLEMS.md`, with one row for each problem behind the table in that file: its number in upstream's list or in the inventory, trigger, effect, evidence, whether it is silent, whether it blocks production, phase, status and test. Import the whole inventory. Turn on GitHub's private security reports and its alerts for vulnerable dependencies.
4. Add a build workflow from [`sujayakar/rattle`](https://github.com/sujayakar/rattle) (`.github/workflows/toolchain-image.yml`). A full bootstrap takes 283 of the 360 minutes that a free machine allows, so it needn't be resumable. It runs monthly and before each release, and other builds start from our last compiler. Publish the compiler as a release file, because a new container package stays private until someone clicks.
5. Measure peak memory, disk and time of the bootstrap, the largest proofs and the recheck. A free machine has 16 GB plus swap, while upstream proves its compiler on 32 GB and reserves up to 21.5 GB for one proof. No public run of those proofs on a free machine is known, so these numbers decide what runs where.
6. Remove `antt/mathlib`. The compiler has to come out the same, byte for byte.
7. Add `./dev setup` and `./dev check`, the rules that protect `main`, the launch agent and the learning loop.

**Exit test:** a clean GitHub machine builds upstream's unchanged commit from source and gets `f33002fb…`. Every gap in that table has its rows. A session that is killed halfway is picked up again by the launch agent. A fresh agent in a fresh clone finds the next step, and judges four sample requests correctly: one that fits `INTENT.md`, one that doesn't, one that is unclear, and one that claims to fit but doesn't.

### Phase 2: Fast answers that agents can trust

1. Import [#171](https://github.com/anthropics/rattle/pull/171), since today a failing test script counts as a pass.
2. Run all of upstream's tests and proofs on free machines. List every Bazel target for that, with the tests marked `manual`, which `//...` skips. A change to one of upstream's folders goes in only after all of them passed on its exact commit, so nothing repeats them at night.
3. Import #83 and #317, which make the proof checker's cache and memory limit work on macOS. A native compiler for Macs waits for [Phase 6](#phase-6-the-two-adapters-with-arm64-plugged-in-release-03). In a trial on GitHub's Macs, the port that [`xymoxy/rattle` bootstraps from source](https://github.com/xymoxy/rattle/blob/main/rattle/bootstrap/macos/README.md) rebuilt our edited compiler in 22 minutes, and 1,323 of the 1,471 tests that need only the compiler passed. But that port is a second code base to keep up to date, and GitHub builds an edited compiler in 75 seconds.
4. Add `./dev test`, `./dev diff`, `rattle explain`, the compiler's map, and a rule that no promise is taken back unless a judge says why.
5. Run upstream's random program generator (`rattle/tests/random`) every night in both of its modes. Compare with Rust wherever both languages define the result, and keep the seeds that fail. Count the comparisons that finish, and set the nightly minimum from the first week. The generator writes no contracts or threads, so those depend on the tests from Phase 3.
6. Build the compiler of an edited commit with the last published one, in minutes, and publish one after each merge that changes it.

**Exit test:** every upstream test and proof has a recorded result. A planted compiler bug, a false contract, an unreviewed contract change and a stale cache each turn the check red. Three fresh agents each get one planted bug: in the front end, in a proof and in the backend. Each one finds it, fixes it and shows the fix with the edited compiler. We record the time, the waiting and the wrong attempts. The aim is an answer within 30 minutes on GitHub.

### Phase 3: No silent failures, and memory safe by default

1. **Import what the community has fixed,** one commit each, with credit and a test that fails without it. Candidates from upstream's pull requests: proof checker #174, #190, #255, #1440, #1460, #1462, #1467, #1534, #1560, #1607, #1616, #1666; front end #308–#312, #320, #321, #329, #331, #1667; command line #108 (errors as JSON), #115, #330; bootstrap #252, #328, #1605; logic #39; dependencies #153, and `serde` 1.0.229, which its authors withdrew; test #340; docs #176. From Open Rattle: the parser fixes #210 and #1061, clearer index errors #917, and its other fixes to the compiler, library and proof checker.
2. **Make builds without proofs memory safe,** by the rule under [Decisions](#decisions):
   - Turn on the Rust dialect's checks for operators and indexes (`checked_operations`) in code that has no proof. The place is `CrateSettings::of` in `rattle/compiler/resolve/src/collect/options.rt`, which gives every module its settings. In a `.rt` file, a cast that doesn't fit stops the program.
   - A contract is never run, so nothing can check what a call `requires`, what an impl promises or what a type claims of its values. Without a proof these need `unsafe` between crates, as in Rust.
   - Fix or refuse the 13 listed memory bugs.
   - Ask for a proof where it matters most. In a crate that nothing proves, unsafe code and contracts are refused, unless the source says `#[allow(unproved_code)]` on the item, its module or the crate. That also goes for someone else's library. Only `--unchecked` turns this off, with all other protection.
   - A program that runs out of stack or memory writes that to standard error before it ends.
3. **Make the defaults safe.** `HashMap` gets a random seed, as in Rust. It comes from the address of a variable, which Linux chooses anew for each run, so using a map still doesn't count as input or output. `#[forbid(unsafe_code)]` is enforced. Enums from foreign code are checked, large stack frames touch the guard page, and an export that would replace a system function is refused.
4. **Work through the other rows.** One sub-agent commits a failing example under `rattle/tests/errors` or `rattle/tests/language`, and another makes the fix: correct it, or have the compiler refuse it. A compiler that would hang or run out of memory stops at a limit and says so. A fixed or refused problem needs a test, a limit needs its reason, and `./dev check` enforces both.
5. **Close the ways to a false verdict** that a supported build can meet:
   - A verdict counts only after a successful build of exactly the expected sources, dependencies and theorem. Today a failed build leaves the previous executable and its verdict in place.
   - It is always checked on x86-64 Linux with overflow checks on, an empty cache, both kernels, and `--recheck-links` wherever interface files are read.
   - One command does all of this and refuses anything missing, stale or mixed. Fix or refuse what is left.
6. **Fix the contract traps at the root,** and change the language where that is the simplest way. Only a plain lowercase name may match everything, so `Some LIMIT` and `Some 1u8` are refused. AnTT warns about a misspelled constructor such as `zer0` only if the name is unused, and Rattle hides even that, so make it an error in both cases. Words such as `spec` and `always` become real keywords in `.rt` files. A `match` arm that can never run is an error. Add `rattle explain`.
7. **Test the library's locks** in `rattle interpret` with many seeds, which decide the order of the threads. For ordinary locks, no proof shows that a waiting thread is always woken: upstream planted such a bug, and its proofs passed.

**Exit test:** no row marked silent is open.

- In builds without proofs, correct programs run and the listed memory bugs are gone or refused. A night of random safe programs with bad indexes, overflows and broken requirements always ends in a clear error, with no undefined step in `rattle interpret`.
- Leaving out a module, or failing a rebuild, never gives a verdict that counts.
- A full night of the other random tests finds nothing new.

### Phase 4: Release 0.1, proved on x86-64 Linux

1. Package the compiler, AnTT, the standard library and its recorded proofs, with small scripts of our own. Build details stay outside the archive so that it reproduces, `rattle-run` proves unless told not to, `rattle --version` names the release, commit and target, and releases sit side by side, so a failed update breaks nothing and going back is one command.
2. Extend upstream's `NAME.verdict.axioms` into a one-page statement for each verdict: executable, target, build settings, what is proved, axioms, foreign functions, limits and checkers used. The statement and its files name what a person still has to read. A `requires` that no input meets is refused where the prover finds it, so no list is needed. The claim beside it is text, so a `diff` of two shows what a change took out of it, or newly assumes.
3. Make failures clear. A program without proofs checks at start that the processor has what it needs and that its three standard channels are open. A proved one can't, since its start is part of its theorem, and it dies by a silent `SIGTRAP` if it runs out of stack or memory. So `rattle-run` checks and says all that, and for a program that is started directly, its statement says what the signal means. Document upstream's stack checker (`rattle/tools/stack-depth`).
4. Build the release twice on clean machines to the same bytes, and pass `rattle/bootstrap/recheck/recheck.sh` with `KERNEL=both`. The workflow Release does that on a large machine of our own, since one of GitHub's would take longer than a job may. The release also has one job, of about 25 minutes with its build, that reads each AnTT library of the x86-64 release twice (`antt/tools/second-reading`). No statement and no readable definition may move.
5. Pin a list of public Rattle projects, each at one commit, with its kind of build and its expected result. At least 73 projects use Rattle's Bazel rules today. Build them with upstream's compiler and with ours, run their tests and compare, as Rust does with [Crater](https://github.com/rust-lang/crater). This runs before every release.
6. Write the documents that people miss: `rattle/docs/THREAT_MODEL.md` as one page of general statements, with each target's operating conditions and the special cases below them; a guide that takes one example through three stages (it runs safely, its safety is proved, it does what its contract says); how to use someone else's library, as a Bazel module pinned by its hash; and when Rust, Verus, SPARK or Lean is the better choice.
7. Build a signed draft release from `main`, install it on a clean machine, and run the tests on each system version that the release names. Astra reviews the draft. Then those same files are published.

**Exit test:** a clean x86-64 Linux machine runs the install command. Then, with the network off and no AI tool, it gets to a proved, running program. `gh attestation verify` accepts the download.

### Phase 5: What real programs still need. Release 0.2

Phase 6 has begun beside this. But starting a program adds a service that every system has to provide, so step 1 comes before the interface for systems is final. The release also has the files for ARM64 Linux from Phase 6. A program can have a verdict there. One with threads needs a second compiler for that, which only a checkout builds and no release has, and no recheck covers it yet.

1. **Start other programs,** with pipes, an exit status, a time limit and a way to stop them. On x86-64 Linux `process::Command` does all that. Stopping a program with all that it started needs Linux 6.9 (`L55`). It follows [the proposal](https://github.com/anthropics/rattle/issues/224) of a single operation, while `fork` and `execve` stay refused (`rattle/logic/linux/calls/src/Calls.antt`). The proof covers the parent. The started program stays outside it, which the verdict says, so tests check that the right one ran.
2. **Contracts for the library.** A count over 237 public projects gives the order: reads that come back short and random bytes, then numbers to and from bytes, which 110 of them wrote themselves, then small gaps beside functions that are exact already, and whole files last. Comparisons in the Rust dialect, which came before those, are a stated limit (`L31`). The functions of iterators and maps that projects call most say what they return already, except for the dialect's maps. Test each new contract by planting small bugs in its function with `rattle-mutate`. Prove what is cheap in the 12 library modules that rule out a verdict today, and state the rest in one place.
3. **Proofs that the compiler should find itself.** Work through the safe code that it can't prove (`rattle/compiler/proving/proof-terms/README.md`) and the reported proofs that it gets wrong (#270, #1640, #1658), most common first. #270 is fixed, #1640 and #1658 are refused with a clear error, and the forms that have no rule are a stated limit (`V18`). AnTT's tactics belong here too (`K16` and `K17` in the [list of problems](docs/known-problems.csv)). What the compiler can't know of a generic function's types is a stated limit (`R4`).
4. **Debugging.** In a program without proofs, a failed check of its own code says where. [A command for gdb](rattle/docs/REFERENCE.md#why-did-it-stop-hang-or-take-so-long) lists the callers, also in a proved program. Line numbers in debuggers (`D9`), a `Backtrace` with frames (`R7`) and what a proved program's panic leaves out (`R6`) are stated limits.
5. **Slow spots.** Subtraction with a borrow of a constant, as in arithmetic on large numbers, now takes each borrow in one instruction (#1447). A modular addition of four words still has about 52 instructions, where the report counted 31 in rustc's. The others are [stated limits](rattle/docs/REFERENCE.md#what-stays-slow): overflow checks of a loop's data (#128), large arrays in returned values (#158), loops that aren't aligned (#1448), a new thread for every `join` (#1449), and casts of vectors from or to floats.
6. **Rust libraries.** [A table with its scripts](https://github.com/Se9uencer/does-it-work-on-rattle) (MIT) shows what stops each of the 100 most downloaded ones. Fix the cheap causes, such as missing library functions. In [our own table](rattle/tests/dialect/README.md#rust-libraries), types without a fixed size are in the way of 46 of them and `union` of 16. Both are stated limits (`L30`, `L43`).

**Exit test:** every listed project that upstream's compiler can build also builds with ours or has a tested way to adapt, and no Rust library that worked is lost. Fresh agents with only the guide write and prove a tool that starts other programs, a network service and a program with threads. Whatever the library or the compiler lacked for that is fixed, or is a stated limit.

### Phase 6: The two adapters, with ARM64 plugged in. Release 0.3

Release 0.2 already has the files for ARM64 Linux. What is left of this phase is the Mac: the compiler has to run there, and the tests of the exit test have to pass.

1. Move the interface files to a neutral folder and take x86 and Linux details out of shared code. Programs built for x86-64 have to stay identical byte for byte, which shows that this step only moved code.
2. Look at both ARM ports again, since they change daily. Then bring in the ARM64 generator and its proofs from `roscopeco/rattle` with credit. It replaces 118 files. About 70 belong to the two adapters, and the rest show where x86 leaks into shared code, so each of those leaks gets fixed at its source.
3. Add three targets: `x86_64-linux`, `arm64-linux` and `arm64-macos`. The intermediate code has to use each target's real layouts, page size and calling convention, where the port still says `x86_64`. Make upstream's Bazel rules run natively on all three.
4. Enforce the boundary with Bazel visibility and a rule in `./dev check`: no shared file imports a target.
5. Re-check the imported proofs in our CI, and list every hole and axiom. Run the proof checker's own tests on ARM Linux and macOS too, where upstream has only had trial runs. On a Mac those are AnTT's test programs, each week. The rest of its gate and the proved kernel with its tests run only on Linux.
6. Build both ARM compilers from our own x86-64 one, not from anyone's binary. Each has to rebuild itself to the same bytes. From then on, `./dev check` runs the tests of an edited compiler on a Mac too.

**Exit test:** no shared file changes when a target is added or removed, and x86-64 output is unchanged. The proof for each function passes on ARM64. Every portable test gives the same output on real x86-64, ARM Linux and Mac machines, and each system's own tests pass there. So do Phase 3's memory safety tests. ARM64 is labelled: "ARM64 is tested, and a program with one thread can have a verdict. Threads run unproved." That label is out of date for ARM64 Linux since Phase 9 gave programs with threads a verdict there.

### Faster builds. Release 0.3

Most of the time goes into proving again what was already proved. So all of this comes with the next release, for our own builds and for the projects of others, before the other phases need it most. It asks for no larger machines and no more of them, and no promise gets weaker. **Every build takes what is kept, as far as that is safe, and a release does too once the cache has earned it.**

**Release 0.3 is there so that every rebuild is very fast, also with proofs: for the people who use Rattled, and for us, since that speeds up all later work.** Steps 3 to 5 serve both, so they come first. Finished work of other phases comes along, and none of it holds the release up.

Two studies looked at our code and measurements, at [Blood](https://github.com/anomalyco/blood) and at what other provers do. Blood says that it checks an edit of one line in 3.6 million in about 0.2 seconds. Its code shows how: it keeps each function's results with a record of what they read, and stops where a result comes out the same. Our compiler does that for builds without proofs, and AnTT for its own part of a proof. The link between the two is missing, and each new machine starts from nothing. Blood's speed after an edit is the target, also with proofs. The first build of a program may take its time. [A benchmark](docs/BUILD_TIMES.md) runs both on the same machine, with programs of the same size.

| | Today | Goal |
|---|---|---|
| An edit of one line without proofs, in a session that keeps running | 1.1 ms in a program of 69 lines, 17.5 ms in one of 11,284 | under 5 ms in both |
| An edit in a program of a million lines without proofs, in a new process | 2.9 s, from nothing | under 1 s |
| Memory of a session without proofs, in a program of 3.6 million lines | 7.6 GiB | under 2 GiB |
| Proof of one edited function, on a machine that keeps its state | 2.7 s, in a trial with one package | 0.2 s for a small function, under 0.5 s for most |
| A small proved program, built again after an edit | 5.3 s, always from nothing | about 1 s |
| An edit of the compiler or the library, tested on GitHub | about 13 min | under 5 min |
| All tests and proofs before a merge, if the change reaches everything | 93 min | under 50 min |
| The same, if it reaches few proofs | 93 min | set by step 1 |
| The compiler from source | from nothing 107 min on an AMD EPYC 9V45 and 133 on a 9V74, and from a pinned seed 41 min on a 9V74 and 29 on an Intel Xeon 6975P-C | under 35 min from the seed on each of them, and under 100 without it where it took 107 |

"Today" is measured, and the goals are estimates. The times of the first two rows and the session's memory are those of release 0.1.0. Those of the last row but for the 107 minutes are with parts of step 7, one run each. The 93 minutes are with one large machine of our own beside GitHub's. Blood's 0.2 seconds are for checking an edit without proofs. In Blood's own repository the benchmark got 0.19 seconds for one place and 0.6 for another.

1. **Measure first.** What does a small proof cost before it proves anything? Does AnTT accept the files of an earlier proof after an edit of the compiler? Tests count the work that an edit causes, as Blood's do, and fail if functions that it doesn't reach are proved again.
2. **Nothing twice in one run.** The variants of a test program, one for each code generator, share one proof. After that, one process proves a program and writes all its variants.
3. **Proofs that still hold are kept from run to run.** A trial takes the library's proofs from an earlier run with exactly the same inputs. After an edit, AnTT gets its own files of the last proof and checks what changed. Full runs do the same once the rules below are built. A file's key covers what the file read and nothing else. Today the names of all modules are in it.
4. **Only the functions that an edit reaches.** The compiler's own engine for incremental builds also answers for goals and generated proofs. An edit that leaves a contract as it was doesn't touch the callers' proofs. First its known fault is mended: a session doesn't check an impl for `str` or `[T]` again when only its trait changes. Then builds without proofs get a direct way from an edited function to the patched executable, and optimized builds keep the functions that an edit doesn't reach.
5. **A prover that keeps running,** for the users of a release too. It holds the logic and the library, and starts each job from there with a state of its own. The library comes with its proofs, so a user's first build proves only their own program, and after that an edit costs only what it reaches. Before that, each step reads only what it needs: today the verdict on an empty program reads 717 MiB of the library's proofs.
6. **A shorter full run.** It starts with the compiler image of an earlier run, builds it again beside the tests, and is red if one byte differs. The longest jobs and tests do less or are divided, Rust parts that didn't change aren't built or linked again, sandboxes lie in memory, and files that nobody reads aren't copied.
7. **The compiler from source.** The result of the first stage of an earlier commit is published, its hash stands in the repository, and a build may start from it. From nothing stays the default. For each release CI builds both ways, and both have to make the same compiler. One of the two long link steps goes, and the other runs beside later stages. The goal without the seed was 80 minutes. It is 100 now, since only about a fifth of the first stage goes into loading its environment for each step, and the rest is the work itself.
8. **The same for other people's projects.** After an edit, `bazel build` takes the proofs that still hold, where today it proves the whole crate again. `rattle-run` does so for those who work without Bazel. A project's own CI can keep proofs from run to run, with an example for GitHub that our CI tests. The guide shows an edit in all three.
9. **Smaller proofs.** This is what makes a first proof and a verdict faster, which nothing kept can. One family of generated proofs is tried first, such as one lemma for all number types. If it isn't clearly cheaper to check, this stops there.
10. **A cache on the disk for large programs,** which anyone can switch on or off. An edit is fastest in a process that keeps running, so that comes first. When the process reaches its limit of memory, the packages that weren't edited for longest go to the disk, and are read back when they are needed. That is the default. Switched on, the cache is also written when the process ends, so the next start finds everything there. Switched off, nothing is written, and what the process drops for lack of memory is made again. The switch covers kept proofs too. The cache belongs to one user on one machine. Of a cache from another run or machine, a build takes only the proofs and never finished code, since nothing could check that again. The cache changes how long a build takes, and never what the program does.

What holds for all of it:

- **The same inputs give the same result, so a full run doesn't make it again.** Its key covers everything that it was made from: each text that was read, each name that was looked for and not found, the step's command and environment, the compiler, the prover, the options and the limits. This holds for proofs and for what is built. A test runs each time, until it names all that it reads.
- **Where an input has changed, kept proofs are only suggestions.** Every statement and definition is made anew, and the kernels check each kept proof again. So a stale or a forged one fails, or it is a right proof. Finding a proof is what takes long, and checking it takes about a fifth of the time. Here the key covers what the compiler handed to AnTT, and not the compiler, or nothing would be left after an edit of the compiler.
- **Full runs take only what a green full run has stored whose commit is in `main` now.** What other runs store serves only trials, and what a fork stores serves nobody. A run stores only what it made itself.
- **A run works on a frozen copy of one commit, and a stored file never changes.** Kept files allowed false verdicts before. Then a text, a limit or a library had changed between two checks in one folder, or a file was saved during a check.
- **Each full run makes a few of the kept results again,** chosen by its commit, so that each one's turn comes within a stated number of runs. If one comes out differently, the run is red, nothing in the store counts any more, nor does a run that took something from it, and what was merged since the last release or run from nothing is proved again.
- **`verdict.sh` takes kept proofs of lemmas and nothing else,** as suggestions, whether or not an input has changed. The check walks from the final statement through all that it reaches, and refuses if anything but a lemma's proof came from the store. The axioms that a proof rests on are worked out anew. The verdict says that it took kept proofs. This needs a review of its own first, against each false verdict that was closed before. Until then `verdict.sh` makes everything itself.
- **A release takes nothing that was kept until kept proofs have earned it.** First the planted proofs of the exit test have to be refused. Then three commits have to run both ways, one of them with an edit of the compiler and one with an edit of the library. The runs with kept proofs must have taken most of them, and have to come out the same: the same result for each target, the same statements and axioms, the same SHA-256 for each program. A difference starts the count again, and so does a change to the key, to the store or to how AnTT takes a kept proof.
- **After that a release follows the rules of `verdict.sh` above, and the same review comes first.** Kept proofs are only suggestions, and both kernels check each one again. The build from source, the packing of the files and upstream's recheck go on starting from nothing, and the freeze for 1.0 reuses nothing at all ([Phase 11](#phase-11-proof-that-it-is-ready-for-production-release-10)).
- **The comparison with public projects keeps what passed with upstream's compiler,** since neither that compiler nor a project's commit changes. What failed is built again.
- **In other people's projects, what comes from another run or machine is only a suggestion,** also where no input has changed: statements, definitions and axioms are made anew, and AnTT's kernel checks each kept proof again. What the same machine made from the same inputs may be taken, as Bazel does today. A step reads a copy of its inputs, so a file that is saved during a check can't get into what is kept. The example for GitHub stores only what a run on the project's main branch made. None of this is a verdict: only `verdict.sh` gives one.
- An incremental result has to be the same as a clean one. A test compares them over many edits, among them those that are easy to get wrong: a new impl that competes with another, a changed layout, a lemma that others look into.

**Exit test:** the table's goals are measured on named commits, with the same machines as before, and the 0.2 seconds also with a release's own files. Five projects from the list of the comparison, each with proofs of its own and named before the first run, come out the same with kept proofs and without after each of three edits: another body, another contract that a caller uses, and a mistake that the proof has to refuse. "The same" means what it means for a release. Each of the three ways of step 8 is used in at least one of them, and both times are published. So is the benchmark against Blood, whatever it shows. After each of a series of edits, a large program comes out as it does from nothing, with the cache on the disk switched on, switched off, and with a very small limit of memory: byte for byte in a new process, and with the same answers and the same errors in a session, which patches its file. Among the edits are a mistake that has to be refused, one that is made while no process runs, and a change of the compiler and of an option over the same cache. The same holds after a file in the cache was damaged or deleted. Each step is done, or was tried and dropped with its numbers. A planted stale proof and a forged one are both refused, also one that a run stored which full runs may not take from.

### Phase 7: Programs proved on Apple Silicon. Release 0.4

This comes before ARM64 Linux because the port that Phase 6 brings in is further along here. By what its documents list as done, it has most of the proof for a macOS program with one thread, and none yet for ARM64 Linux. We haven't checked any of that ourselves. Building and testing on ARM64 Linux without that proof is part of Phase 6. Threads come later: until Phase 9 a program that starts them runs on ARM64, with ordered atomic accesses and plain others as in Rust, but gets no verdict there.

1. Test the ARM model harder, since every ARM proof trusts it. Run random instructions through it, and compare with a Mac's processor, GitHub's ARM machines and [Arm's own specification in Sail](https://github.com/rems-project/sail-arm).
2. Bring in the port's model and proofs of a macOS process, in which a program calls Apple's library directly, by a table of those calls. Finish what is missing. If its proofs of loading, relocation and start-up fall short, take them from [`eugenebokhan/rattle`](https://github.com/anthropics/rattle/pull/3), where they were made for the small bootstrap compiler and with an ARM model of their own.
3. Prove that our file writer, start-up code and calls to Apple's library provide the services that programs can see. Whatever isn't covered is refused.
4. Prove the runtime's own routines on ARM64, such as those that map memory, wait and report a panic. Their proof for x86-64 Linux (`rattle/compiler/backend/runtime/theory`) has 17,000 lines. By our reading, more than half of them can serve every target once they stop naming x86 and Linux, so they move into a crate of their own. What macOS needs besides is written for it, by the same estimate 2,500 to 4,000 lines.
5. Make upstream's independent recheck work for ARM64. Its script assumes x86-64 and Linux.
6. Say in every macOS verdict that Apple's loader and library are assumed to behave as described. No proof can remove that assumption, because Apple publishes no stable interface below them. Name the point below there too.

**Exit test:** a proved build for Apple Silicon gives the same theorem as on x86-64 Linux for upstream's proved single-threaded programs, but for the point below, with no hole and no unlisted axiom. It is proved that a start fits the description for each file that we build and each launch that the system takes, so the theorem can't hold only because no process does. Flipping one bit in the encoder or the file makes it fail. The recheck passes for this target and names the executable that it covers. This is also the real test of the system adapter.

On x86-64 Linux the theorem also says one thing that it doesn't say on macOS and ARM64 Linux, about **open files**: the system never gives a program the number of a file that is still open, unless it asked to replace that file. Upstream's model of Linux keeps a table of open files, and our two models have none. So a proof about one program can't use that fact there. Each verdict for these targets says so, and Phase 11 decides whether 1.0 needs it.

That a start exists is proved beside the theorem, as upstream does on x86-64 Linux. A test compares real processes with the description, as far as it can be seen from outside: one program, started in many ways on ARM64 Linux and in five on macOS.

What the theorem says of a program's end speaks only of fair runs in which nothing from outside kills the process. We proved for our two models that such runs exist: each state that a process can reach lies on one, unless it was already killed there. Upstream's proof for x86-64 Linux says a little less: each such state lies on a fair run, but perhaps on one that is killed from outside. On ARM64 Linux ours holds for the model with several threads too, for each start in which no call waits and threads that haven't started have left nothing behind. Nothing rests on our proofs. They show that this part of the theorem isn't empty.

### Phase 8: Programs proved on ARM64 Linux. Release 0.5

Prove what the ARM theorem still assumes there: start-up code, loading an ARM64 Linux file, Linux's system calls on ARM64, and the step from single functions to a whole process. Phase 7 shares part of the routines' proof. The part that is Linux's own, its clock included, still has to hold on ARM64.

Where memory ends is each target's own in the proofs. x86-64 Linux and macOS keep a program below 2^47. ARM64 Linux usually has addresses up to 2^48, and puts a program's code and stack near the top.

Each verdict for ARM64 Linux names the point on open files of Phase 7.

**Exit test:** as in Phase 7, with the same point left out, on ARM64 Linux. That a start fits the description is proved there too.

### Phase 9: Threads proved on ARM64. Release 0.6

ARM may reorder memory accesses that x86 keeps in order, and upstream's thread proof (`refinement/threads`) relies on x86's order.

1. In a program that can start a thread, put a barrier behind each plain load (`LDR`, then `DMB ISHLD`), and a full one (`DMB ISH`) in front of each compare-exchange, since one that fails doesn't wait for earlier stores, and of each system call. ARM then keeps the order that the proof needs, and the proof stays as it is: it already lets a plain store pass older ones. The loads and stores that ARM orders by themselves (`LDAPR`, `STLR`) stay for atomic accesses, which are aligned. At some unaligned addresses they stop a program, and Linux doesn't turn that off. In three small loops on one Mac, the barrier behind loads cost between nothing measurable and about 9 times the time. Time real programs first. A program with one thread keeps the plain accesses, and so does a build without proofs.
2. Model and prove for both systems what a second thread adds: starting it, waiting, waking and ending, and accesses that have to be split.
3. Prove from Arm's own model of memory that the instructions that we really emit keep the order that `refinement/threads` asks for, atomic updates included, and that each store becomes visible in the end. That is x86's order, except that a plain store may pass older ones. Until then that is an assumption, and each verdict names it. [A machine-checked proof](https://github.com/sourcedennis/armed-proofs) for another mapping, in which every load and store is an ordered one, is a guide. It has no licence, so nothing is copied, and it stops short of real instructions.
4. Give programs with threads their verdict on both ARM64 targets. The point on open files of Phase 7 weighs more here, since all threads of a program share them. Each verdict names it.

**Exit test:** upstream's proved threaded programs get the same theorem on all three targets, but for the point on open files of Phase 7, and pass repeated runs on real ARM machines.

### Phase 10: Fast proved ARM64 code. Release 0.7

Until here, proved ARM64 code comes from the simple generator. In the port's own tests that is about 4 to 27 times slower than its unproved optimizing one, so both stay available and clearly labelled. Phase 11 doesn't depend on this phase. If it gets stuck, the report says how much slower proved ARM64 code is.

1. Prove the optimizing generator's ARM instructions one by one (two are done so far). They are small independent proofs, so this is where sub-agents help most.
2. Connect them to upstream's optimizer proof.
3. Bring plain accesses back into programs with threads, by a theorem about programs without data races. Nobody seems to have published one for programs that run forever, so prove it for a toy language first, and stop there if even that is out of reach.

**Exit test:** a build with `-O3 --no-fallback` gets a verdict on ARM64, and its log shows that the optimizing generator ran.

### Phase 11: Proof that it is ready for production. Release 1.0

This phase adds no features. First it tries to show that the claim is wrong, while things can still be fixed. Then it freezes one commit and collects the evidence on exactly the files that are released.

**Try to break it**

1. **Other people's programs.** Run the list from Phase 4 again, and on ARM64 every project that can run there. Compare `BlackbirdWorks/semaffore-rattle` too, once and on a larger machine, since GitHub's are too small for it. Each difference is fixed, or handled as a breaking change that we want.
2. **New programs.** Fresh agents get only the install command and the guide. They write, prove and run a command-line tool, a network service and a program with threads. The last two then run under load for 5 hours on each target (free machines stop at 6), with no crash, no wrong answer, and memory below a limit set after the first minutes.
3. **Faults.** Take away memory and disk space, kill builds, interrupt an update, damage a cache, and flip a bit in an executable. Each has to end in a clear error, never in a wrong result. Then plant small bugs in every stage of the compiler, report how many the checks catch, and add a test for each real one that they miss.
4. **Maintenance.** Stop the session halfway, and file a bug the way a stranger would. With nobody present, the work has to go on, and the fix has to be found, tested and put out as a prerelease. A repeated agent mistake has to open a lesson, which closes only once the mistake is gone.
5. **An attack.** Astra looks for a program that is compiled wrongly, safe code that corrupts memory, a verdict that is false, or a claim that says too much. It searches the proof checker again too, because upstream's lists of its faults aren't public. It also judges whether what macOS's and ARM64 Linux's theorems leave out about open files (Phase 7) has to be proved before 1.0.

**Then prove it**

6. **Freeze one commit.** Build the release files from it twice on clean machines, to the same bytes. Run every test, every proof and upstream's independent recheck for all three targets, with nothing reused from earlier runs. Then run 30 nights of random tests, side by side where machines are free. A change to the compiler, the library or the proofs makes a new candidate, and starts this step again.
7. **The report.** [`docs/READY.md`](docs/READY.md) states the scope of the claim. Then it has a row for each condition under "What 1.0 means": the claim, whether the evidence is a proof, a test or a measurement, the result, and the command with which anyone can check it. Every limit is listed, and so is [the speed compared with upstream and Rust](rattle/docs/SPEED.md), by a workflow and programs of our own. An outside benchmark such as `rattle-bench` is a stranger's code, which isn't ours to keep working. One workflow writes the report and attaches it to the release with the underlying results, and does so again for every later release.

**Exit test:** every row passes on the exact files that are published as 1.0, and no gap that blocks production is open. Otherwise the version stays below 1.0 and the report says what is missing.

### After 1.0: version 2.0

[The plan for 2.0](docs/VERSION_2.md) has its own page, and so have [its five rules](docs/VERSION_2_RULES.md), [those for services](docs/VERSION_2_SERVICES.md) and [the format of `spec.toml`](docs/VERSION_2_SPEC.md). In 2.0 each program has two parts: a pure one, which is proved, and a small one that names each use of the world, which the compiler tests hard and by itself. It also serves the ninth goal of [INTENT.md](INTENT.md), "Programs that stay up": a service can be replaced by its next version without closing a connection, and one part that fails leaves the rest running. Most of it goes out as 1.1 to 1.5. The new defaults are a breaking change and wait for 2.0, with a tool that moves code over. **Nothing of 2.0, the ninth goal included, is built before 1.0 is out.**

## Left out on purpose

- **For users:** a package registry, editor plug-ins, container images, TLS, an async runtime, a website, Windows, cross-compiling, language features for their own sake, and certification. The community already works on the first five, and the README links to its projects.
- **For agents:** contribution guides, pull request templates, code owners, a guide in every folder, and an orchestration platform. No person works here, so they would only be ceremony.
