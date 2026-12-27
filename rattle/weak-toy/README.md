<!-- By the Rattled project. -->
<!-- SPDX-License-Identifier: Apache-2.0 -->

# Does ARM's order explain itself by x86's, without data races?

What it costs to order every load instead stands in [LOADS.md](LOADS.md).

An experiment, outside every build. `src/Statement.antt` says: if no run of a program on the machine with store buffers (`src/Ordered.antt`, over the buffers of `threads`, though a store that lands early leaves no empty one behind) has a data race, then every run that `src/Weak.antt` allows ends as some run on that machine does. Plain loads and stores would then need no barrier on ARM.

## Where it stands

**Stopped on 2026-12-27, unproved.** ARM64 Linux orders its loads instead (row F in [LOADS.md](LOADS.md)). On Apple's processors that costs too much, so someone may take this up for macOS.

- **AnTT accepts all that is written:** 148 declarations in 2,305 lines, with no hole (run 52071275098, with what earlier runs had checked taken from the cache).
- **`Statement.antt`'s claim is not proved.** `Race.antt` shows that no load is early if the replay never misses a write that it needs (`NeverMisses`), and `Sweep.antt` takes one step of that replay.
- **What is missing,** by estimate: the replay's induction over time and threads, which gives `NeverMisses` (90 to 110 lines), and the end, where no load is early, the registers agree and the buffers are empty (100 to 120 lines).
- **The search found no counterexample** with the rules as they are now: `search.py`, three seeds, compared 626,473 small programs without a data race, 215,234 of them with an update, and none ends on `Weak` as it can't on the ordered machine. It gave up on 243,358 more, which have too many runs.
- **`herd7` agrees** (commit `42ebda15f16d`, Arm's `aarch64.cat`, run 52071275036). Of 4,000 programs made at random, with and without data races, 3,580 were done in 50 minutes. `Weak` allows each of their 10,165 results, and here no other. Without one of its rules it allows 536 to 2,167 more, so the programs do tell such rules apart. Four known cases come out as they should: a message from one thread to another, where the reader can miss what was sent unless the writer has `STLR` and the reader `LDAPR`.
- **After `STLR`, a failed `CASAL` and a load, Arm's model forbids that both threads miss the other's store,** with a `DMB ISH` ahead of the `CASAL` or without.

## Why `Weak` allows at least what ARM does

Take a run that Arm's model allows ([`aarch64.cat`](https://github.com/herd/herdtools7/blob/master/herd/libdir/aarch64.cat), [`aarch64hwreqs.cat`](https://github.com/herd/herdtools7/blob/master/herd/libdir/aarch64hwreqs.cat), read on 2026-12-27). Its relation `ob` has no cycle, so put all accesses in one line that respects it, and number the writes along the line. This is argued on paper, not proved, and `search.py` compares it with `herd7`. **`herd7` confirms it for small programs** (below). Below, "comes after n" means later in that line than write n.

| `Weak` asks | Arm has |
|---|---|
| Of two writes to a place, the later one has the higher number | `ca & ext` in `Exp-obs`, `lmws` within a thread |
| Every access comes after what an acquire before it read: `acquired` | `[A \| Q]; po; [M]` in `bob`, and `rf & ext` |
| A store comes after what its address and value depend on: `after` | `addr`, `data` in `dob`, and the same for `CSEL` in `pob` |
| A store comes after what an earlier branch, address or acquire depends on: `chosen` | `ctrl; [W]` and `addr; [M]; po; [W]` in `dob`, `pob`, and `pick-lob` |
| What depends on a load of the thread's own waiting store depends on what that one did: `handed` | `lmrs` in `dtrm`, so in `data`, `addr`, `ctrl` and their `pick` forms |
| A release comes after all that the thread read or wrote: `latest` | `[M]; po; [L]` in `bob` |
| A store has a higher number than what the thread knows of its place: `known` | `coRW`, `coWM` |
| A load reads no write older than one it comes after, or than one it knows | `ca & ext` for the first; `coWM` and `Exp-haz-ob` for the second |

A load waits for nothing that its address depends on. Arm orders the two if the address was computed (`addr` in `dob`), but not if `csel` or `csinc` picked it (`pob` has only stores), and the generator emits both. `Weak` can't tell them apart.

A load of a store that the same thread makes later isn't refused by its own step. But then `known` refuses that store, and so `all_made` the run.

**The theorem says nothing about updates.** `src/` has no compare-exchange, no swap and no fence. `search.py` has compare-exchanges (`casal`), and what they would add is this:
- A new step in both machines. In the ordered one it needs an empty buffer.
- A clash counts one as a write only if it would succeed. Otherwise a failed one beside a plain load would be a race, and the library does that.
- `casal` reads after each earlier `stlr` of its thread has landed (`[Exp & W & L]; po; [Exp & R & A]` in `bob`). Without that rule, one that fails is no fence, and the search finds a store buffer's result that x86 doesn't have.
- One that fails still reads with acquire, so what follows it comes after those `stlr` too. Arm's manual, C6.2.50, as changed by entry D23772 of [102105 L.b-02](https://documentation-service.arm.com/static/6894bc07e7f7ce6150e88fca?token=): "If the destination register is not one of WZR or XZR, CASA and CASAL load from memory with acquire semantics." It asks nothing of the comparison.
- After one that succeeds, all later accesses come after its write, and no other write to the place comes between its read and its write.

`Weak` leaves out what else Arm orders (addresses of loads, `LDAR` after `STLR`, barriers, updates), so it allows more. It has no accesses of several bytes, no updates and no endless runs. Those come after the experiment.

## Why it isn't the study's `Weak`

That one ignored dependencies and let a thread show a store early if it could still make it, running alone. With it the statement is false. All places start at 0, and capital letters are ordered accesses:

```
one:    FLAG = 1
two:    g = FLAG;  if g == 0 { y = 1; N = 1 } else { N = 1; r = x; if r == 1 { y = 1 } }
three:  if N == 1 { s = y; if s == 1 { x = 1 } }
```

The ordered machine has no race: `x` is written only if `y` was 1 before `N`, so in the runs with `g == 0`, and there two never reads `x`. But the study's machine had `y = 1` promised with `g == 0` in mind, then `N`, then `x = 1` from three, and then let two take the other way: `g == 1`, `r == 1`, and the promise kept. ARM forbids that, since `y = 1` depends on `r` there. Here `y = 1` needs a number above that of `x = 1`, and three read it before.

So promises are gone. A store that passes an earlier load doesn't depend on it, and that is all a proof needs.

## The proof on paper

Call a plain load *early* if its bound is above `acquired`: it read another thread's write with nothing that orders it after that one. Show for M = 1, 2, .. that no load has a bound of M and is early, if `chosen` was below M there. After the last M no load that counts is early.

**Replay up to M.** Take time T from 0 to M - 1. At time T the writes up to T are in memory, and each thread has gone as far as it can: up to an acquire whose bound is above T, or to a branch or an address that depends on a write from M on.

- By the claim for smaller M, each register's bound is at most `acquired`, or at least M. In the first case the ordered machine has the right value there. In the second it has any value, and nothing before time M looks at it but plain stores' values, which wait in the buffer.
- So a thread passes an early load with a wrong value, and still comes to each store with a number below M, in time, with the right place and value. That is the hard point, and dependencies are what makes it work.
- A load at time T finds what `Weak` gave it: nothing newer is in memory, since the thread went on as soon as it could.

**A race.** Say a load L of thread t with bound M is early. Its first cause reads write M of another thread u. Replay up to M, but hold back whichever of the two comes first to its access, L or the store of M, until the other one is there. That state has a clash, since L is plain. Only one thing can go wrong: some thread needs a write below M that the held thread makes later. That one is plain, because each later release of the held thread has a number above M. So hold the thread at that store instead, until its reader comes: a clash as well, unless the same happens again, further along in that thread. It has finitely many steps.

**Without early loads** the same replay up to the last write ends with the right registers everywhere.

[KERNEL.md](KERNEL.md) says what gives the order when a thread's stack changes hands.
