# Running tests

<!-- Changed by the Rattled project: a test without a proof has checks, and an unproved module says so in its name, a test may have data, each crate has a default tactic, and a panic without a proof has a message. -->

A `#[test] fn name() { .. }` passes if it returns. Each runs in a process of its own, so an abort or a timeout fails only that test. `#[cfg(test)]` marks other items that only tests use. `stack/BUILD.bazel` shows the `rattle_test` rule, which runs them one at a time with `bazel/run_tests.sh`.

- **A test may have a result,** as `main` may. Then it fails if that is an `Err` or a `u8` other than 0, and nothing can call it. Outside the dialect, one that returns a `Result` has to be `#[unconfined]`.
- **`#[should_panic]`** makes it pass only if it panics, on any thread. With `(expected = "text")`, the message has to have that text.
- **`#[ignore]`** compiles and proves it, but doesn't run it.

A crate's `test_deps` are the crates that only its tests name, as in `checked`. Its `rattle_test` lists the files that its tests read in `data`, and they find them by their paths in the workspace.

## Tests are proved

By default a proved crate's build checks the proofs of its tests and helpers too. Check [the rule](../../docs/REFERENCE.md#a-rules-attributes) for exclusions. With `proves_on_build = False` look for a theorem test of `NAME.tests`, as in [`memo_tests.tests`](../../compiler/base/memo/tests/BUILD.bazel). A theorem test of `NAME` alone omits those tests in that case. A program's `verdict.sh` run also omits its tests. The proved harness has its own compiler check. That is separate from [a verdict on the program](../../docs/THREAT_MODEL.md#which-build-counts).

A test may panic, so a false `assert!` fails only when it runs. Under its crate's `#![total]` or `#![never_panics]`, that takes `panics_only_if { ⊤ }`.

A test can have no `ghost` or `spec` clause, and no `requires` but `requires io`. If it has a result, its `ensures` sees the exit status, as `main`'s does.

What you write in AnTT for tests goes in one of these files, or below it, as in `halves` and `members`.

| For the crate | For its tests |
|---|---|
| `specs/Lib.antt` | `specs/ForTests.antt`, which a clause calls `ForTests` |
| `proofs/Lib.antt` | `proofs/ForTests.antt`, but a `default_tactic` stays in `Lib.antt` |
| `Invariants.antt` or `Impls.antt` | `Invariants/ForTests.antt` or `Impls/ForTests.antt` |

To leave a module of tests unproved, let its name end in `unproved`, and list it in the crate's `unproved_tests`, with a nested one as `a-b`. Its `rattle_test` then has to say `proved = False`, as it does for tests in an `unproved` module or crate. Such a test [checks each operation while it runs](../../docs/REFERENCE.md#a-program-without-proofs), but nothing checks a contract, its own `requires` included.

## Tests that do IO

Only a function with `io` clauses can call one whose only contract is about IO. So a test of such a function says that it may do any IO, and that nothing has done any before it, as in `headers`.

```rattle
#[test]
fn writes_it_all()
    requires io { [] ≡ io.old }
    always io { ⊤ }
{
    assert!(matches!(write_header(2, b"P6\n"), Ok(3)));
}
```

It still has to prove its callee's `requires io`, and the default tactic answers its trivial goals. It can't call unconfined code, such as `println!`.

These tests get an executable of their own, which proves each one's `requires io` with `auto`. So it is `rattle_test` that refuses a false one, and not the crate's build. A crate with no such test skips that executable's proof, unless it calls foreign code.

## Tests don't ship

An ordinary build reads a crate with its tests erased, and reads no `ForTests.antt`. So editing a test changes nothing that the crate ships, nor what its contracts mean. With `--tests` the same steps build a second library, whose theorem is of the whole crate again, and `bazel/harness` has the programs that call it.

`rattle_test` refuses a test's item that changes another item's MIR, unless the crate's root is a `.rs` file. `check.sh` tests this, and needs a sandbox.

## Limits

- In a proved test, outside of an unconfined crate, `panic!` and the assertions have no message. So `should_panic`'s `expected` can't match one, and a failed `assert_eq!` shows no place. With `proved = False`, they show their place and [their text as it is written](../../docs/REFERENCE.md#a-panic-aborts), with its holes. That is what `expected` has to match then.
- A syntax error in a test fails even an unproved crate's build, unless the test is in a file that only tests use.
- In a `.rt` file, `#[cfg(test)]` goes only on an item that isn't a macro's call.
- Impls with the same header are numbered in order, so a test's must come after the crate's own.
- In an unconfined crate `assert!` prints, so a test with `io` clauses can't use it. Return a `u8` instead.
- A test in the crate's root can't be called `main`.
- A crate in `test_deps` can't depend on the crate that is tested, and has to be proved if that one is. That one has to list its axioms and its logic too, so its verdicts print those axioms.
- Tests run on the default allocator, even if the crate has a `#[global_allocator]`.
- The harness uses `std`, so it can't run tests that are inside `std` or a crate below it.
