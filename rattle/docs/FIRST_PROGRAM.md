# A first program, in three stages

<!-- By the Rattled project. tests/first_programs/midpoint checks each program and message here. -->

You know Rust, and want to see what Rattle adds. This page takes one small function through three stages:

1. **It runs safely.** The overflow in this example stops the program.
2. **Its safety is proved.** That mistake can't happen, for any input.
3. **It does what its contract says.** The answer is right too.

You can stop after any of them. The first two need nothing that is new to you, and only the third needs a contract.

[Install a release](../../README.md#install) for `rattle-run`. All three stages work on x86-64 Linux, on ARM64 Linux from 0.2 on, and [on a Mac](../../README.md#on-a-mac) from 0.3 on. The Mac release includes the library's proofs. A verdict that counts for macOS still needs x86-64 Linux.

On ARM64, including Macs, the compiler prints an extra note before each proved program runs. It says that no optimization ran. The assumptions for [ARM64 Linux](THREAT_MODEL_DETAILS.md#arm64) and [macOS](THREAT_MODEL_DETAILS.md#macos) differ from those for x86-64. Our compiler on x86-64 builds the one for ARM64 Linux, which then builds itself there to the same bytes. In a checkout, [the first lines of `rattle-run`](../rattle-run) say what it needs.

Make a folder `midpoint` with an empty folder `src` in it, and run each command from the folder that holds `midpoint`.

## 1. It runs safely

We want the number halfway between two others. Write this into `midpoint/src/main.rt`:

```rattle
#[unconfined]
fn main() {
    println!("{}", midpoint(3, 5));
    println!("{}", midpoint(100, 200));
}

fn midpoint(low: u8, high: u8) -> u8 {
    (low + high) / 2
}
```

Only `#[unconfined]` isn't Rust. It says that `main` may do any input and output, which `println!` needs. Now run it without proofs:

```
$ rattle-run --unproved midpoint
note: this build checks no proof, so no theorem covers it
4
panicked at midpoint/src/main.rt:8:6:
attempt to add with overflow
```

The second call adds 100 and 200, and a `u8` ends at 255. The program stops there, in line 8 and column 6, with status 132, and doesn't go on with a wrong number.

**This build checks the sum at run time.** The [default checks](REFERENCE.md#a-program-without-proofs) catch this overflow. [A bug in the front end](THREAT_MODEL_DETAILS.md#what-unsafe-code-may-rely-on-without-proofs) can still let safe code corrupt memory.

**What you don't:** whether a check will fail one day. You only saw the inputs that you tried. The checks themselves are tested, not proved.

## 2. Its safety is proved

Without `--unproved`, Rattle wants a proof that no such check could ever fail. A tactic, which is a program that looks for proofs, can often find it, and you don't have to ask for it. Run `rattle-run midpoint`. It refuses the program before it runs. The error is long, and these are the lines to look for:

```
error: `midpoint` has goals that its tactic doesn't prove
 --> midpoint/src/main.rt:7:1
...
    goal overflow_add-result, line 8 : (args.low + args.high) < (2 ^ 8)
      -- the goal is false for low = 255, high = 1
```

- **The goal** is what Rattle has to know: on line 8, `low + high` is less than 2^8, which is 256.
- **The last line** says for which values that is false. Lines below it have more on this, and you can skip them.

So the code has to change. Leave `main` as it is, and let `midpoint` halve first and then add:

```rattle
fn midpoint(low: u8, high: u8) -> u8 {
    low / 2 + high / 2
}
```

```
$ rattle-run midpoint
rattle-run: proved that each function of midpoint is safe and keeps its contract, in a development build. Only verdict.sh gives a verdict that counts.
3
150
```

**What you know now:** no `low` and `high` make `midpoint` overflow. This was proved before it ran, so nothing checks it at run time.

**What you don't:** whether the answer is right. It isn't: the program says that 3 is halfway between 3 and 5.

## 3. It does what its contract says

Rattle can't know what you meant, so say it. An `ensures` clause states what is true of the `result`:

```rattle
fn midpoint(low: u8, high: u8) -> u8
    ensures { result ≡ (low + high) / 2 }
{
    low / 2 + high / 2
}
```

`≡` means "equals". Copy it from here, since `==` is refused in a clause. A clause is mathematics and never runs, so its `low + high` is a plain number that can't overflow. That is why it may say what the code may not. `rattle-run midpoint` refuses this version, and its error has these lines:

```
    goal returns, line 10 : ⟦result ≡ (low + high) / 2⟧ where low = args.low, high = args.high, result = (args.low / 2) + (args.high / 2)
      -- the goal is false for low = 1, high = 1
```

The goal is now about what `midpoint` returns. It is false if `low` and `high` are both 1: the halves are 0 and 0, so the result is 0 and not 1. Two odd numbers lose a half each.

Go up from `low` by half of the distance instead. That needs `low` to be the smaller one, or `high - low` would go below zero. A `requires` clause makes that the caller's duty:

```rattle
fn midpoint(low: u8, high: u8) -> u8
    requires { low ≤ high }
    ensures { result ≡ (low + high) / 2 }
{
    low + (high - low) / 2
}
```

```
$ rattle-run midpoint
rattle-run: takes the proofs of an earlier run that still hold. --disk-cache=off makes them all anew.
rattle-run: proved that each function of midpoint is safe and keeps its contract, in a development build. Only verdict.sh gives a verdict that counts.
4
150
```

The first line is new, because an earlier version was proved already. [What the next run takes from this one](RELEASE_ALONE.md#what-the-next-run-takes-from-this-one) says more.

Each caller has to prove the `requires`. Write `midpoint(5, 3)` in `main`, and the error points there:

```
    goal println!midpoint-requires, line 3 : ⟦low ≤ high⟧ where low = 5, high = 3
```

Then put `midpoint(3, 5)` back.

**What you know now:** whenever `midpoint` returns, its result is the number halfway, rounded down, for all inputs that the `requires` allows.

**What you don't,** since the contract doesn't say it:

- **That it returns at all.** Write `#[total]` above the function, and Rattle proves that it ends and never panics.
- **How long it takes, and how much memory.** Even a total function may run out of stack.
- **What the text on the screen means.** `main` has no contract, so it could print the wrong number, or the right one with a wrong word beside it.
- **That the contract is what you want.** Rattle proves what you wrote, so read it as carefully as code.

`--unproved` now refuses the program, since nothing would prove its contract. With `#![allow(unproved_code)]` as the first line it runs, but nothing checks the contract then.

## Before you rely on it

The commands below run on Linux. For a verdict about a program for macOS, use x86-64 Linux and [a checkout with the compiler for macOS](THREAT_MODEL.md#the-machine).

`rattle-run` makes a development build. For a verdict on the program, use [`rattle/verdict.sh`](THREAT_MODEL.md#which-build-counts). It builds a program of a Bazel module from your last commit, so it needs Git, which has to know your name and address, [Bazelisk](https://bazel.build/install/bazelisk), a network for what Bazel downloads, about 10 GB for temporary files, and a C compiler with GNU's linker, since it builds the proof checker. On Debian and Ubuntu, the package `build-essential` has both. Make `midpoint` such a module:

```sh
rattle=$(realpath "${XDG_DATA_HOME:-$HOME/.local/share}/rattled/current/rattle") # or this folder of a checkout
cd midpoint
cp "$rattle/tests/outside/.bazelversion" .
echo '/bazel-*' > .gitignore
cat > MODULE.bazel << END
bazel_dep(name = "rattle")
local_path_override(module_name = "rattle", path = "$rattle")
END
cat > BUILD.bazel << END
load("@rattle//bazel:rules.bzl", "rattle_binary")
rattle_binary(name = "midpoint", deps = ["@rattle//library/std"])
END
bazelisk build --nobuild --@rattle//bazel:rattle=@rattle//:bootstrapped //:midpoint
git init
git add .
git commit -m "A first program"
"$rattle/verdict.sh" //:midpoint
```

The `bazelisk` line builds nothing. It writes `MODULE.bazel.lock`, which holds what Bazel downloads to its hashes, and which has to be in the commit. The last line takes a while, since it proves the library's crates again and has both kernels check it all, though the verdict speaks only for what the program reaches of them. It prints `VERDICT for //:midpoint` and what that promises, or `NO VERDICT` and why. Rely on it only if the command ended with status 0, and only for the executable whose SHA-256 it names. On an ARM64 machine with 4 processors, all of these lines [took 23 minutes](https://github.com/bmarti44/rattled/actions/runs/52214434024).

## Where to go next

- [Working with a release alone](RELEASE_ALONE.md) says how to go on with `rattle-run`: where specifications and proofs go, how to prove one function, and how to try a program before it is proved.
- [A store of texts](../examples/store/README.md) is a small proved program with a map and a parser.
- [The guide](GUIDE.md) has the rest of the language, with [contracts](GUIDE.md#contracts) and [proofs](GUIDE.md#proofs) that need more than the tactic.
- A program with a loop needs an invariant for its contract. [Here is a full example](REFERENCE.md#a-loop).
- If you have Rust code already, start with [the Rust dialect](GUIDE.md#starting-without-proofs).
- [The threat model](THREAT_MODEL.md) says what a proof rests on.
