<!-- By the Rattled project. -->
# Each item to one thread, exactly once

`hand_out` starts any number of threads, which take the numbers below `count` from one queue. Its contract says that each of them is in the result exactly once. So with the numbers as indices of a list, no item of it is lost or done twice.

- A thread's `Half` has its partner under the lock. Both hold one number that says what the thread has taken, and neither can change without the other. They exist only in proofs, and a `Half` has no bytes.
- The queue's invariant: the halves under the lock add up to all numbers below `next`. `specs/Lib.antt` says how a list becomes a number, and `proofs/Lists.antt` that the number tells how often each item is in it.
- At the end, one look under the lock compares the threads' halves with the queue's, and sees that nothing is left.

To use it, do the work where `work` pushes the item, and push the result beside it.

## Which lock to choose

| You need to know | Take | What you don't get |
|---|---|---|
| Who did what, over all threads, as here | A `KeyedMutex`, with halves | It has no level. So functions that lock it are `#[partial]`, and nothing shows that the program ends or has no deadlock |
| That the program ends and has no deadlock | `Mutex::with_level`, as in `tests/programs/counter` | A caller sees only the lock's level. The invariant holds for whoever locks it, and says nothing of what other threads did |

If a wrong share-out would only cost time, take the second one, and let the result's proof not depend on who took what.

```sh
bazel build //examples/handout
```
