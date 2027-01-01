# Map of the compiler

<!-- Changed by the Rattled project: a program for macOS has a row where step 10 is explained. -->

This page helps you find the right folder for a change, and its tests. Paths start at this folder unless they are links. [`cli/rattle/src/main.rt`](cli/rattle/src/main.rt) picks the command, and [`driver/`](driver/src/lib.rt) runs steps 1 to 9 for one crate.

## From source text to machine code

| | Step | Where | Takes → gives |
|---|---|---|---|
| 1 | Load | `driver/src/modules.rt`, `syntax/expand/src/erase/`, `syntax/` | Files → items, without what `cfg` leaves out. Bodies stay text. |
| 2 | Resolve | `resolve/`, `syntax/expand/`, `traits/` | Items and the interfaces of other crates → headers with every name resolved, and impls. Macro calls outside bodies are expanded here, in rounds. |
| 3 | Expand a body | `driver/src/macros.rt`, `syntax/expand/` | A body's text → the same with its macro calls replaced |
| 4 | Check types | `typeck/`, with `resolve/` for names and `traits/` for bounds | A body's text → a typed tree, with each method, coercion and borrow explicit |
| 5 | Elaborate | `elaborate/` | The tree → typed bodies (`body/`): `match` as switches, every temporary and drop written out |
| 6 | Admit | `known/` | Typed bodies → the same, tested, so that later steps can't fail on them |
| 7 | Check borrows | `borrowck/` | Typed bodies → errors. It changes nothing. |
| 8 | Lower | `lower/` | Typed bodies and items → MIR (`mir/`) |
| 9 | Compute constants | `driver/src/constants.rt`, `interpreter/` | A constant's MIR → its value. It runs when a value is needed, so a header such as `[u8; SIZE]` sends the crate back to step 2. |
| 10 | Generate and link | `backend/` | Every crate's MIR → an x86-64 executable |

Step 10 depends on the build:

| Build | Starts in | MIR to MIR | MIR to x86-64 |
|---|---|---|---|
| dev, unproved | `backend/build/objects/` | `backend/passes/quick-specialize/` | `backend/codegen/quick/` |
| O3 (`rattle build -O3`), and every proved program, but for macOS | `backend/build/` | [By preset](backend/build/README.md) | [By preset](backend/build/README.md) |
| `rattle build --baseline` | `driver/src/back.rt` | None | `backend/codegen/baseline/` |
| A program for macOS whose build asks for a verdict | `backend/build/plain/` | It empties unused methods, and prunes | `backend/codegen/baseline/` |

A proof takes the results of steps 1 to 8 to `proving/prover/`, in [four steps](proving/prover/src/lib.rt): contracts, theorem, typing and verdict. For the theorem, `borrowck/` gives its solution to `proving/derivation/`, `proving/proof-terms/` turns that into goals and a proof, and AnTT checks it. The verdict's executable then comes from `backend/build/`.

## Folders

Most tests lie in the folder's own `tests/`. "Proof only" means that there is a theorem and no test that runs.

