<!-- Changed by the Rattled project in many places. The history says what and why. -->
# Rattle reference

In Rattle each value has one owner, who can lend it to many readers with `&`, or to one writer with `&mut`. It has structs, enums, pattern matching, generics, traits, closures and `async`.

**Where the types can't show that code is safe, Rattle asks for a proof.** The same proofs can show that it is correct.

Most examples here are from our tests.

## A crate

| Path | What it holds |
|---|---|
| `src/` | The code and its contracts, in `.rt` files. Code with no contracts may be in `.rs` files. |
| `specs/` | The definitions that contracts use, in AnTT |
| `proofs/` | The proofs, in AnTT |
| `lemmas/` | Proofs that other crates may import. They are the modules below `specs/Lemmas.antt`, which lists them. With `pub mod Lemmas` in `specs/Lib.antt`, they are `Rattle.CRATE.specs.Lemmas.NAME`. |
| `BUILD.bazel` | A `rattle_library` or `rattle_binary` rule |

```
load("@rattle//bazel:rules.bzl", "rattle_binary")

rattle_binary(
    name = "program",
    deps = ["@rattle//library/std"],
)
```

The rule's name is the crate's, so it has to be an identifier, and not a keyword. The crate's root is `src/main.rt` or `src/lib.rt`. By default, every rule in a Bazel package takes that package's `src/`, `specs/` and `proofs/`, so give a library with proofs and its binary a folder each.

