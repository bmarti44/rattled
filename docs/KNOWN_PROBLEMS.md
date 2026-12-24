# Known problems

What is wrong with Rattle and Rattled, as far as we know, and the phase of [the roadmap](../ROADMAP.md) that closes it. Version 1.0 can't be released while a problem that blocks production is open.

## The list

[`known-problems.csv`](known-problems.csv) has one row for each problem. Don't read it whole. Search it, as in `grep -i closure docs/known-problems.csv`, or filter it on GitHub.

| Rows | Where they come from |
|---|---|
| `FE1`–`FE69` | Upstream's [known bugs in the front end](../rattle/docs/THREAT_MODEL_DETAILS.md#known-bugs-in-the-front-end) |
| `CT1`–`CT78` | Upstream's [contracts that mislead](../rattle/docs/THREAT_MODEL_DETAILS.md#contracts-that-mislead) |
| `HO1`–`HO18` | Upstream's [known holes](../rattle/docs/THREAT_MODEL_DETAILS.md#known-holes) |
| `AnTT-…` | The 256 rows still marked open in the proof checker's [own record](../antt/docs/soundness-record.md), under its ids. (F) accepts something false, (S) is stale or means something else than it says, (N) breaks a rule and nothing false follows, (Q) answers a question wrongly |
| `I` and a number | Upstream's issue or pull request with that number |
| `RT` and a number | Differences from Rust that our [random tests](../tools/ci/random_tests.py) found |
| Other letters | An inventory made for this project from the source, the documents, two outside audits, the press and public discussions |

- `source` gives the evidence. Line numbers are those of upstream's commit `3237c1496`.
- `silent` means that the compiler, the checker or the library gives a wrong result with no error. That always blocks 1.0.
- `status` is `open`, `fixed`, `refused` (the build stops with a clear error), `limit` (it stays), or `split` (it sums up other rows and closes with them).
- `closed_by` names the test for `fixed` and `refused`, the reason for `limit` (which is stated, so it isn't silent and has no phase), and the other rows for `split`.

A new problem gets a row before anyone works on it.

## In short

| Gap or complaint | Today | Rows | Phase |
|---|---|---|---|
| **Safety and correctness** | | | |
| Builds without proofs aren't memory safe | Operators and indexes are checked now, and where code relies on a contract it needs `unsafe`. Some listed memory bugs are left | `F8`, `F9` | 3 |
| The front end silently changes programs | 56 more listed bugs. The same file can print [1 with Rust and 2 with Rattle](https://github.com/anthropics/rattle/issues/335), even when proved | `FE1`–`FE69`, `F22`, `I335` | 3 |
| Contracts can say less than they seem to | 78 listed traps | `CT1`–`CT78` | 3 |
| The proof checker can accept something false | 6 open cases, and 218 lesser ones. About 1,950 more are on unpublished lists, "mostly right programs refused" | `AnTT-…` | 3, searched again in 11 |
| A library's contract can be false until a whole program is proved | Most of the 18 listed holes | `HO1`–`HO18` | 3 |
| Unsafe defaults | `HashMap` has a fixed public seed, so an attacker can make keys collide. `#[forbid(unsafe_code)]` is ignored | `L15`, `F23` | 3 |
| Foreign code can break a safe program | An enum from C isn't checked, a large stack frame can jump over the guard, and an exported `close` silently replaces the system's | `C6`, `C7`, `S15` | 3 |
| The compiler can hang, crash or run out of memory | A listed hole, "even on a valid program" | `HO18`, `D5` | 3 |
| Nothing is checked at start-up | A missing processor feature or a closed output goes unnoticed | `S7`, `S12` | 4 |
| **Trust** | | | |
| "Proved" doesn't mean that the contract asks for the right thing | The most common technical criticism | `V8`, `V14`–`V17` | 3, 4 |
| The guarantees are hard to find | Spread over long lists of special cases | `M11` | 4 |
| Nobody has read it all | About 13 million lines. Upstream's own record says that no person has read its new proof kernel (`antt/docs/soundness-record.md`) | `K1`, `K3`, `K5` | 1, 11 |
| Nobody maintains it | No releases, no fixes, no way to report a security bug, not even a `--version` | `M1`–`M5`, `M7`, `P9` | 1, 4 |
| It ties users to Anthropic | It is Apache-2.0 and never calls home, but proofs are hard to write without an AI | `M12`, `V18`–`V20` | 4, 5 |
| **Use** | | | |
| It takes hours to build | No downloads | `D1`, `M3` | 1, 4 |
| It runs only on x86-64 Linux | | `S19`, `K25` | 6–9 |
| Real programs hit walls | A program can't start another one, most of the library has no contract that says what it returns, and some safe code gets no automatic proof | `L1`, `L2`, `L6`, `V18` | 5 |
| It is hard to debug | No line numbers or backtraces, and a stack overflow prints nothing | `D9`, `R2`, `R6`, `R7` | 3, 5 |
| Slow spots | For example, overflow checks can make a loop [11 times slower](https://github.com/anthropics/rattle/issues/128) | `P2`–`P5`, `R10`, `I128` | 5 |
| Words such as `spec` are keywords only in some places | [Valid code is refused](https://modulovalue.com/blog/bugs-in-a-verified-parser/) | `F15`, `I100`, `I283` | 3 |
| Errors are only text, and there are no warnings | A `match` arm that can never run goes unnoticed | `D6`, `D7`, `F19` | 3 |
| It is hard to use other people's code | No package manager, and only 11 of the [100 most downloaded Rust libraries](https://github.com/Se9uencer/does-it-work-on-rattle) work | `M8`, `M9`, `L27` | 4, 5 |
| It is hard to learn | Contracts and proofs use a second language, AnTT | `M13`, `D16` | 3, 4 |

These limits stay. Each is stated with its reason, and in every verdict that it affects:

- **From source text to intermediate code** the compiler is tested, not proved. A verdict is about the program and its contracts as the compiler understood them, which `rattle explain` and [`--explain`](WORKING.md#seeing-what-the-code-does) show.
- **Foreign code:** a program that calls it is proved only down to the intermediate code.
- **Resources:** a proved program can still run out of stack or memory and stop, and a panic ends it. Nothing is promised about time or side channels.
- **What the proofs rest on:** the processor and the system as modelled, and the two proof kernels. Anthropic hasn't published its proof of the second one.
- **The proof checker on its own:** AnTT is covered as Rattle's compiler runs it. What only its editor commands or another program's plug-ins can meet stays as [its record](../antt/docs/soundness-record.md) describes it. So does what only its project files can bring about, since no verdict reads one.
- **Operating conditions:** each target lists what has to hold around a program. For example, one that opens its own memory as a file (`/proc/self/mem`) can break anything. A program checks at start what it can, and the list names the rest.
- **The compiler you download** isn't itself verified.
- **Hostile code:** building source from someone you don't trust needs a sandbox.
- **Missing features,** such as `asm!`, memory-mapped files and GPUs, give a clear error.
