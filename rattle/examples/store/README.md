# A store of texts

<!-- By the Rattled project. -->

This small program reads commands such as `SET tea green`, and keeps the values. It shows two things that many programs need. You can build it without Bazel, by `rattle-run store` from the folder above.

**A struct around a `HashMap`** ([`src/store.rt`](src/store.rt)). Its contracts say which value each key has, by the library's own `lookup` ([`specs/Store.antt`](specs/Store.antt)). So no proof by hand is needed: the first `ruleset` in [`proofs/Lib.antt`](proofs/Lib.antt) names the library's lemmas on maps, `with_maps`, and the default tactic does the rest. A definition of your own that walks through the entries would need its own lemmas.

**A parser over bytes** ([`src/command.rt`](src/command.rt)). [`specs/Command.antt`](specs/Command.antt) says how a command is written, with `bytes "SET "` for its first word. The contract of `parse` goes both ways: an answer is written as the line is, with a key that has no space, and with no answer the line is no such command. Without the part about the key, `SET a b c` could also mean the key `a b`, and a parser that gives that would pass. In the code, `prove!` states what `strip_prefix` has shown. The `match` then needs lemmas for each arm:

- With a space, the text is what is before it, the space, and what is after it (`cut`). What is before it has no space (`no_space_before`).
- Without one, the text can't be a key, a space and a value (`has_space`).

[`proofs/Spaces.antt`](proofs/Spaces.antt) proves them, and `command-parse-returns` in `proofs/Lib.antt` puts each into its arm. The loop in `first_space` has its invariant in [`proofs/Invariants.antt`](proofs/Invariants.antt).

What isn't proved is what `main` prints, since it has no contract.