A crate may be in a Bazel module of your own, as [this one](../tests/outside) is. Copy `.bazelversion` there, and write our labels as `@rattle//library/std`, and our flags as `--@rattle//bazel:max_type_depth`. A crate is visible to every package unless its rule says otherwise, but a `rattle_logic` needs a `visibility` for that. Each module checks the logic and the library's proofs again. Call Rattled's `verdict.sh` from that module for [a verdict that counts](THREAT_MODEL.md#which-build-counts) of a target there. It needs the module's `MODULE.bazel.lock` in the commit.

To use somebody else's library, name its Bazel module in your `MODULE.bazel`, pinned by the hash of an archive. Bazel refuses any other bytes. The build then proves the library like your own crates, with the one Rattled that your module names. So you needn't trust its proofs, but do read the contracts and `specs/` that you rely on. A hostile module's build files [can fool the build](THREAT_MODEL_DETAILS.md#the-adversary), so copy the crates of an author that you don't trust under a build file of your own instead. [A library for Rust](../tests/dialect/README.md#rust-libraries) needs one too, since it has none for Bazel.

```
bazel_dep(name = "half")
archive_override(
    module_name = "half",
    integrity = "sha256-ImUJbC9kRcCBKOzO4SaTsFds032niBuPWN4Lw5VNqZo=",
    strip_prefix = "half-1.0.0",
    urls = ["https://example.com/half-1.0.0.tar.gz"],
)
```

A crate then lists it in its `deps` as `@half//PACKAGE:NAME`. `openssl dgst -sha256 -binary FILE | base64` prints what comes after `sha256-`.

A crate's name is its target's, up to the first dot. So a second rule for the same proved source, such as one with `o3 = True`, needs a name like `NAME.o3`. With `whole_program = True` as well, O3 optimizes all of a program's crates as one, which can make it faster.

In `specs/`, `proofs/` and `lemmas/`, a folder `NAME` needs a file `NAME.antt` beside it, with a `pub mod` line for each of its files. `proofs/Invariants.antt` takes no such line. A clause writes `specs.name` for what `specs/Lib.antt` exports, and needs [an import](#imports) for anything else. A file of `specs/` imports its crate's types from `Rattle.CRATE.types`, as in `from Rattle.tree.types use Tree`.

To learn what a crate promises, read its contracts and `specs/`, and whatever they import from `lemmas/`. You needn't read `proofs/`, since AnTT checks them.

To import another AnTT library there, list it in a `rattle_logic`, and give that as the `logic` of the crate and of each one above it, as [here](../tests/prover/libraries/order/BUILD.bazel). One above may list more libraries, but has to keep these in the same order. Read whatever the contracts cite of it, as you would `specs/`. AnTT's warnings, such as for a misspelled pattern, or for a name behind which a type's member and a module's item meet, aren't errors there, so run `antt check` on it. In a named block, `mod NAME .. where` inside a file, a name can still have two meanings with no warning, so give such a block a file of its own.

Such a library can't share a name with one that our logic uses, which [`bazel/BUILD.bazel`](../bazel/BUILD.bazel) lists. One of those is `collections`, AnTT's `port/collections`. [The recheck's scripts](../bootstrap/recheck/README.md) don't mount it, so they fail on a claim or a spec that imports it directly. The name `mathlib` is free, but these rules have no target for the full Mathlib translation.

When a build requests a crate's theorem it checks the crate afresh after an edit. While you work on a large one, `bazel run //PACKAGE:NAME.dev` rechecks only what changed. It gives no verdict. Add `-- --only PREFIX` to check just some functions, or `-- --only PREFIX --explain` to [see what their clauses mean](THREAT_MODEL_DETAILS.md#checking-what-a-contract-says), and run `NAME.tests.dev` for its tests.

A crate's root may say on which targets it works. `#![targets("64-bit")]` is for every target whose `usize` has 64 bits, and each of its dependencies has to be for all of those too. Its goals are proved for every target with 64 bits, but the MIR that they are about is the one for the compiler's own target. `#![targets("x86_64-linux")]` is for that target only: a compiler for another one refuses the crate. Without such a line a crate works wherever its dependencies do, but its goals have to hold for a 32-bit `usize` too. The standard library's contracts can differ too: on macOS, one `read` or `write` asks for at most 2^31 - 1 bytes, so a proof that uses their contracts may need that bound there.

A constant or a static that calls the library, such as `AtomicUsize::new(0)` or `size_of`, needs `const_eval = True` in its crate's rule. So does a `thread_local!`.

A program starts at `main`, which may also return its exit status as a `u8`. The build fails unless the proofs check. A rule with `proved = False` skips its own, and then [the program checks itself](#a-program-without-proofs). A proved crate can't depend on such a crate.

A proved build that passes usually prints nothing. Its verdict prints any axioms, and notes on unusual options, such as changed limits or a small stack. `bazel-bin/PACKAGE/NAME` is the executable, which can stay there after a later build fails.

**That is a development build.** Use `rattle/verdict.sh //PACKAGE:NAME` for an [ordinary verdict](THREAT_MODEL.md#reading-a-verdict) on a program or library in the calling Bazel module, or otherwise in this repository. Commit your changes first. The script builds the committed sources with the supplied compiler, tools and resolved dependencies. In another module it takes the Rattled that the script itself belongs to, whichever `MODULE.bazel` names, and refuses any other module with a local path outside of the commit. Then it has both of AnTT's kernels check all that the proof rests on again. Require status zero and `VERDICT`. Check the statement, lists and any executable in `build/verdicts`. On 4 cores with 16 GB of memory the ordinary verdict took 11 to 21 minutes, up to 10 GB of memory and 9 GB of disk. A [separate recheck](THREAT_MODEL.md#independent-recheck) can assemble a new executable from the checked MIR.

A library's verdict is that of an empty program which links all of it, so it has no executable. A contract can still be false for some callers, so only rely on it from a program with its own verdict. A library gets no verdict if it or a crate below it has foreign code, nor if it allocates and its own `deps` don't have `std`.

`rattle build --unproved` skips all proofs, and needs no Bazel. With `--incremental` it keeps running, and builds again each time you press Enter, redoing only what your edits reach. With `--watch` it builds again whenever a file changes. After each build it prints `ok` or `failed`. With `--watch` it looks at all files again before that. If a file changed during the build, the session discards that answer and tries again. After two late builds in a row, it waits for twice the duration of the last build, with a minimum of 20 milliseconds and a maximum of one second. On a Mac the session links just what the program reaches and signs a new file each time. On Linux a session in memory patches the executable, so the program behaves like a fresh build's but has other bytes. To patch it, the session needs a definition of each `extern "Rattle"` function, such as the allocator's, even if only unreached code calls it. Leaving out unused crates can avoid that.

**A session watches how much memory it holds.** The default threshold is a quarter of the machine's memory or a quarter of the container's limit, whichever is smaller. Set a different threshold with `--session-memory BYTES`. When the session sees that it has reached this threshold, it says so once, releases its copy of the program and starts a new process for each build. Memory use can exceed the threshold between checks or while a new process builds. When a helper process builds the program, the session gives it its name with a hard link after the helper exits successfully. Choose an output on a file system that supports hard links.

**For a program with several crates, `--disk-cache=on` can speed up later `rattle build --unproved` commands** without `-O3`. The compiler keeps intermediate code and interfaces in `~/.cache/rattled/crates` or the same location below `XDG_CACHE_HOME`. Each new process reads the sources again to see which are unchanged. It reuses a crate's intermediate code when the sources, options and interfaces below it match. It then builds the program as a whole, reusing machine code only where the inputs to that code still match. A fresh process should give the same executable bytes with the cache on or off. The first build takes longer to write the files.

A single build with `--disk-cache=on` can read a source or interface more than once. Use ordinary files for it. If a pipe has a writer for just one read, use `--disk-cache=off`.

With `--disk-cache=on`, a session also saves intermediate code for a later process. If at least half the source crates are already in the cache, a separate process can update it before the first answer. A retry without the cache discards the affected entries if it succeeds or reports a different error. If a file of a built crate is a pipe, the session switches to a separate process per build before reading it. Each build that needs that pipe needs a writer, even after the first answer. The cache and the watch leave the bytes for that one reader. Stop the watch before replacing a regular file with a pipe. If the path changes just as the watch opens it, the open can release a waiting writer before the build reads the pipe. While the session builds in memory, a helper rereads the sources to make each later save. With `--watch` it starts after five seconds without an edit and stops at the next edit. With `--incremental` it saves at the end. After a switch to separate processes each build can update the cache directly. With `--disk-cache=off`, neither reads nor writes that cache. The default, `auto`, uses the cache only for separate processes. They can start when the session reaches its memory threshold or takes a built crate through a pipe. In the latter case the cache can first apply after regular files replace the pipes.

A build that adds files trims the cache to 5 GiB, starting with the crates unused for longest. It also forgets what no build has used for two weeks. If the system prevents a removal, the files left still count against the limit. You can remove the cache at any time. A key in `~/.local/state/rattled/here`, or the same below `XDG_STATE_HOME`, ties it to this user and machine, so a copy of the cache is of no use elsewhere. That guards against accidents, and not against somebody who can write your files. That a build over the cache gives the program which one from nothing gives is tested and not proved, and no verdict uses the cache. The three tests of separate builds passed on [macOS 15 and 26](https://github.com/bmarti44/rattled/actions/runs/52562183109). Until a session has passed there too, use `--disk-cache=off` for a session on a Mac, since `auto` can turn it on.

On Linux, a tool that already calls `rattle theorem` can add `--incremental --holds-library` to try several edits over the same dependencies. [This test](../tests/prover/library_held.sh) drives a session and compares each answer with a fresh process. Give the session its own output in a private folder outside all the library folders, including `--logic` and `--checked-logic`. Allow an extra 1 GiB of virtual address space for the checker's stack. Keep the compiler, logic, interfaces, contracts and other inputs below your crate unchanged. With no `--checked-logic`, each copy checks the logic it imports.

Give the session the current crate's specs with `--spec`. Supply contracts only for crates below it. Leave out `--tests` and `--if-io-tests`. With `--misplace`, only `new:NAME` is accepted. An `--explain` request makes a fresh AnTT project to read the clauses.

If the session cannot record the library inputs or finds an output that overlaps them, it refuses to start and leaves any previous result in place. Keep the output folder and the links leading to it unchanged throughout the session. The first check starts immediately. Send one line on standard input for each later check. Read one line on standard output before sending another. An `ok` means the step passed, and `failed` comes with diagnostics on standard error. This mode omits the usual lists of functions. Save a successful theorem before the next request clears it. Closing the input after an `ok` preserves that result. If the session ends without answering, retry the request in a fresh process with a new output path. A changed dependency, a failed copy or the session limits of 500 steps and eight hours can end the session.

By default a proved crate's build checks the proofs of its [`#[test]` functions](../tests/runner/README.md). Check `proves_on_build` and modules listed in `unproved` or `unproved_tests`. The program's `verdict.sh` run leaves out its own tests. Crates that only tests use go in `test_deps`. To call a function with `io` clauses, [a test writes `always io { ⊤ }`](../tests/runner/README.md#tests-that-do-io).

### A rule's attributes

These are the common ones. [`rules.bzl`](../bazel/rules.bzl) and [`proofs.bzl`](../bazel/proofs.bzl) have the rest.

| Attribute | Meaning |
|---|---|
| `deps`, `test_deps` | The crates that it names, and those that only its tests name |
| `o3` | Makes a release build. The default is a dev build. |
| `whole_program` | With `o3`, optimizes all the crates as one |
| `profile` | With `o3`, a file of what ran when it was last measured, which guides the optimizer |
| `fuel` | A dev build's budget for optimizing |
| `stack_size` | The stack size in bytes, when `ulimit -s` is too large. [A library that foreign code calls](../compiler/backend/abi/ffi/README.md#a-library) ignores `ulimit -s`. |
| `processor` | Which processor's `asm fn`s run their code. A verdict with such code holds only there. |
| `const_eval` | Its constants run another crate's `const fn`, or need the layout of another crate's type |
| `crate_edition`, `crate_features`, `crate_env`, `debug_assertions` | The edition (2021 or 2024), `cfg` features, `env!` values and debug assertions of its `.rs` files |
| `proved` | `False` skips its proofs, and [the program checks itself](#a-program-without-proofs) |
| `proves_on_build` | `False` leaves a library's theorem to a `theorem_test` or a verdict that needs it. Check the [test crate](../tests/runner/README.md#tests-are-proved) separately. |
| `unchecked` | `True` leaves out those checks |
| `unproved` | Modules whose names end in `unproved`. Its theorem leaves them out, except for what the crate's other modules use, which still needs a proof. A program that needs the rest at run time gets no verdict. A constant or a static that is computed while compiling may call into such a module. Proofs see only a constant's value, and only a verdict looks at a static's first one. |
| `axioms` | [The axioms](#axioms) that its specs and proofs may use |
| `logic` | A `rattle_logic`, if its specs or proofs import other AnTT libraries |
| `sliced` | Each verdict takes only the items that the program reaches, which is faster for a large library |
| `whole_crates` | Its verdict takes all of the `sliced` crates below it too, and lists in `NAME.verdict.left_out` what the crates' theorems leave out, but for constants |
| `large`, `proof_megabytes` | Its steps of proving reserve more memory |
| `threads` | Threads for each step. Raise it for a large crate. |

### Library functions with no proof

These functions of the standard library have no proof. A program that can reach one gets no verdict, and the error names the function, in a module called `unproved`. So use something else, or build with [`proved = False`](#a-program-without-proofs).

| Function | Why it has none | Use instead |
|---|---|---|
| `ManuallyDrop::take` and `ManuallyDrop::drop` | They move the value out from behind a `&mut`, and whoever lent that still counts on it. So no contract fits. | An `Option` and its `take`, or `ManuallyDrop::into_inner` |
| `String::as_mut_vec` | The bytes have to be UTF-8 again when the borrow ends, and no clause can ask that of a caller. | `mem::take(text).into_bytes()`, and then `String::from_utf8` |
| `Vec::spare_capacity_mut` | `set_len`'s contract can only shorten a vector, so a proof couldn't keep what you write there. | `push`, `extend_from_slice` or `resize` |
| `align_to` and `align_to_mut` of a slice | Nobody has written the proof, which is long. | `chunks_exact` with `from_ne_bytes` |
| `is`, `downcast_ref`, `downcast_mut` and `downcast` of a `dyn Error` | The code compares two types without their lifetimes, and the logic has no rule that they are then the same type. | An `enum` of your errors |
| `downcast` of a `Box`, an `Rc` or an `Arc` of a `dyn Any` | What proves `downcast_ref` is a method of `core`'s `Any`, and `core` can't name a box. | `downcast_ref` or `downcast_mut`, which are proved |
| An `Rc` or an `Arc` made from a `Box` of a `dyn` | Nobody has written the proof, which is long. | `Rc::new(value)`, and let that become the `dyn` |
| An upcast of an `Rc` or an `Arc` of a `dyn`, and a call through one of a method that takes `self` in it | The compiler passes it on as a `Box` that owns no block, and no contract is true of that. | The wanted `dyn` from the start, and `&self` |

`Outline::is`, `address_of_hidden` and `into_parts` have no proof either. They only serve the ones above, so don't call them. [A test's list](../tests/library/whole/left_out.txt) has each such function by its full name.

### A program without proofs

By default a program with `proved = False`, or from `rattle build --unproved`, checks indexes, overflow, division and casts while it runs. If a check fails, it [says where](#a-panic-aborts) and stops. That goes for all of its crates, proved or not, but for the standard library. By hand, those are the crates in `--library-crates`, so name none of yours there.

| You write | A program without proofs |
|---|---|
| `a + b`, `a / b`, `a << n` and the like, on integers | Panics if it overflows or has no result |
| `a[i]`, `&a[i..j]` | Panics if that is out of bounds |
| `n as u8` | Panics if it isn't the same number, but keeps a NaN between floats. Between a float and an integer, it takes whole numbers up to 2^24 for `f32` and 2^53 for `f64` |
| `x + y` on `f32` or `f64` | Checks nothing, so the result can be a NaN |

That is about plain Rattle. The [Rust dialect](../tests/dialect/README.md) has its own checks of operators and indexes in every build, and its `as` cuts a number off, as in Rust. In either dialect the checks can make [a loop over numbers](#what-stays-slow) 10 to 27 times slower.

Such a program, in either dialect, also checks its machine as it starts:

- **The processor,** and that the system has enabled it. Without AVX2, or another part of x86-64-v3 that the compiler uses, the program ends with one line on standard error and status 127, as glibc's loader does if it can't start a program.
- **Descriptors 0, 1 and 2.** If one is closed, it opens `/dev/null` there, as Rust does, so that no file of the program's takes that number. If it can't, it ends in the same way. This takes the system calls `fcntl` and `open`. If a filter makes `fcntl` fail, a closed descriptor stays closed, and nothing says so.

[A library](../compiler/backend/abi/ffi/README.md#a-library) checks only the processor, and then ends its host. A proved program checks neither: [its theorem assumes both](THREAT_MODEL.md#the-machine). Nor does one with a conditional verdict, whose theorem is only about its MIR.

Nothing checks a contract while the program runs. So between crates, what only a proof can show needs `unsafe`, and you vouch for it as in Rust:

- **To call or name a function that has a `requires`,** such as `std::vec::at`, which checks no bound. That goes for the functions of other crates and the methods of traits, unless the clause only passes on what a closure of yours requires.
- **To write an `unsafe impl Sync`.** It also promises that another thread may own such a value, since proofs take each `Sync` type for `Send`. In Rust it doesn't.
- **To write an impl of another crate's trait that has laws,** such as a `PartialEq` by hand, whose `==` has to be symmetric and transitive. Derive it, or write `unsafe impl`. The Rust dialect's [comparisons](../tests/dialect/README.md#comparisons) have no laws, so they need neither.
- **To build or change a value of another crate's type that claims more than its fields' types do,** by a ghost field or an `impl Owns`. Reading or moving one needs nothing.
- **To make a `dyn` of a trait with ghost members or contracts,** also one of your own crate. That is a trait with a ghost member that has no default, or with a method that has a `requires` or promises something. It counts too if the trait only leads to such a one, by a supertrait or a bound on an associated type. Proofs take each ghost member behind a `dyn` for its default, and one without a default for the same in every such `dyn`. So `unsafe` says that this impl keeps its trait's clauses with the defaults, and agrees with every other `dyn` of that trait on the rest. You can't see that from the code around it, so a proof is the better way. Whoever gets the `dyn`, or upcasts it, needs nothing.

Your own crate's functions and types need no `unsafe`, even where a contract of yours then fails. That is a bug, but no harm to memory, since such a function runs its own checked body, and no `unsafe` block in it may count on the contract. So a function, a closure or an `async` block can't have one if it has a `requires`, but for one that only passes on what a closure requires. Make it an `unsafe fn`, or check the condition in its body and leave out the `requires`. A trait's method is no such function, since any impl may stand behind it. So a call of one with a `requires` does need `unsafe`, even if the trait and the impl are your own. As in Rust, a crate with `unsafe` code answers for whatever safe code can do with its public items.

**Unsafe code and contracts need a proof of their crate, or `#[allow(unproved_code)]` in the source.** So a crate with `proved = False`, or in `rattle build --unproved`, says it on the item, its module or the crate. That goes for all that is `unsafe`, for each `extern "C"` block, for each clause, `#[total]` and `#[never_panics]`, and for all that is `ghost` but an import and a plain `Model`. What a macro of the crate can write counts where the macro is defined, so the permission goes there. The permission changes only this: the checks stay, and so does the need for `unsafe`. There are two exceptions:

- `unchecked = True` or `--unchecked` asks for no permission.
- What another crate's macro writes doesn't count, so read such a macro.

Building a library normally checks its proofs. With `proves_on_build = False` look for its theorem test or a verdict that needs those proofs. Building an unproved caller needn't run them. Only a verdict shows what was proved for a program. By hand, `--proved` says that other steps check a crate's proofs.

A crate's proofs change none of this, since they are about callers that keep its contracts. What you may call of the standard library without `unsafe` holds up without that. Eleven small modules of it have [no proof](#library-functions-with-no-proof), and their first lines say why they are safe.

`unchecked = True` in the program's rule, or `--unchecked` by hand, leaves out these four checks, and the need for `unsafe` where only a proof can show something. Then even safe code can corrupt memory. The Rust dialect keeps its own checks. A program is either checked or not, so by hand each of its crates needs that option.

Nothing proves that these checks are enough. [A bug in the front end](THREAT_MODEL_DETAILS.md#what-unsafe-code-may-rely-on-without-proofs) can still let safe code corrupt memory.

## Starting with no proofs

In a module with `#![dialect(Rust)]`, overflow and bad indices panic, a float may be a NaN, and every type that it declares can be dropped. So [this](../tests/first_programs/word_frequency/src/main.rt) is proved safe with no contract and no `proofs/`:

```rattle
fn normalize(word: &str) -> String {
    word.chars()
        .filter(|c| c.is_alphabetic())
        .collect::<String>()
        .to_lowercase()
}
```

That proof says only that the program is safe. It may still panic, run forever or print anything.

A `.rs` file is in that dialect with no attribute, and you can't write a contract in it. Its comparisons and collections have no laws, unless it imports those of `std::lang::rust::native`. Then a handwritten `Eq` or `Ord` [states its function in `specs/`](../tests/dialect/earliest/specs/Impls.antt) and [proves its laws in `proofs/`](../tests/dialect/earliest/proofs/Impls.antt). If that needs a contract on a helper or a closure, rename the file to `.rt` and add the attribute. To add a first contract to a large `.rs` file, you can instead move just that type or function into a small `.rt` file, and the rest is then verified against it. The two dialects can call each other, and [the dialect's README](../tests/dialect/README.md) has its rules. The rest of this guide is about plain Rattle.

## Contracts

The syntax in this section is still changing.

```rattle
#[total]
pub fn max(x: u8, y: u8) -> u8
    ensures { result ≡ specs.larger x y }
{
    if x < y { y } else { x }
}
```

The text in a clause's braces is AnTT, and is never run. It sees mathematical values, so a `u8` is a natural number and a `Vec` is a list. `≡` is equality, `×` is "and", `⊎` is "or" and `→` is "implies". To write just `larger`, add `ghost { from Rattle.CRATE.specs use larger };` to the file. Unlike an AnTT file, a clause can't skip [the import](#imports) by writing a whole path like `std.List.map`.

A variable that a clause binds, in a pattern or by a `let`, a `λ` or a quantifier, needs a name that nothing else has there. In a pattern or a `let`, it begins with a small letter or `_`, and with `_` if nothing uses it. To compare with a constant or a parameter, write `result ≡ Some types.LIMIT`, not a pattern.

A text that can be read in two ways is an error that names both, in a clause and in a crate's AnTT files. With both `◌∘◌` and `◌∘◌∘◌`, or with a hidden one of them, `a ∘ b ∘ c` is such a text. Say which you mean by parentheses, as in `(a ∘ b) ∘ c`, or by the whole name, as in `◌∘◌∘◌ a b c`. If the same operators only group in two ways, as in `if a then if b then c else d`, it is no error: the `else` goes with the nearest `if`. In `specs/`, a definition can't bind a name that it also uses for an item. AnTT warns of that, and of a name behind which a type's member and a module's item meet. Rattle refuses both warnings, but not in `lemmas/`. An operator is left out of the first: one that a definition binds, such as `◌+◌`, and also uses as an item, as in `z + z`, gives no warning.

AnTT reserves some words, so a clause writes a parameter with such a name between marks, as `«data»`. They are `data`, `record`, `module`, `package`, `open`, `elim`, `axiom`, `abbrev`, `unfold`, `unfolding`, `unfoldable`, `ruleset`, `mutual`, `infix`, `infixl`, `infixr`, `Type`, `coe`, `fcoe`, `tcoe`, `com` and `hcom`. No parameter of a proved function can be called `deriving`. A function with a reserved name needs the marks in `proofs/`, as in `abbrev pub «open» {𝓁} : open-given {𝓁, _}`.

A signed integer is a `ℤ`, which has its own operators, as in `x <ℤ pos 100` and `x +ℤ pos 1`. Write -5 as `pos 0 -ℤ pos 5`. This `ℤ` is `RattleIntegers.Integer`'s, and not `std.Int`'s.

[`specs/Lib.antt`](../tests/programs/separate/a/specs/Lib.antt) defines `larger`. It is an `abbrev` so that proofs can compute with it.

```antt
from Prim.Native.Nat use ℕ
from native.Bool use ltb
from std.Bool use cond

abbrev pub larger : ℕ → ℕ → ℕ
larger x y = cond (ltb x y) y x
```

AnTT's `docs/primer.md` teaches that language. In this module, `bazel build @antt_src//:antt` builds the `antt` command. A clause gets [the prelude's names](../logic/generated/src/Prelude.antt), such as `⊤`, but a file of `specs/` imports what it uses, such as `length` from `native.List`.

In `specs/`, a tactic can't choose data that others read, since the text wouldn't say what it found. It can still choose evidence, and that may say more than that something holds: of `P ⊎ Q`, `search` picks a side, which a definition can read. Some types with an index, such as `Fin n`, count as evidence too. So [look closely](THREAT_MODEL_DETAILS.md#contracts-that-mislead) where a contract rests on such a choice. The rules are:

- **In a type, it has to prove a proposition.** That includes the types of fields and of a block's parameters.
- **It can't find a whole term if a part of its goal is data.** So `(k : ℕ) × (k ≡ n)` can't be `search`. Write the data out, as in `(n, search)`. `reify` may, since what it finds comes with the proof that it means the same.
- **It can't change what is nothing but data,** as `rw same x` would from `Tagged b` to `Tagged a` if a `Tagged` only holds numbers. An `rw .. at` is refused only in a definition whose own type holds nothing but data.
- **It can't settle a `_` or an implicit argument** that nothing else does, if a part of the definition's type is data. Write that argument out.

A definition that states a proposition can call any tactic, and so can all of `lemmas/` and `proofs/`. To close a case that can't happen, call one inside `absurd`, as in `absurd (omega never)`.

| Written | Means |
|---|---|
| Nothing | The function has no undefined behavior and does no IO of its own. It may panic, or never return. |
| `requires { P }` | Each function that calls it proves `P`. |
| `ensures { Q }` | `Q` holds if the function returns. For `main` it also covers explicit exits, including nonzero statuses. See [how a program ends](THREAT_MODEL.md#program-logic). |
| `#[never_panics]` | It doesn't panic. |
| `#[total]` | It doesn't panic, and it ends. A system call may block, so total code does no IO, except through a foreign function whose axiom says that it returns. |
| `#[unconfined]` | It may exit and do any IO, such as `println!`. Such a `main` can promise nothing, but may have a `limited_to`. |

Such a function may still do IO through what it is passed or finds in a static, such as a function pointer or a value that it drops. The code that makes that pointer or value needs the permission instead.

The first row also has an exception. If a crate's root is a `.rs` file, or has `#![dialect(Rust)]` and its `main` has no clause or is written by a macro, any function there with no clause about IO is unconfined, even in a plain Rattle module. We call that an unconfined crate.

That holds for a library too, so confined code can't call those functions. To avoid that, give the library a plain root, with `mod all; pub use all::*;`, and put `#![dialect(Rust)]` in that module.

`#![total]` and `#![never_panics]` set a crate's default. A function's `total_if` or `panics_only_if` replaces that, and `#[partial]` cancels `#![total]`, even on `main`, or on a type for its derives. `#![total(derives)]` leaves out each function whose body you or a macro write, and still covers the standard derives, constants and the closures in statics. On a generic function, each mark assumes the same of its bounds' methods. That includes methods that it never calls. If it calls none, write `total_if { ⊤ }` and `panics_only_if { ⊥ }` in place of the mark, so that its callers needn't show anything of them. Most functions can [say the same in a `spec`](../compiler/proving/statements/README.md#naming-the-other-clauses).

A closure keeps its crate's mark even if its function has a `panics_only_if`. To let it panic, give it its own, as in `|it| panics_only_if { ⊤ } { check(it) }`.

Ending assumes that no thread is starved. For an `async fn` it means that each poll returns, and not that the future finishes. No contract rules out running out of stack. A [limit](../compiler/proving/statements/README.md#what-a-call-may-do) can rule out the heap's abort, for code that uses the `try_` methods, as in [this program](../tests/programs/allowing/frugal).

A clause of several lines has to start below its `{`.

What the compiler computes, such as a constant or an array's length, is run and not proved. So its calls assume no `ensures`, and one of a function that asks for a proof needs `unsafe`, in a proved crate too. So does a `dyn` there, as in [a program without proofs](#a-program-without-proofs). A fault in that run is an error, and proofs see only the final value. A goal says that a public constant's value meets its type's invariants. No goal says it of a static, a private constant, or one in a trait or its impl. So to build or change a value there also needs `unsafe`, if its type has a ghost field or an `impl Owns`. To have any of this proved, do it in a `const fn`. A constant that holds a tuple or another crate's type, such as `(1 + 1, 2)`, has its operators' goals instead, unless its rule has `const_eval = True`.

A clause sees what a `&` points to as `x.now`. For a `&mut`, `x.old` is the value at the call and `x.new` is its value when the borrow ends. For a `&mut [T]`, the two are equally long.

```rattle
pub fn push(&mut self, value: T)
    ensures { self.new ≡ self.old ++ [ value ] }
```

Contracts can also describe [IO](../tests/programs/cat/src/main.rt), [locks](../tests/programs/counter/src/main.rt) and [cancellation](../tests/programs/cancel/src/main.rt). For a first proof about IO, start from [`cat`'s](../tests/programs/cat/proofs), and std's lemmas on [IO](../library/std/specs/Lemmas/Io.antt) and [claims](../library/std/specs/Lemmas/Claims.antt). [`std::algebra`](../library/core/src/algebra.rt) has ghost state in an algebra that you define, which [this program](../tests/programs/keyed/in_order) uses to prove what a channel delivers. [`core`'s README](../library/core/README.md#reading-a-contract) has the notation for these, and [the contract reference](../compiler/proving/statements/README.md) has the other clauses.

### Imports

An AnTT file starts with its imports. `from` brings items, and `use` brings a module. An operator's name has a `◌` for each operand.

```antt
from RattleGenerated.Prelude use List, length, ℕ, ◌>◌, ◌≡◌
from Rattle.CRATE.specs.Sizes use IsSmall, limit as bound
use Rattle.core.specs.Text.Utf8 as utf8
```

A `.rt` file puts each one in a block of its own, as in `ghost { from std.List use map };`. [The contract reference](../compiler/proving/statements/README.md#imports) has the rules, and [this file](../tests/prover/imports/src/lib.rt) has examples.

- **`RattleGenerated.Prelude` has the names that a clause gets.** Its `ℕ` is `Prim.Native.Nat`'s and its `length` is `native.List`'s. The `ℕ` of `std.Nat` and the `length` of `std.List`, which AnTT's primer uses, don't fit a clause.
- **A path is whole.** Another file of `specs/` is `Rattle.CRATE.specs.File`, and one of `proofs/` is `Rattle.CRATE.crate.proofs.File`. An AnTT file may also start a path at its own `mod` child.
- **`pub mod File` doesn't let a clause write `specs.File.name`.** Add `pub from File use *` to `specs/Lib.antt` for `specs.name`, or `pub use Rattle.CRATE.specs.File as file` for `specs.file.name`.
- **In a library's contract, `specs` is that library's,** also where a goal prints it. To cite `specs.utf8.encode`, import the path that its `specs/Lib.antt` gives for `utf8`, as above. A `ghost` block refuses `Rattle.core.specs.utf8`.
- **A `ghost` block can't import anything that is named like a library,** such as `text`, `native` or `std`. Rename it with `as`. Importing from those libraries is fine.
- **A named module needs a file of its own.** Only `mod _` may have an indented body.
- **A proof sees inside an `abbrev`.** For an `unfoldable` definition, it imports the name from the file that defines it, and has the line `unfolding NAME` under its signature. Any other stays shut outside its module, so prove a `pub` lemma beside it.

### Each clause

Clauses come after the signature and any `where`, in any order. [This crate](../tests/programs/by_hand/clauses/src/lib.rt) has one of each.

| Written | Means |
|---|---|
| `ensures sum { result.0 + result.1 ≡ n }` | A clause with a name, which a `requires` may have too. Its goal is `returns-clause-sum`, and a caller has it among the call's facts, as `.ensures.sum`. One with no name is `.ensures.value`. |
| `ghost limit: { ℕ }` | A parameter that only clauses see. The caller's `Invariants.antt` gives it, as in `below-ghosts = record { limit = 5 }`. |
| `total_if { forever ≡ false }` | It ends if that holds. A total caller has the goal `-ends`. |
| `panics_only_if { n ≡ 0 }` | If it panics, that holds. With `⊥`, it never does. |
| `canceled { n.new ≡ n.old }` | On an `async fn`: it holds if the future is dropped before it is ready. |
| `requires io { io.old ≡ [] }` | Of the caller's own system calls so far |
| `always io { specs.Own (λ calls. length calls ≤ 1) io.log }` | It holds after each system call that the function makes. |
| `ensures io { length io.new ≡ 1 }` | Of those completed calls on return, or also on explicit exit for `main` |
| `requires* { specs.bytes_at place size }`, `ensures* { .. }` | Raw memory that it takes, or gives back. These need [a proof by hand](BY_HAND.md). |
| `spec { λ run. limited_to (λ _ _. no_effects) this-clauses run }` | [A limit](../compiler/proving/statements/README.md#what-a-call-may-do) on what it does. The inner `λ` binds the call, and then each parameter. |

A closure's clauses follow its result's type, and its body is then a block.

```rattle
let next = |n: u8| -> u8
    requires { n < 9 }
    ensures { result ≡ n + 1 }
{ n + 1 };
```

A claim that relies on a hash has to name the two inputs that might collide. For example, `result ≡ file ⊎ Collision` is always true if `Collision` only says that some two inputs share a hash, since some always do. Write `result ≡ file ⊎ Collide result file` instead, where `Collide a b` says that `a` and `b` differ but have the same hash.

### Invariants and models

A `ghost` field states a type's invariant. Code that makes or changes such a value proves it, and code that has one may assume it. An `impl Model` says what clauses see of a type, here a number in place of its fields.

```rattle
use std::marker::Model;

#[derive(Drop)]
pub struct Even {
    n: u8,
    ghost even: { n % 2 ≡ 0 },
}

impl Model for Even {
    ghost Value = { ℕ };
    ghost Even = { λ n. n };
}

impl Even {
    #[total]
    pub fn new() -> Even
        ensures { result ≡ 0 }
    {
        Even { n: 0 }
    }
}
```

A trait can have ghost members too, which its clauses name and each impl defines. This is from [a program's crate](../tests/programs/impl_trait/cards/src/lib.rt), and [the contract reference](../compiler/proving/statements/README.md#a-traits-methods) has the rules.

```rattle
pub trait Score {
    ghost value: { Self → ℕ };

    fn score(&self) -> u8
        ensures { result ≡ value self.now };
}

impl Score for Card {
    ghost value = { λ it. it.rank };

    fn score(&self) -> u8 {
        self.rank
    }
}
```

### Empty slots and snapshots

A `std::slot::Slot<T>` is room for a `T`, with no flag. A clause sees an `Option T`, so a buffer that is partly full can be safe code. Its `put`, `get`, `get_mut`, `take` and `clear` are safe, and all but `put` require that it is full.

```rattle
pub struct Stack<T> {
    slots: [Slot<T>; 8],
    len: usize,
    ghost packed: { len ≤ 8 × specs.AreFullIn slots 0 len },
}

impl<T> Model for Stack<T> {
    ghost Value = { List T };
    ghost Stack = { λ slots len. specs.contents (specs.take len slots) };
}

impl<T> Stack<T> {
    pub fn pop(&mut self) -> T
        requires { 0 < length self.old }
        ensures { self.old ≡ self.new ++ [ result ] }
    {
        self.len -= 1;
        self.slots[self.len].take()
    }
}
```

`slot::empty_array()` makes the array, and `slot::values` lends full slots as a `&[T]`. [`core`'s specs](../library/core/specs/Unsafe/Slot.antt) have `AreFullIn` and `contents`. [The proofs](../tests/programs/by_hand/slots/proofs) take two lemmas on lists, and `Stack-is_parametric`, since the invariant [mentions a `T`](../compiler/proving/statements/README.md#invariants). A slot never drops its value, so a derived `Drop` leaks what is left.

A `std::cell::Seen<T>` is a snapshot that takes no space. After `let before = Seen::of(&x)`, `before.1` is the value that `x` had. A field can keep one, so an invariant or a model can speak of a value that the code no longer has.

```rattle
#[derive(Drop)]
pub struct Countdown {
    start: Seen<u32>,
    left: u32,
    ghost within: { left ≤ start.1 },
}
```

## Proofs

For most safe code, the compiler proves the part about memory and leaves you a list of named goals. It prints each open goal with the facts that you can use. `max` has one goal, and [its proof](../tests/programs/separate/a/proofs/Lib.antt) calls a tactic for each branch.

```antt
from RattleGenerated.Prelude use ThisTarget
mod proofs ⦃this_target : ThisTarget⦄ where

use Rattle.a.crate.needs as needs
from std.Logic use inl, inr

pub max {𝓁} : needs.max-needs {𝓁}
max = record { returns = λ known. elim known.if-x-y.branch [ inl way ↦ grind_qf | inr way ↦ grind_qf ] }
```

Here the crate is `a`. `Rattle.CRATE.crate.needs` has each function's goals, and `Rattle.CRATE.crate.given` has what `Invariants.antt` gives it.

A proof file that cites a goal starts with the first two lines, since contracts take the target as a parameter. They also take a universe level, so an answer binds `𝓁` and passes it on. The name after `mod` is `proofs` only in `Lib.antt`, and is [usually the file's own](../compiler/proving/statements/README.md#a-usizes-width).

[The default tactic](../compiler/proving/derivation/README.md#answers) tries each goal that you haven't answered. `proofs/Lib.antt` can give it more lemmas.

Write `?` for a part that is missing, and the build prints what it needs. A probe `{! e !}` is a hole too, and the error also says whether `e` fits. In a crate, `bazel run //PACKAGE:NAME.dev` stands for the primer's `antt check --allow-holes`. AnTT's `info`, `type` and `nf` work only on an AnTT project of your own.

To prove a fact once for several goals, state it in the body with `prove!`.

```rattle
let (left, right) = (a / 2, b / 2);
prove! { left + right < 256 };
left + right
```

That adds the goal `prove`, and later goals get its fact as `known.prove`. It is never run, and it is no part of the contract. It can also name an argument as it was on entry, as `args.a`. For a `&mut` variable `n`, `n.old` there is what it points to now. [Here are more examples](../compiler/proving/proof-terms/tests/examples/claims).

A loop's invariant goes in [`proofs/Invariants.antt`](../tests/programs/vec/app/proofs/Invariants.antt), with a decreasing measure if the loop has to end. An invariant sees what a `&` variable points to as its `.now`, and a measure sees it directly. If a function mentions a type like `String`, its answers and invariants may have to take [that type's hidden part](../compiler/proving/statements/README.md#hidden-parts).

A recursive `f` that has to end gives a size there, as `abbrev pub f-size`.

That file also gives a call's ghost arguments. If the caller has parameters whose types have no lifetime or type parameter, they are a function of one record that holds those, as in `λ args. record { limit = args.value + 1 }`, or `λ _.` if it needs none of them. Where a call passes `Brand` for a trait with no methods, it gives that trait's members in [the same way](../compiler/proving/proof-terms/tests/examples/ghosts/proofs/Invariants.antt).

Code that uses raw pointers is [proved by hand](BY_HAND.md) in separation logic, which is much more work. For now, [so is some safe code](../compiler/proving/derivation/README.md#when-you-prove-by-hand), such as [a `join` that has to end](../library/std/README.md#threads-and-locks).

### A loop

This function is in a crate named `spikes`, whose `specs.above` counts a list's numbers that are above a limit.

```antt
abbrev pub above : ℕ → List ℕ → ℕ
above _ [] = 0
above limit (x ∷ rest) = cond (ltb limit x) 1 0 + above limit rest
```

```rattle
#[total]
fn count_above(readings: &[u32], limit: u32) -> usize
    ensures { result ≡ specs.above limit readings.now }
{
    let mut count = 0;
    for &x in readings {
        if x > limit {
            count += 1;
        }
    }
    count
}
```

Here is its `proofs/Invariants.antt`. The loop is named after its variable, and `x-iterator` is the list of what is left. The first half of the invariant gives the `ensures`, and the second shows that `count` doesn't overflow. The default tactic proves each goal.

```antt
from RattleGenerated.Prelude use ThisTarget
mod invariants ⦃this_target : ThisTarget⦄ where

from Rattle.spikes.crate.given use count_above-given
from Rattle.spikes.specs use above
from Prim.Native.Nat use ℕ, ◌+◌, ◌-◌, ◌≤◌
from native.List use length, take
from std.Path use ◌≡◌

abbrev pub count_above {𝓁} : count_above-given {𝓁, _}
count_above = record {
  loop-x = λ now. (now.count + above now.limit now.x-iterator ≡ above now.limit now.readings.now) × (now.count + length now.x-iterator ≤ length now.readings.now);
}
```

This loop needs no measure. One that does has a second field, such as `loop-index-measure = λ now. length now.bytes - now.index`.

### Axioms

By default a proof can use no axiom. To allow excluded middle or choice, list it in the crate's rule:

```
rattle_library(name = "shapes", axioms = ["Prim.Axiom.lem", "Prim.Axiom.ac"])
```

`lem` is only for propositions, and `ac` only for sets. AnTT's `crates/antt-elab/prelude/Axiom.antt` states both.

Each crate above this one has to list those too, as does its `rattle_test`. The verdict prints each one's name and type, and writes that list to `NAME.verdict.axioms`. A test's list is `NAME_harness.verdict.axioms`, for its tests with `io` clauses too. [The threat model](THREAT_MODEL_DETAILS.md#with-axioms-in-proofs) says what that verdict trusts.

A `rattle_logic` lists the axioms that its libraries use or declare, and a crate may list those by their whole names. The rule `antt_library` lists those that the library's own project file does. An axiom can't be in a named block, so give that block a file of its own. A crate can't declare its own. Run by hand, a step that lists a library's axiom needs `--checked-logic`. [This example](../tests/prover/axioms/BUILD.bazel) adds AnTT's classical reals, and a library with an axiom.

## The language

### Operators need a proof

| You write | You prove |
|---|---|
| `a + b`, `a - b`, `a * b`, `-a` | It doesn't overflow. |
| `a / b`, `a % b` | `b` isn't zero, and the quotient doesn't overflow. |
| `a << n`, `a >> n` | `n` isn't negative, and is less than `a`'s number of bits. |
| `a[i]` | `i` is in bounds. |
| `&a[i..j]` | The range fits, and on text it falls on characters' boundaries. |
| `n as u8` | The number fits. |
| Arithmetic on `f32` or `f64` | The result isn't a NaN. |

A proved program checks none of these at run time. Use `wrapping_add` and the like to wrap, and `std::num::MaybeNan<f64>` to allow a NaN. `num::casts::FloatCast` casts a float to an integer by saturating. A float literal with no suffix is a `MaybeNan` where one is expected, as in `m * 2.0`, but not `2.0 * m`.

Only the operators and `f64::sqrt` have that goal, so an `f64` can still be a NaN in a proved program. For example, `mul_add`, `hypot`, an iterator's `sum` and a generic `Add` can each give one. `MaybeNan::new` takes an `f64`, and `MaybeNan::<f32>::new` an `f32`. A float argument may be a NaN, so the default tactic doesn't prove even `a * 2.0`. [This function](../tests/programs/quadratic/roots/src/lib.rt) has clauses about floats, and [here](../tests/programs/quadratic/roots/proofs/NoNan.antt) is its proof.

### A type is linear unless it has `Drop`

A linear value has to be used up, and letting it go out of scope is an error. With `#[derive(Drop)]` it is dropped there instead, and `Copy` types need nothing. Generic code that drops a `T` needs `T: Drop`. A pattern that names every field uses the value up, and its `_` fields are dropped when the value would have gone out of scope. This doesn't rule out a leak, since safe code can leave a linear value in a cycle of `Rc`s, a static or a `Slot`.

A `match` uses up a linear enum only if each arm takes its linear fields. That includes an arm that panics, so write `Some(_rest) => unreachable!()`. A `for` loop drops its iterator, so take linear items with `while let`.

A recursive type's derived drop is total only if you mark the type `#[total]`, or its crate, and give its size in `proofs/Invariants.antt`, as in [`Tree-impl-Drop-drop-size`](../tests/programs/separate/c/proofs/Invariants.antt).

```rattle
#[derive(Drop)]
struct Pause {
    is_over: bool,
}
```

That derive asks `Drop` of each type parameter, even one that is only in a `PhantomData`. `#[derive_where(Drop)]` derives it without those bounds.

A destructor is `fn drop(&mut self) { .. }`. Only the compiler calls it, and it then drops each field, so a type with a linear field can't have `Drop`. Nothing can move a field out of a type with a destructor, so use `mem::take` or an `Option`. `ManuallyDrop::take` does it too, but [has no proof](#library-functions-with-no-proof). To consume a container of linear items, [take its parts and call the unsafe `mem::forget_linear`](../tests/programs/linear/src/main.rt). If the type has a `pin` field, write `&pin mut self`.

`fn drop(&mut self);`, with no body, only drops the fields, so a pattern that names every field can still take the type apart, as in `let Holder { bytes, rest: _ } = holder;`. A field can't be moved by itself. Use it in place of the derive when a drop needs its own bounds or contract. Otherwise it counts as a destructor, so the type can't be `Copy`.

### A panic aborts

Nothing unwinds, no destructor runs, and the process dies by `SIGILL`. Most panics print a message to standard error first. What it says depends on the crate that panics:

- **In [an unconfined crate](#contracts),** proved or not, it says where, as in `panicked at src/main.rt:12:9:`, and the reason comes on the next line. `panic!`, `assert!` and their like print their message with its holes filled, and `expect` and `unwrap` show the value of an `Err`. `#[unconfined]` on `main` doesn't make a crate one.
- **In any other crate [that has checks](#a-program-without-proofs),** as all of yours do in a program without proofs that isn't `unchecked`, it says where too. But `panic!`, `assert!` and their like print their message as it stands in the source: `no room for {count}`. Without one, they print `explicit panic` or `assertion failed`.
- **In the rest,** they print nothing, and other panics print their reason without a place.

In every crate, a panic inside the standard library has a place only if the library passes on its caller's, as `unwrap`, `expect` and indexes of slices do. The message about a range doesn't say its bounds. More would change the library's code, which proved programs contain too.

A program that can't go on for lack of stack or memory, or that needs a type which is too large or too deeply nested, dies by `SIGTRAP`. So do a full table space and a thread that can't start. If it was built without proofs, it first writes a line to standard error. That is `ran out of stack` if it can tell, and else a common line that begins with `ran out of stack or memory`. It can't always tell for a frame of over 4 KiB, for a generic function's values, whose size only its caller knows, before `main`, or where foreign code has used up the stack. If generic code needed a type that is too large or too deeply nested, or its tables are full, most programs say that in a line of its own, which names the options that help. If a function has only a pointer to such a type, or a `dyn` hides it, the program may write the common line. If standard error is a full pipe that nobody reads, the program waits there and doesn't end, as after a panic's message. A proved program writes nothing, since its theorem covers each system call that it makes, and allows none for a message. Where a program can handle a lack of memory itself, as with `try_reserve`, it gets an `Err` and goes on.

### Generic code is compiled once

A generic function takes its types' sizes and methods at run time. It is also proved once, for every type that meets its bounds.

An executable reserves 256 MiB of address space for the tables that hold those, and its rule's `table_space` sets how much. Under a `ulimit -v` that is too low for that, it dies by `SIGSEGV` with no message. Tables are never freed, and a program that fills that space aborts, even a proved one. A function that keeps the values of many opened `dyn`s at once may need [a table for each combination of their types](../compiler/backend/abi/tables/README.md). A block around each opening avoids that.

A build picks how deeply types may nest, with `--//bazel:max_type_depth` (`--max-type-depth` on the compiler's command line). The default is 128, and all of a program's crates share it, so a step refuses code that was built with another. The compiler refuses a deeper type, or one that is too large or contains itself, wherever it knows the whole type. A generic function's own types depend on its caller, so a call that gives it such a type compiles, and aborts as the program runs. A recursion may grow its types until then, or until a function's generic arguments nest twice that deep. Each impl behind a bound counts as a level there, so a recursion that adds three impls with each call aborts after about 85 calls. A crate's proof holds for the build's depth and any larger one, or from its rule's `needs_type_depth` up.

Such a call aborts as it begins, even if only a branch that doesn't run has a variable of that type. So may a method behind a `dyn`. A type that is only named, or is behind a pointer, needs no layout. A proved program aborts too, since its theorem allows that, and says nothing. To find the call:

- Build without proofs. As it dies, the program says that it was one of these or a full table space, though not which, nor where.
- Build at O3. A note names the function if the optimizer tried to make a copy for that type.
- Run `rattle interpret`. It says `aborted: TypeOverflow` and then names the function. It doesn't see arguments that only nest too deeply behind pointers, or a full table space.

Then put a large or recursive type behind a `Box` or a `Vec`, or raise `max_type_depth` or `table_space`.

### The compiler may give up

A macro, a constant or a search for an impl may never end, so the compiler stops at a limit and refuses the crate. The error names the option that raises the limit, such as `--max-macro-depth` (`--//bazel:max_macro_depth` in Bazel), and `rattle --help` lists them all. Crates may be built with different ones, and we know of only one that changes what a crate means: when `--max-implied-bounds` runs out, a `for<'a>` bound can silently be stated in another form. In the cases that we tried, AnTT refuses a call between two crates that disagree on it, as a "compiler bug".

A step has no limit on its whole time, so run it under `timeout` where that matters. A check of proofs stops with an error once it holds nine tenths of the memory and swap that the machine or its container lets it have. A Mac makes swap when it needs it, so there up to 8 GiB of swap count, but never the last 4 GiB that are free on the disk, and a check may fill several GiB of the disk for a while (9 on a Mac with 7 GiB of memory). With fewer `--threads` it holds less, and in Bazel `large = True` gives a theorem fewer.

### Errors have one form

`rattle` writes its errors to standard error as text in this form, which scripts may read, and then exits with status 1. There is no JSON.

```
error: MESSAGE
  --> FILE:LINE:COLUMN
   |
12 | the line of the source
   |     ^^^^

found 1 error
```

Lines and columns count from 1, and a column counts characters. Lines that start with `note:` may follow, and may name more places as `at FILE:LINE:COLUMN`. More of the message may stand below the source. An error that is about no place in the source has no `-->`, and one about the command line, a file or the whole program has no count either. The count is of all errors, though only the first 100 are shown. A run that succeeds may write lines with `note:` to standard error too, so only the status tells whether it failed.

### Every type has a size

A `&[T]` or a `Box<dyn Trait>` is a library struct of two words. `str`, `[T]` and `dyn Trait` aren't types, so they can be the argument only of an item that has a form for them. A crate can give [its own pointer](../tests/programs/owner/pointer/src/lib.rt) one for a `dyn`.

### Threads

- A plain `Mutex` needs no proof, and may deadlock. A `Mutex<T, Leveled>` may be given a number, its level, which is a ghost argument of `Mutex::with_level`. [`Invariants.antt`](../tests/programs/counter/proofs/Invariants.antt) gives it, as in `with_level-locked-ghosts = record { level = some 0 }`. In a function with parameters it is `λ _. record { level = some 0 }`. You prove that such locks are taken from the highest level to the lowest, and that each guard is dropped or unlocked. Only a program whose `main` is `#[total]` is proved free of deadlock. Such a `main` can't read or write, so its only output is its exit status.
- Levels help in partial and async code too. While a lock with a level is held, every call must be total, so the proof catches taking it again, or waking or dropping a `Waker` under it.
- Dropping a `JoinHandle` detaches its thread.
- A `Relaxed` atomic acts as an acquire or a release.

### Vectors

`Simd<T, N>` has `N` lanes, a power of two up to 64. Its operators need no proof: integers wrap, and a shift takes its amount modulo the width. So unlike a lone `f32` or `f64`, a lane may become a NaN, with any bits.

A clause sees the list of its lanes, and each contract says [what happens in one lane](../library/core/specs/Numbers/Simd.antt). A comparison gives a `Mask`, and that file's `bools` says which of its lanes are set. Your `specs/` imports what it needs of these, as [here](../tests/prover/vectors). [A ruleset](../tests/library/simd/contracts/proofs/Lib.antt) proves simple goals.

A cast from or to floats works a lane at a time. `simd_swizzle!` calls `swizzle` or `shuffle`, which panic at an index past their vectors, as `extract` does. Such a call is one operation if its types are known and its indices are literals, and otherwise works a lane at a time. `reverse`, the rotations, `interleave` and `deinterleave` use such operations on 16 bytes, and on 32 whose lanes have 8 or 16 bits. For a table lookup, `swizzle_dyn` takes its indices as a vector and gives 0 for one that is past the end, and `swizzle_dyn_within` does that in each block of lanes. Lanes of `usize` have no casts or arithmetic.

An integer `/` or `%` works a lane at a time, and panics at a divisor of zero. `strict_add` and `strict_sub` panic where a lane overflows, and the `unchecked_` forms require that none does, so [their results are exact](../library/core/specs/Numbers/Lanes.antt).

Code that is generic in the count needs `LaneCount<N>: SupportedLaneCount`. Code that is generic in the lanes also needs `T: Lanes<N>`, and a bound for each operator.

### What stays slow

[Speed](SPEED.md) has measurements against Rust and upstream's compiler. These are the known slow spots:

- **A loop that checks sums or products of its data for overflow.** It takes one element at a time, where a loop without the checks takes eight and more. A matrix product of `i32` ran 4 to 14 times slower with them, depending on the processor. Every program without proofs has these checks, and the Rust dialect has them in each build. Rust has the same problem: with `-C overflow-checks=on`, `rustc` made that loop 3.3 to 7 times slower, depending on the processor. Checks of an index often move out of the loop, but not always: through `&Vec` the same product ran 27 times slower, so lend slices. There are four ways out:
  - Write the loop in plain Rattle and build the whole program proved. Then it has no checks. A proved crate in a program without proofs keeps them.
  - Write `wrapping_add` and `wrapping_mul`, if wrapping is what you mean.
  - Use `Simd`, whose operators wrap. `strict_add` and `strict_sub` panic instead.
  - In plain Rattle, build with [`unchecked = True` or `--unchecked`](#a-program-without-proofs), and vouch for the whole program yourself.
- **`thread::join`.** Each call starts a thread. That takes about 20 microseconds, or about 50 in a program that libc starts. Rust's `thread::scope` took 30 to 36 on the same machine, so ours costs less with our runtime and more with libc. So split work only if each half takes much longer than that.
- **A large array in a value that a function returns.** Each value made fills its array, even if nobody reads it. For 256 bytes that took 9 more instructions a call in our test, and no time that we could measure. But one project's router ran 2.5 times faster with the array inside an enum, and we don't know why: in our test that enum took 1.4 times as long, since it is made aside and then copied. So measure both. The caller could also lend the array as `&mut`, which nobody has measured. Then no call fills it, and it keeps what the last call wrote.
- **A cast of a `Simd` from or to floats.** It works a lane at a time. A plain loop over slices is better for `i32` to `f32` or `f64`, or between the two floats.
- **Any short loop, by chance.** Where a loop lies in the program can make it about 10% faster or slower, and a change elsewhere moves it. We don't align loops. To compare two builds, count instructions too.

### Lints

The lints are `unsafe_code` and `unproved_code`. `#![forbid(unsafe_code)]` and `#![deny(unsafe_code)]` on a crate or a module, or without the `!` on an item, make an error of each `unsafe` in it. The type `unsafe fn()` is no unsafe code, but nobody can tell what a macro makes of its tokens, so each `unsafe` counts in a macro's call or rules, and in a type with a derive in a function's body: use a type alias there. [As in Rust](../tests/dialect/unsafe_code/src/main.rs), `#[allow(unsafe_code)]` lifts a `deny` but not a `forbid`, and what another crate's macro writes doesn't count. A macro of the crate that can write unsafe code can't be called there, nor anywhere else in the module around such an item. If another macro wrote it, what counts instead is where its unsafe code stands in the source. In a function's body, a `deny` or `forbid` is an error, except on a member of an item there: put it on the whole function or its module. One that a macro's caller hands to it may have no effect: none in a body, and none on `unsafe` that the macro itself writes. An `allow` in a body has no effect either, and nor has any other lint, at any level. This lint reads only the code, so it says nothing of the build's `unproved`, `unchecked` and `axioms`.

`unproved_code` has the same levels, and starts at `deny` in a crate that nothing proves. Only an `allow` with its name by itself permits such code: `warn`, `expect` and a name with a path, as in `allow(lints::unproved_code)`, are errors where an `allow` would count. If a macro writes that name, it permits nothing of what the caller writes. It is about [unsafe code and contracts without a proof](#a-program-without-proofs), so in a proved crate it finds nothing. An item gets one error, for the first. Errors in bodies, such as those of types, show only once there is none of these. A macro that has the permission may be called anywhere: a `deny` or `forbid` around the call, or one that the caller hands to it, is only for what the caller writes.

### Other rules

- Each impl of a trait verifies the provided methods that it inherits, which can take a lot of memory for a large trait. If no impl overrides a method, mark it `final` to avoid this.
- If a generic call is refused over a bound like `F: Fault<Halves<S>>`, try stating the inner type's bound before it, as in `where Halves<S>: Source`.
- Calling an `F: Fn(u8)` has a goal for that closure's `requires`, unless `F: Unconditional`.
- A written `PartialEq` or `Ord` states its function in `specs/Impls.antt`, and proves its laws in `proofs/Impls.antt`.
- `unsafe` marks where the borrow checker isn't enough and safety is shown in the logic, as in a `Drop` impl with `#[may_dangle]`.
- A type may have several impls of a trait that [takes names](../tests/programs/orders/README.md#declaring), and they differ only in what their methods do. So `unsafe` code without a proof may count on a type's constants and associated types, but not on the answer of a safe trait's method. An `unsafe impl` with a bound of such a trait promises what it says for each of that trait's impls.
- A trait has to show what its own bounds promise of another type: a lifetime, a marker, an `unsafe` trait, a trait without members, or one whose impls owe a proof. So if `Shares` has `type T: Sync`, `trait A { type M: Shares<T = Cell<u8>>; }` is refused.
- `unsafe` code can rely on a bound of an `unsafe trait`, but not on a safe trait's, not even a sealed one's: an impl may meet that one by way of itself, so that nothing ever showed it. An impl is refused where the compiler finds that what an `unsafe trait` promises, or a trait with a ghost member that has no default, rests on itself, except for `PartialEq`, `Eq`, `PartialOrd`, `Ord` and `Hash`. `Send` and `Sync` may, as in Rust, so `unsafe` code can't count on such a bound, not even to show what another `unsafe trait` promises. Nor can it on a bound that only a constant's own type needs, so write that one as a `where`.
- A function assumes that the borrows in each of its type arguments last through the call. One that marks a type parameter `#[may_dangle]`, or whose impl does, doesn't assume it of that one. So it can pass that type only for parameters that are marked too. It can't call a function pointer or a `dyn` that mentions that type. It may call the methods of a bound that mentions it, except in a `drop`, which may only drop it. A destructor's callers may still have to keep `T` alive if a bound with an associated type names it, as `V: Visit<Item = T>` does.
- A type holds the impl of each of its bounds that has an associated type, and two routes to one impl can make two types. So `struct Map<R: Region>(R::Place)` may not pass through a `dyn Survey<R>`, a trait whose bounds name each other, or a second subtrait of `Region`. In the first two, nor may an associated type itself. Make each associated type a parameter, as in `struct Map<Place>(Place)` and `trait Survey<R: Region<Place = Place>, Place>`.
- A contract ignores the `where Self: 'a` of an associated type with a bound, such as `type Edges<'a>: Iterator`, if its trait has a method that takes a closure over that type. So generic code may get no proof when it passes such an impl at its own parameter `W`. Write `W: 'static`.
- Pinning is part of the language, so a future is polled through `&pin mut`. A field of a pinned value is pinned if it is marked `pin`, and the others can change. If a type marks none and isn't `Unpin`, nothing in it can change while it is pinned. But each element of an array or a slice is pinned by itself, and can be replaced whole. A marked field whose own type is `Unpin`, such as a `String`, can still change. So unsafe code that points to one needs a type with no marks, or a wrapper for the field that isn't `Unpin`. A type can be `Unpin` only if its marked fields are. It doesn't get that from one if any impl of `Unpin` for that field's struct or enum, or for one inside it, names `'static`, repeats a parameter, relates two lifetimes, or has a function pointer, a `dyn` or an associated type in its header. In a proved crate, one with such a field and an `impl Owns` must not be. A variable that has been pinned can't move, unless its type is `Unpin`. A closure can't pin a variable that it captures.
- A `pin` parameter takes its argument where it lies, so the argument may already be pinned. An `async fn` with one has a linear future, and can only be called by name. As a value, any other such function takes the argument by value, and its `impl Trait` result needs `use<>`.
- `pin!` moves a value to a temporary, and gives a `&pin mut` of that.
- `Box::pin` pins a value on the heap, `as_mut` lends it, and `set` drops it in place for another. `Pin` is only an alias: `Pin<Box<T>>` is `PinBox<T>`, and `Pin<&mut T>` is `&pin mut T`. Either may point to a `dyn`, and be upcast. `Pin::new` pins a pointer to an `Unpin` value. A `&pin mut` of a future is a future, and so is a `&mut` or a `Box` of an `Unpin` one, unless that is a `dyn`.
- `&pin const T` is a shared pinned reference, and taking one pins its place. A `&pin mut T` coerces to it, and it coerces to `&T`. In a clause, what it points to is `x.reference.now`.
- A pinned reference to an array coerces to `&pin mut [T]` or `&pin const [T]`. Its elements are pinned, and are reached by index.
- A linear value can't live across an `await`, since the future may be dropped there.
- An `async` block captures as a closure does, and [takes an `async fn`'s clauses](../tests/programs/blocks/src/main.rt). It can't capture a linear value, and it outlives only what its captures and its output do. There are no generators.
- An `async` closure is a closure that returns such a block, which takes the arguments. It can't lend its captures yet. So it is `FnOnce` if it changes one, and if it is `move`, it can't change a copy or only read what has a destructor, unless it is passed as `FnOnce`. With `|x: &T|` each call picks its lifetime, which the output can't have. It takes no clauses, and there is no `AsyncFn`.
- Polling an `async fn`'s future after it was ready panics.
- `#[total]` on an `async fn` says that each poll ends. A loop's measure needn't fall in a turn that awaits a future whose `suspends` is true.
- A future is `Send` or `Sync` if its arguments are, and all that it holds across an `await`. A variable that was ever borrowed counts to the end of its block. A returned `impl Trait` likewise goes by its real type. So editing a body can break a caller.
- That test doesn't see lifetimes. So a held type's `unsafe impl` can ask `T: 'static` only of a type with no lifetime, and can't have a bound such as `F: Fn(&u8)`. It may repeat the `T: 'a` that a field `&'a T` implies.
- A returned `impl Trait` is `Unpin` only if it says so.
- A crate that calls an `extern "Rattle"` function with an `impl Trait` parameter gets no unproved O3 object of its own. `rattle build -O3` works.
- To prove that a future is sent, each value that it has lent by `&` across an `await` has to be `Sync` too. If it isn't, lend it by `&mut` first, as in `write((&mut connection).name()).await`. The same goes for sharing one, and then what it holds may also have to be `Send`.
- A future holds those that it awaits, so an `async fn` can't await itself, and a chain of awaits counts toward the type depth. It also has room for a value that is dropped where it lies, if an `await` comes before it in the same statement. So inside `walk`, write `let next = step().await; let _unused = walk(next);`, since `let _unused = walk(step().await);` is refused, though Rust takes it. An `async fn` that hands its future on to another wrapper, or awaits it in a branch or through `pin!`, doubles its size, so many of them can overflow the stack.
- A returned `impl Trait` holds the impls that its function was given, so its size multiplies as such calls nest. About 12 that take an iterator may nest, or 9 that take a closure, and about 6 in a closure's type or in a proved build. A function that isn't generic starts the count again.
- A type that holds itself isn't `Send` or `Sync` if a field's `unsafe impl` has a bound such as `T: 'static`. It can also lose them if a field's type holds a supertrait's associated type. Any type can, if one impl's associated type holds another's.
- The future of `async fn f` has the path `f::future`, so a module `f` beside it can't have that item. Likewise, a generic associated type can't have the name of one of its trait's methods or constants.
- A tuple or a parameter list may have any length. Every 16 fields count as one level of type depth. A `dyn` may list 16 traits, counting `Drop`.
- A type such as `struct S<I: Iterator>(I::Item)`, which holds an impl for its argument, isn't `Any` if that impl comes from a bound or an `impl Trait`, or clones a tuple or an array. It could have two ids.
- Any crate may write [a named impl](../tests/programs/orders/README.md), such as `impl Ord for Point as ByX`, if `Point` has a default `Ord` or is the crate's own.
- [An `asm fn`](../logic/assembly/README.md) has machine code that is proved to meet its contract.
- Two bounds can't name each other's associated types. Name one of those types by a new type parameter, as in `A: Pair<X = B::Y, Y = T>, B: Pair<X = T>`.
- An iterator can override only `size_hint`, `nth`, `nth_back`, `count` and `last`.
- Inference asks for an annotation when a bound and an impl could each decide a type, except in `value.method()`, `T::function` or a call such as `or(value, 1)` under a bound that names a type parameter. No impl decides what a `&_` or a `Box<_>` points to, since that could be a slice or a `dyn`.
- [The borrow checker](../compiler/borrowck/README.md) follows a loan path by path, so returning a borrow in one branch doesn't block the others.

The READMEs of [`core`](../library/core/README.md) and [`std`](../library/std/README.md) describe the libraries.

## Why did it stop, hang or take so long?

**The status tells how a program stopped,** and most say more on standard error.

| Status | Signal | What happened |
|---|---|---|
| 127 | | It never started, for want of [what it needs](#a-program-without-proofs), and says what. A shell gives the same status if it finds no such program |
| 132 | `SIGILL` | [It panicked](#a-panic-aborts). A proved program may also have met a processor without AVX2, [which it doesn't check](THREAT_MODEL.md#the-machine) |
| 133 | `SIGTRAP` | It ran out of stack, memory or room for tables, or [a type has no layout](#generic-code-is-compiled-once). A proved program doesn't say so |
| 137 | `SIGKILL` | Something killed it, with no message. Mostly Linux did, since the machine's or a container's memory was full. `dmesg` may say so |
| 139 | `SIGSEGV` | A `ulimit -v` leaves [too little room for its tables](#generic-code-is-compiled-once), or unsafe or foreign code is wrong |

**gdb tells who called whom,** with [a command of ours](../tools/gdb/callers.py). It takes any executable as it was built, also a proved one, though a run in a debugger is [outside the theorem](THREAT_MODEL.md).

```console
$ gdb -batch -x tools/gdb/callers.py -ex run -ex callers ./app
...
#0   _panic
#1   app::prices::total
#2   app::main
#3   _start
$ gdb -batch -x tools/gdb/callers.py -ex 'thread apply all callers' -p PID    # one that hangs
$ gdb -batch -x tools/gdb/callers.py -ex callers ./app core                   # what one left as it died
```

- **What it knows, and what it infers.** The code tells where each return address is, and which function a direct call reaches. The list infers two things: that a call through a pointer reached the function below it, and, after a full stack, which of the addresses there still count. Where neither the code nor that is enough, it stops and says so. gdb's own `bt` guesses more, since an executable has no unwind tables.
- **`-p` may be refused.** Ubuntu and others let gdb attach only to programs that it started. `sudo sysctl kernel.yama.ptrace_scope=0` changes that until the next start of the system, for every program of yours. Or use `sudo gdb`, or start the program in gdb and press Ctrl-C.
- **A core file has to be asked for,** with `ulimit -c unlimited` in the shell before the program starts. Many systems don't write it beside the program: `cat /proc/sys/kernel/core_pattern` says where it goes, and `coredumpctl` gets it from systemd. gdb needs the program too.
- **It can't show an inlined function,** and says where a function ended in a jump, as at O3 a call just before a return may. An endless recursion of such calls spins at O3, where other levels run out of stack.
- **Without a debugger there are no callers.** A program can't read its own stack, so a `Backtrace` has no frames.

**For a slow program,** `perf record` and `perf report` name the functions that take the time. They charge inlined code to its caller.

| To see | Take |
|---|---|
| Which inlined function takes the time, at O3 | [`frames`](../tools/frames/README.md). It names them in a copy, by matching what each pass wrote |
| What each thread did, and what it waited for | [The tracer](../tools/tracer/README.md). It adds probes to a copy, and misses calls that were inlined |
| How deep the stack can get, before any run | [`stack-depth`](../tools/stack-depth/README.md), for a proved baseline build |
| The first undefined or aborting step | `rattle interpret`, which is slow but names the function |

## What is missing

- **Some of the language.** A `repr` can be `C`, `transparent` or `align(N)` on a struct, and an integer type of up to 64 bits on an enum. There is no `static mut`, `union`, `asm!`, `core::arch` or `include!`, and no procedural macro, build script or package manager. `GlobalAlloc`, `read_volatile`, `#[link]`, `extern "system"` and statics in `extern` blocks are refused too.
- **Some closures that are `'static`.** One that gives back a borrow that it is given isn't `'static` if the borrow's lifetime comes from outside, as in `|x: &'a u8| x`, so leave out `'static` there, or take a `Box<dyn Fn(&'a u8) -> &'a u8>` in its place, if you can change what takes the closure.
- **A full standard library.** It has most of the usual types, but lacks their rarer methods, also those of `process::Command`. `Vec` and `Box` take an allocator, but `String`, the maps, `VecDeque`, `Rc` and `Arc` don't. `os::linux` has only some system calls, and not `mmap`, `mprotect`, `sigaltstack` or `io_uring`.
- **Contracts for most of that library.** It is proved safe, but for a few modules that its READMEs name. Nothing yet says what some iterators yield, or what the collections' rarer methods do. So you can't prove a claim that depends on those.
- **Proofs of foreign code.** A program that calls [a foreign function](../compiler/backend/abi/ffi/README.md#with-a-verdict) takes its contract as an axiom, and no theorem covers its executable. One that foreign code calls needs `proved = False`.
- **Generated proofs for [some safe code](../compiler/proving/proof-terms/README.md#what-is-unsupported).** The compiler names the statement and the reason.
- **Generated proofs that always check.** Some valid functions get "compiler bug: the proof generated .. doesn't check".
- **A build-time check of generic code's types.** One that is too large, nests too deeply or contains itself may compile, and then [abort as the program runs](#generic-code-is-compiled-once), even a proved one. [A future](../tests/language/futures/aborts) can be such a type.
- **Lines in debuggers.** Executables name their functions, but have no line or unwind tables. An inlined function loses its name, so a profile or a breakpoint sees only its caller. With `fuel = 0` in its rule, a proved program inlines nothing, and an unproved one nothing in that crate. `rattle build --fuel 0` does that for each crate that it compiles. [What helps in place of that](#why-did-it-stop-hang-or-take-so-long).
- **Proofs of very large crates.** One of 3,000 generated functions takes over half of AnTT's step limit, by upstream's report, which we haven't measured again. `rattle` has no option to raise that limit, and the error for it says what to split.
