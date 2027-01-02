<!-- By the Rattled project. -->
# What the judge of JOIN-6 still wants to see

One job on one machine, at most 90 minutes, and about 60 by estimate. JOIN-6 is 0b1418227, this commit's parent, 7 commits on `main` e62b1a4e1. Nothing here is for `main`.

## 1. Both kernels read three large crates

An `antt-core` built from JOIN-6 reads the whole proofs of `resolve`, `simplify` and `proof_terms`, with all that they rest on, once with each kernel. No axiom is permitted, also none of AnTT's own. So if one is used, it is named and refused, and a yes says that the list is empty.

The job is red if `antt-core` doesn't name both kernels, if either of them doesn't say of every folder how many modules it read, if those aren't all modules, if a file isn't there, or if a file doesn't have its SHA-256.

**What it doesn't show:**

- The files are the ones that run 53288313064 kept. The compiler with T40, T41 and T42 (d59839357) wrote them, with the AnTT that `main` had then. JOIN-6's own compiler and AnTT didn't. So this shows that both kernels accept what T42 writes, and nothing of proofs that JOIN-6 makes itself.
- The proved kernel runs only on Linux, so on the Mac only the other one could be tried before.
- std and core aren't here. The full run's four tests in `rattle/tests/verdict` give both kernels all of those.

## 2. The rows of the builder's two halves

For each group of the fixtures and of AnTT's library the scope checker's result has two digests. Both halves write them with `main` and with JOIN-6. Sorted, and with repeated rows counted, they have to be the same. Then the same comparison gets three planted differences, and has to refuse each.

`rows` in `job.sh` is the number that `main` has on a Mac, 17,788. The prelude's trial 53255199587 had 17,738 on Linux with the older base ba6f10f73. All of those are among the 17,788, each digest the same, and the other 50 are of four new fixtures. So the rows don't depend on the system.
