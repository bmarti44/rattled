# Programs that run for hours

`tools/ci/load.py` runs these two, and the workflow Faults calls it. Someone who had only the published release 0.1.0 and its guide wrote and proved them. Nothing here is a Bazel target: `rattle-run` proves and builds both with an installed release. On ARM64 Linux it has to refuse that, since a release's compiler gives no verdict there to a program with threads, and then builds them without proofs.

- **`service`** keeps texts under keys, and answers over TCP with one thread for each client. It is as it was written, but for the notice at the top of each file.
- **`words`** counts the words of a text with several threads. Here it repeats that for a given number of seconds and prints what it found.