| Folder | What it does | Tests |
|---|---|---|
| `antt/` | Hands projects to the proof checker AnTT, and reads its answers | `antt/tests/` |
| `antt-facade/` | The Rust side of that: AnTT as plain functions | `antt-facade/tests/` |
| [`backend/`](backend/README.md) | MIR to an executable | [Below](#main-parts-of-backend) |
| `base/` | Types that every pass shares: names, ids, spans, errors, small collections | `base/tests/`, and in `memo/`, `shallow/` and `stack/` |
| [`body/`](body/README.md) | Typed bodies, the form between elaboration and MIR | `body/tests/` |
| [`borrowck/`](borrowck/README.md) | Moves, mutability, loans and lifetimes, one function at a time | `borrowck/tests/`, `../tests/errors/lifetimes/` |
| `cli/` | The commands, their arguments, files and error messages. `rattle/` is the whole command, `verified/` one without the prover, `bootstrap/` only the baseline steps. `outputs/` takes an old output away and puts the new one in its place. | `cli/verified/tests/`, `cli/tests/`, `../tests/unproved/`, `../tests/config/` |
| `driver/` | Runs the passes on one crate, finds its files, and redoes only what an edit reaches | `driver/tests/`, `driver/files/tests/`, `../tests/unproved/` |
| `elaborate/` | Typed trees to typed bodies: pattern tests, drops, closure captures, casts, checks of overflow and bounds | `elaborate/tests/`, `../tests/language/patterns/` |
| `encoding/` | The format of the compiler's own files | `encoding/tests/` |
| `engine/` | Runs queries, and after an edit only those that it affects | `engine/tests/` |
| [`interpreter/`](interpreter/README.md) | Runs MIR, for constants and for tests | `interpreter/tests/`, and each `NAME_interpreter_test` |
| [`known/`](known/README.md) | Tests items and typed bodies once for all later passes | Proof only |
| [`lemmas/`](lemmas/README.md) | Definitions and lemmas that the compiler's specs share | Proof only |
| `limits/` | Every limit in the toolchain | `../tests/config/` |
| [`lower/`](lower/README.md) | Typed bodies and items to MIR | `lower/tests/` |
| `mir/` | MIR as the compiler stores it. [`logic/semantics`](../logic/semantics) says what it means. | `mir/tests/` |
| `pool/` | Threads and parallel loops | `pool/tests/` |
| `proving/` | Contracts, goals and proofs | [Below](#main-parts-of-proving) |
| `resolve/` | Modules, imports, names, headers, attributes, a crate's interface, and the order of macro expansion | `resolve/tests/`, `../tests/errors/modules/` |
| [`syntax/`](syntax/README.md) | Lexer and parser. `expand/` has `macro_rules!`, built-in macros, `derive` and `cfg`. | `syntax/tests/`, `syntax/expand/tests/`, `../tests/language/macros/`, `../tests/expansion/` |
| `test-harness/` | Bazel rules and a `main` for the compiler's tests | None |
| `traits/` | Finds the impl or bound that a type needs, and checks impls | `traits/tests/`, `../tests/errors/traits/` |
| `typeck/` | Types of one body. Also refuses a missing `unsafe`. | `typeck/tests/`, `../tests/errors/` |
| [`types/`](types/README.md) | Source types, the items that declare them, unification. `lang_items/` checks the library's special items. | `types/tests/`, `types/lang_items/tests/` |

### Main parts of `backend/`

| Part | What it does | Tests |
|---|---|---|
| [`build/`](backend/build/README.md) | Runs the stages. [`objects/`](backend/build/objects/README.md) compiles a crate at a time, with no theorem. | `build/tests/`, `build/objects/tests/` |
| `passes/` | [`quick-specialize/`](backend/passes/quick-specialize/README.md) for dev, [`optimize/`](backend/passes/optimize/README.md) and smaller passes for O3 | In each pass |
| `codegen/` | [`quick/`](backend/codegen/quick/README.md) for dev, [`optimizing/`](backend/codegen/optimizing/README.md) for O3, and [`baseline/`](backend/codegen/baseline/README.md) for what those two decline | In each generator, and `codegen/tests/` |
| `x86/` | x86-64's instructions, their bytes and the assembler | `x86/assembler/tests/` |
| `abi/` | `layout/`, the [tables](backend/abi/tables/README.md) of generic code, and [foreign calls and exports](backend/abi/ffi/README.md) | In each part, and `../tests/ffi/` |
| `object/`, `link/`, `runtime/` | Object files, the linker, and the code that every executable has | `link/tests/`, `runtime/tests/` |
| [`refinement/`](backend/refinement/README.md) | The theorem about the executable | Proof only |
| [`../targets/`](../targets/BUILD.bazel) | What the shared parts have to know of the target, in one small file for each | Proof only |

### Main parts of `proving/`

| Part | What it does | Tests |
|---|---|---|
| `prover/` | Has AnTT check a program, crate by crate. Start here. | `../tests/prover/` |
| [`statements/`](proving/statements/README.md) | States types, traits and contracts in the logic | `statements/tests/` |
| `descriptions/`, `drafts/`, `validation/` | Describe each item a second time, and prove that the two agree | `drafts/tests/` |
| [`derivation/`](proving/derivation/README.md) | Picks the typing rules that prove a body, and names its goals | `derivation/tests/` |
| [`proof-terms/`](proving/proof-terms/README.md) | Writes each function's goals, and its proof from their answers | `proof-terms/tests/` |
| `goals/`, [`levels/`](proving/levels/README.md) | What a proof may use and in what order, and universe levels | `../tests/prover/` |
| `quote/`, `known-logic/`, `logic-hashes/` | MIR as AnTT terms, and a check that every step uses the same logic | `quote/tests/` |

## What is proved

- **Proved:** the step from MIR to the executable, for a proved program without foreign code. [The theorem](backend/refinement/README.md) says what that means.
- **Only tested:** that steps 1 to 9 give the right MIR. They are proved to be memory safe, and [parts of them more](../docs/THREAT_MODEL_DETAILS.md#what-the-compilers-own-proofs-say).
- **Not covered:** any build without proofs, and the `rattle` executable itself. [The threat model](../docs/THREAT_MODEL.md#what-is-trusted) lists what is trusted.

These crates rest on each other's proofs. So a test or tool with `proved = False` needs `unchecked = True` too, or the compiler asks for `unsafe` at thousands of calls.

## If this is wrong, look here

Run a test from `rattle/` with `bazel test LABEL`, on x86-64 Linux. A target `NAME_run` runs a crate's tests, and the `NAME_test` beside it checks its proofs, which takes longer. For a program, `NAME_interpreter_test` runs its MIR: if that passes and `NAME_test` fails, look in `backend/`.

No function of the compiler may call itself, directly or through others, unless [a list](cli/tests/recursion/library.txt) says how deep it goes. After any change, `./dev test --norun_validations //compiler/cli/tests/recursion:rattle_test` checks that in 15 minutes.

If you add, remove or rename a loop, check its crate's theorem too, as in `./dev test //compiler/resolve:resolve_test`. A function's record in `proofs/Invariants/` has to name each of its loops.

| Wrong | Look in | Quick test |
|---|---|---|
| A file isn't found or parsed | `driver/src/modules.rt`, `syntax/` | `//compiler/syntax/tests:syntax_tests_run` |
| An attribute is ignored or refused | `syntax/expand/src/erase/attribute.rt` drops lints, `resolve/src/attributes.rt` checks the rest | `//compiler/resolve/tests:resolve_tests_run` |
| A macro expands wrongly | `syntax/expand/`. Which macro a call means: `resolve/src/macros/` | `//compiler/syntax/expand/tests:expansion_tests_run` |
| A name means the wrong thing | `resolve/src/names/`, `resolve/src/scope/` | `//compiler/resolve/tests:resolve_tests_run` |
| The wrong method or impl is picked | `typeck/src/checker/methods/`, `traits/` | `//compiler/traits/tests:traits_tests_run` |
| A type error is wrong or missing | `typeck/` | `//compiler/typeck/tests:cases_test` |
| A borrow error is wrong or missing | `borrowck/`. What is moved, lent or dropped, and when: `elaborate/src/walk/`, with guards in `guards.rt` | `//compiler/borrowck/tests:all`, `//tests/dialect/moves/...` |
| A `match` takes the wrong arm | `typeck/src/checker/patterns.rt` (what a pattern means), then `elaborate/src/decisions.rt` | `//compiler/elaborate/tests/arms:arms_interpreter_test` |
| A drop or the order of evaluation is wrong | `elaborate/src/drops/`, `elaborate/src/walk/` | `//compiler/elaborate/tests/order:order_interpreter_test` |
| A cast or an operator is wrong | `elaborate/src/walk/operations.rt` picks a checked, lossy or plain one. `lower/src/emitter/` writes it. | `//compiler/lower/tests:lower_tests_run` |
| A constant has the wrong value | `driver/src/evaluate.rt`, `interpreter/` | `//compiler/interpreter/tests:interpreter_tests_run` |
| MIR is wrong otherwise | `lower/`. `rattle explain` shows MIR, and `./dev diff` what a change did to it. | `//compiler/lower/tests:lower_tests_run` |
| Machine code is wrong, dev | `backend/passes/quick-specialize/`, `backend/codegen/quick/` | `//compiler/backend/codegen/quick/tests/runs:flat_runs_test` |
| Machine code is wrong, O3 | `backend/passes/optimize/`, `backend/codegen/optimizing/` | `//compiler/backend/codegen/optimizing/tests/runs:o3_runs_test` |
| A foreign call or an exported symbol is wrong | `resolve/src/headers/extern_function.rt` reads an export's name, `backend/abi/ffi/hosted/src/boundary.rt` refuses reserved ones | `//tests/ffi/library:c_main_test` |
| A contract means the wrong thing | `proving/statements/`, `proving/descriptions/`. `.dev` with `--explain` [shows what AnTT made of it](../docs/THREAT_MODEL_DETAILS.md#checking-what-a-contract-says). | `//compiler/proving/statements/tests/check:cases_test` |
| A proof isn't found, or a goal is odd | `proving/derivation/`, `proving/proof-terms/` | `//compiler/proving/derivation/tests:derivation_tests_run` |
| A build after an edit differs from a fresh one | `driver/src/scope/`, `engine/` | `//compiler/driver/tests:driver_tests_run` |
