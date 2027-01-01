# Known problems

What is wrong with Rattle and Rattled, as far as we know, and the phase of [the roadmap](../ROADMAP.md) that closes it. Version 1.0 can't be released while a problem that blocks production is open.

## The list

[`known-problems.csv`](known-problems.csv) has one row for each problem. Don't read it whole. Search it, as in `grep -i closure docs/known-problems.csv`, or filter it on GitHub.

| Rows | Where they come from |
|---|---|
| `FE1`–`FE69` | Upstream's [known bugs in the front end](../rattle/docs/THREAT_MODEL_DETAILS.md#known-bugs-in-the-front-end) |
| `CT1`–`CT79` | Upstream's [contracts that mislead](../rattle/docs/THREAT_MODEL_DETAILS.md#contracts-that-mislead) |
| `HO1`–`HO18` | Upstream's [known holes](../rattle/docs/THREAT_MODEL_DETAILS.md#known-holes) |
| `AnTT-…` | The rows that the proof checker's [own record](../antt/docs/soundness-record.md) marked open when we started, under its ids. (F) accepts something false, (S) is stale or means something else than it says, (N) breaks a rule and nothing false follows ([what that means](#rules-that-antt-doesnt-always-enforce)), (Q) answers a question wrongly |
| `I` and a number | Upstream's issue or pull request with that number |
| `RT` and a number | Differences from Rust that our [random tests](../tools/ci/random_tests.py) found |
| Other letters | An inventory made for this project from the source, the documents, two outside audits, the press and public discussions |
| Higher numbers than these, and `F24` on | Found since, most of them by the judges of our own changes |

