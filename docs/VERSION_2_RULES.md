# Rattled 2.0: five rules, and two programs

<!-- By the Rattled project. -->

**This is a design for [version 2.0](VERSION_2.md), and none of it is built.** Release 0.2.0 has proved `first` and `lines` in a development build, with `#[total]` where 2.0 needs no mark. No compiler has seen the rest, and the outputs are made up. Services have [a second page](VERSION_2_SERVICES.md).

**What is settled later.** [Phase 12](VERSION_2.md#phase-12-answers-first) compares the `#[uses]` notation below with explicit effect parameters. The chosen form must express the same restrictions. Update this page and the service examples together before Phase 13. The `spec.toml` examples also depend on Phase 12's choice of requirements format. Revise them together with [the specification](VERSION_2_SPEC.md) before Phase 14a.

## Five rules

Rattled 2.0 is functional at its core, and strongly and statically typed. What isn't said here looks like Rust.

1. **A function without a mark is pure.** It ends, doesn't panic, and makes no system call except for memory: that is proved. Its result comes from its arguments' values alone (a `Vec`'s `capacity` is none): that is checked and tested. A `&mut` argument is part of the result.
2. **What touches the world is named:** `#[uses(Files)]`. Whoever calls such a function names it too. The eight names are `Files`, `Net`, `Clock`, `Random`, `Console`, `Programs`, `Threads`, and `Env` for the program's arguments and variables. The order of a `HashMap` is random, so pure code walks only a `BTreeMap`.
3. **A function that uses the world doesn't compute.** It calls, compares, matches and repeats, and doesn't panic. Arithmetic, indexes and casts go into a pure function.
4. **What you can't prove to end, or not to panic, says `#[partial]`,** and so does whoever calls it. The compiler then attacks it with inputs. Waiting for what `uses` names needs no mark.
5. **Say at the function what is right:** clauses with a sentence each, right answers as `assert_eq!` and wrong ones as `assert_ne!`. What isn't exact yet is `todo`. Speed and size are a `#[limit(..)]`. If somebody else wants the program and there is something to ask, that goes into a `spec.toml`, sentences included, as [below](#a-small-tool-that-somebody-asked-for). Otherwise there is none.

A type needs `#[derive(Drop)]`, or each of its values has to be used up. A `#[test]` needs no names, may `unwrap` and compute, and nothing in it is real. It starts with an empty disk.

## One answer after each edit

The command that proves (`bazel run //shop:shop.dev`, or `rattle-run`) answers in at most 15 lines, even before there is a body. `--json` gives them as data.

| Word | What it says |
|---|---|
| `PROVED` | It holds for every input that `requires` allows, while stack and memory are enough |
| `TESTED` | What was tried, how often, and what was found. Not a proof |
| `MEASURED` | Steps, memory or time, of a stated run |
| `ASSUMED` | What was chosen without an answer. What lies outside the program |
| `NOT SAID` | What your sentences, clauses and examples leave open, as a question |
| `OPEN` | What has no proof or no answer yet |
| `NEXT` | One thing to do. Never to promise less |

Until a clause, a test or `spec.toml` answers a question, there is no verdict.

## A library function, promised before it is written

```rust
ghost { from native.List use get_elem? as item_at };

/// Where in a list a number comes up first.
pub fn first(items: &[u32], key: u32) -> Option<usize>
    /// If it gives a place, the number is there.
    ensures hit      { (i : ℕ) → result ≡ Some i → item_at items.now i ≡ Some key }
    /// No earlier place has the number.
    ensures earliest { todo }
    /// It gives none only if the number isn't in the list.
    ensures miss     { result ≡ None → (i : ℕ) → item_at items.now i ≢ Some key }
{
    todo!()
}

#[test]
fn examples() {
    assert_eq!(first(&[7, 5, 9], 5), Some(1));
    assert_eq!(first(&[], 5), None);
    assert_ne!(first(&[5, 5], 5), Some(1));      // a wrong answer, which the contract has to refuse
}
```
```
first      src/lib.rt:4, no body yet
TESTED     the contract, on 300 inputs: each has an answer, and both right answers are allowed
NOT SAID   earliest is still `todo`: "No earlier place has the number."
           So first([5, 5], 5) may give Some(1), which line 19 calls wrong
NEXT       Write `earliest` so that it refuses Some(1) there
```
Without line 19 it asks: "Which is right for `first([5, 5], 5)`: `Some(0)` or `Some(1)`?" The clause, and then the body:

```rust
    ensures earliest { (i : ℕ) → result ≡ Some i → (j : ℕ) → j < i → item_at items.now j ≢ Some key }
{
    let mut i = 0;
    while i < items.len() {
        if items[i] == key { return Some(i); }
        i += 1;
    }
    None
}
```
```
PROVED     hit, earliest, miss. It is safe, ends, doesn't panic, and makes no system call
TESTED     the contract, on 300 inputs: it allows one answer for each, and refuses the wrong example
MEASURED   steps grow with the length of `items`, at 5 lengths
NEXT       Nothing is open. That doesn't say that the contract is what you meant
```
In `proofs/Invariants.antt` a loop says what stays true in each turn, and what gets smaller:
```antt
first = record {
  loop-i = λ now. (j : ℕ) → j < now.i → item_at now.items.now j ≢ Some now.key;
  loop-i-measure = λ now. length now.items - now.i;
}
```
Only `miss` needs a proof by hand, one line: `grind (elements, known.loop-i.invariant i)`.
Definitions that clauses name stand in `specs/`. Their first lines are there already.

## A small tool that somebody asked for

`spec.toml` has their words, each question, and each requirement ([all fields](VERSION_2_SPEC.md)). An assumption says what changes `otherwise`.
```toml
format = 1
intent = '''Tell me how many lines a file has.'''

[question.Q1]
asks = '''"tea" and "bus" stand in a file, and no line break follows "bus". One line, or two?'''
answer = "Two."
source = "asker"

[question.Q2]
asks = "The file isn't there. An error, or 0?"
assumed = "An error, and no number."
otherwise = "It prints 0."

[requirement.counted]
says = "It counts the lines, and what follows the last line break is one too, unless it is empty."
from = ["how many lines a file has", "Q1"]
met_by = "lines::counted"

[requirement.no_file]
says = "If the file isn't there, it fails and prints no number."
from = ["Q2"]
met_by = "no_file"
```
What meets a requirement has its name, and no sentence:
```rust
pub fn lines(text: &[u8]) -> usize
    ensures counted { result ≡ specs.lines text.now }
{
    let mut lines = 0;
    let mut is_open = false;                     // whether a line has begun
    for &byte in text {
        if !is_open { lines += 1; }
        is_open = byte != b'\n';
    }
    lines
}

#[uses(Files, Env, Console)]
fn run() -> io::Result<ExitCode> {
    let Some(path) = env::args_os().nth(1) else {
        writeln!(io::stderr(), "usage: lines FILE")?;
        return Ok(ExitCode::from(2));
    };
    match fs::read(&path) {
        Ok(text) => {
            writeln!(io::stdout(), "{}", lines(&text))?;     // `println!` hides a failure
            Ok(ExitCode::SUCCESS)
        }
        Err(error) => {
            writeln!(io::stderr(), "{}: {error}", path.display())?;
            Ok(ExitCode::FAILURE)
        }
    }
}

#[uses(Files, Env, Console)]
fn main() -> ExitCode { run().unwrap_or(ExitCode::FAILURE) }     // no test can call `main`

#[test]
fn prints() {
    fs::write("list", b"tea\nbus").unwrap();
    testing::set_args(["list"]);                 // after the program's name
    assert_eq!(run().unwrap(), ExitCode::SUCCESS);
    assert_eq!(testing::stdout(), "2\n");
}

#[test]
fn no_file() {
    testing::set_args(["list"]);
    assert_eq!(run().unwrap(), ExitCode::FAILURE);
    assert_eq!(testing::stdout(), "");
}
```
```antt
-- in specs/: the lines in the rest of a text, in which one may have begun already
lines_from _ [] = 0
lines_from is_open (byte ∷ rest) = cond is_open 0 1 + lines_from (not (eqb byte 10)) rest

lines text = lines_from false text

-- in proofs/. `byte-iterator` is what the `for` has left
lines = record {
  loop-byte = λ now.
      (now.lines + lines_from now.is_open now.byte-iterator ≡ lines_from false now.text.now)
      × (now.lines + length now.byte-iterator ≤ length now.text.now);
}
```
```
PROVED     counted. run and main are safe, don't panic, and make only the system calls of their names
TESTED     no_file, prints. No fault in 38 runs, in which each call failed once
ASSUMED    Q2: An error, and no number
NEXT       Nothing is open
```
**The compiler finds questions, too.** Before Q2, its requirement and its test, and with `fs::read(&path).unwrap_or_default()`, this would come:
```
NOT SAID   There is no "list", and main printed "0" and succeeded. For spec.toml:
           [question.Q2]
           asks = '''There is no "list", and main prints 0 and succeeds. Is that right?'''
           run = "7"
NEXT       Ask, and add the answer and `result`. `rattle-run --replay 7` shows the run
```
Only `result = "right"` settles it, as long as the run ends like that. Any other end is asked about again.