- `source` gives the evidence. Line numbers are those of upstream's commit `3237c1496`.
- `silent` means that the compiler, the checker or the library gives a wrong result with no error. That always blocks 1.0.
- `status` is `open`, `fixed`, `refused` (the build stops with a clear error), `limit` (it stays), or `split` (it sums up other rows and closes with them).
- `closed_by` names the test for `fixed` and `refused`, the reason for `limit` (which is stated, so it isn't silent and has no phase), and the other rows for `split`.

A new public problem gets a row before anyone works on it. **For a security problem that [has to stay private](../SECURITY.md#handling-a-report), the private report serves as the record instead.** Keep the evidence and review private. Add or update the public row with approved details at coordinated disclosure.

## In short

| Gap or complaint | Today | Rows | Phase |
|---|---|---|---|
| **Safety and correctness** | | | |
| Builds without proofs aren't memory safe | Operators and indexes are checked now, and where code relies on a contract it needs `unsafe`. Each listed memory bug is fixed, refused or a stated limit. But what the front end accepts is tested and not proved, so [another bug there](../rattle/docs/THREAT_MODEL_DETAILS.md#what-unsafe-code-may-rely-on-without-proofs) can still let safe code corrupt memory | `F8`, `F9`, `F24`, `F29`, `FE123` | 3 |
| The front end silently changes programs | Each listed bug by which a file did something else than with Rust, even when proved, is fixed, refused or a stated limit, such as the order in which an array pattern drops its variables. [Random tests](../tools/ci/random_tests.py) look for others | `FE…`, `F22` | 3 |
| Contracts can say less than they seem to | Of 81 listed traps, 39 are gone, and [the threat model](../rattle/docs/THREAT_MODEL_DETAILS.md#contracts-that-mislead) states the other 42 | `CT1`–`CT81` | 3 |
| The proof checker can accept something false | No listed case is open. Most stay as limits: a text can mean something else than it seems to, or [break a rule](#rules-that-antt-doesnt-always-enforce). AnTT can still accept something false from stale files, from plug-ins, which Rattle doesn't use, or from an axiom of a library that you add, which the verdict names. About 1,950 more are on unpublished lists, "mostly right programs refused" | `AnTT-…` | 3, searched again in 11 |
| A library's contract can be false until a whole program is proved | Of 18 listed holes, 8 are fixed, and [the threat model](../rattle/docs/THREAT_MODEL_DETAILS.md#known-holes) states what is left. So ask for the verdict of the program | `HO1`–`HO18` | 3 |
| The compiler can take very long, or run out of memory | A proof step that fills the memory ends with an error. No step has a limit on its time, and the slow inputs are listed | `HO18`, `D5` | - |
| A proved program checks nothing at start-up | A missing processor feature or a closed output goes unnoticed if you start it yourself. `rattle-run` looks first, and standalone programs without proofs check both, [with limits](../rattle/docs/REFERENCE.md#a-program-without-proofs) | `S22`, `S24` | - |
| **Trust** | | | |
| "Proved" doesn't mean that the contract asks for the right thing | The most common technical criticism. No tool can tell, but each verdict says what it promises, [`--explain`](WORKING.md#seeing-what-the-code-does) shows what a clause means, and a `requires` that contradicts itself is refused where the prover finds it | `V8`, `V14`–`V17` | 3, 4 |
| The guarantees are hard to find | [Summary and review guide](../rattle/docs/THREAT_MODEL.md), with a statement for each verdict | `M11` | 4 |
| Nobody has read it all | About 13 million lines. Upstream's own record says that no person has read its new proof kernel (`antt/docs/soundness-record.md`) | `K1`, `K3`, `K5` | 1, 11 |
| Upstream has no maintenance plan | Rattled has fixes, [private reporting](../SECURITY.md) and signed releases. A record of maintenance is still ahead | `M1`–`M5`, `M7`, `P9` | 1, 4, 11 |
| It ties users to Anthropic | It is Apache-2.0 and never calls home. Proofs are still hard to write without an AI, but any assistant can read [the guides](../skills/rattle/SKILL.md) | `M12`, `V18`–`V20` | - |
| **Use** | | | |
| It takes hours to build | [A release](../README.md#install) installs in minutes, and only building the compiler yourself takes hours | `D1`, `M3` | 1, 4 |
| It runs only on Linux | On x86-64, and on ARM64, [which is tested](../rattle/docs/THREAT_MODEL_DETAILS.md#arm64). A program can have a verdict there. One with threads needs a second compiler for that, which only a checkout builds and no release has. The [checkout recheck](../rattle/bootstrap/recheck/README.md#programs-for-macos-and-arm64-linux) supports the threaded counter with ordered loads. The release workflow checks `cat` with plain loads | `S19`, `K25` | 6–9 |
| Real programs hit walls | Most of the library has no contract that says what it returns, and some safe code gets no automatic proof, which stays: the error names it, and says what to do | `L2`, `V18` | 5 |
| It is hard to debug | No line numbers in debuggers, callers only with [a script for gdb](../rattle/docs/REFERENCE.md#why-did-it-stop-hang-or-take-so-long), and a proved program prints nothing when its stack overflows | `D9`, `R7`, `R13` | - |
| Slow spots | The compiler and some of its code. [What stays slow](../rattle/docs/REFERENCE.md#what-stays-slow) is stated, such as overflow checks that make a loop 10 to 27 times slower | `P2`–`P4` | 5 |
| An edit can get two answers | If a file changes just as a session with `--watch` and `--disk-cache=on` takes over from the process that gave its first answer, it can answer about the old text first, and then about the new one. The second answer was right each time. No release has this | `B21` | 6 |
| The compiler crashed once on a Mac | A segmentation fault in one step, whose cause isn't known. The same step was then good in 146 of 146 runs, so start the build again. Nothing is built on a step that crashed. No release has this | `B23` | 6 |
| It is hard to use other people's code | No package manager, and only 21 of the 100 most downloaded Rust libraries [compile](../rattle/tests/dialect/README.md#rust-libraries) | `M8`, `M9`, `L27`, `L30` | 4 |
| It is hard to learn | Contracts and proofs use a second language, AnTT. [A first program](../rattle/docs/FIRST_PROGRAM.md) takes one example from running to proved | `M13`, `D16` | 3, 4 |

These limits stay. A verdict names those that change what it promises, such as foreign code or a full stack, and points to [the threat model](../rattle/docs/THREAT_MODEL.md) for the rest:

- **From source text to intermediate code** the compiler is tested, not proved. A verdict is about the program and its contracts as the compiler understood them, which `rattle explain` and [`--explain`](WORKING.md#seeing-what-the-code-does) show.
- **Foreign code:** a program that calls it is proved only down to the intermediate code.
- **Resources:** a proved program can still run out of stack or memory and stop, and a panic ends it. Nothing is promised about time or side channels.
- **What the proofs rest on:** the processor and the system as modelled, and the two proof kernels. Anthropic hasn't published its proof of the second one.
- **The proof checker on its own:** AnTT is covered as Rattle's compiler runs it. What only its editor commands or another program's plug-ins can meet stays as [its record](../antt/docs/soundness-record.md) describes it. So does what only its project files can bring about, since no verdict reads one.
- **Files of refused modules:** if AnTT refuses a module, the file that it leaves can list more reads after an edit than after a check from nothing. AnTT may then keep the refusal in a record, and it also lists what the words of the refusal looked at. So these files can be different in their reads, seal and checksums, though the verdict, the errors and what was checked are the same. AnTT never takes such a file for an accepted module's.
- **Operating conditions:** each target lists what has to hold around a program. For example, one that opens its own memory as a file (`/proc/self/mem`) can break anything. A program without proofs checks at start what it can, and the list names the rest.
- **The compiler you download** isn't itself verified.
- **Hostile code:** follow the [isolation and authorization rules](../rattle/docs/THREAT_MODEL.md#security-review) before running any outside code.
- **A few library functions have no proof,** such as `ManuallyDrop::take`. [The reference](../rattle/docs/REFERENCE.md#library-functions-with-no-proof) names them, and says what to use instead.
- **Errors are text,** in [one fixed form](../rattle/docs/REFERENCE.md#errors-have-one-form), and not JSON.
- **Missing features,** such as `asm!`, memory-mapped files and GPUs, give a clear error.

## Rules that AnTT doesn't always enforce

AnTT's pages give many rules for its texts. A row `AnTT-…` that is marked (N) names a place where a text breaks one, and AnTT takes it. The kernel checks every term that comes of it, as always, and the text means what it says. So these rows stay, but don't rely on the rules that they are about:

- **Privacy.** A name or a field without `pub` can still show in another file, or stand inside a term there. No verdict rests on a private name. A body stays shut because its definition is opaque, and no contract can name anything in `proofs/`, because those files come later. So a private field is no promise that only its own file makes such a value.
- **Text that AnTT drops.** If an entry of a tactic's list ends up in no term, AnTT may not report a mistake in it.
- **What a tactic picks.** Of several entries that fit, it may take another than its page says. Its term still proves the type that is stated. In a definition of `specs/`, the choice can matter, so [read what the build states](../rattle/docs/THREAT_MODEL_DETAILS.md#contracts-that-mislead).
- **One text for several places.** If a `_`, a level that is left out or a type serves several names, cases or sides, AnTT can fill it in differently for each. It then means what it means with each written out.
- **The right to unfold.** A text can unfold a definition without the `unfolding` line that it should have. It can't unfold one that no such line could open.
- **Instances.** The order of lines, the spelling, or what was checked before can decide whether an instance is found or refused. Two that fit have to be equal. A marked definition is found only below itself, and a marked member of a `mutual` block only below the block, so inside the block an older instance is taken.
- **The matched variable.** A case of `elim v` can sometimes use `v`, through a `_` or a comparison. If the case names its hypothesis, AnTT refuses `v` itself. In any other case `v` is the value that was matched.
- **Names, marks and levels.** AnTT takes some names, marks and level bounds that its pages refuse. A name still means the nearest thing that has it.
