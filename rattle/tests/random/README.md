# Random programs

<!-- Changed by the Rattled project: the topic `faults`, and what the topics have. -->

`random_program` prints a random program of two crates, for testing the front end.

Names come from small pools, so that modules, imports, impls and variables compete for them, and every function, constant and impl logs a number of its own. The generator knows nothing of scopes, types or moves, so most lines of a new program are wrong. Blanking the lines that the compiler refuses, until it accepts the rest, gives a program that runs.

Such a program has no floats, threads, linear types, contracts or lifetime parameters. Given one of the topics in `src/topics/`, which have floats, threads and lifetime parameters, the generator instead prints many small cases in the Rust dialect (except `faults`, below), which build on `support.rt`. A `// twin:` comment gives its line's spelling for another compiler. The programs are `.rt` files, where `pin x` is Rattle's own pattern, so no macro gets that.

The topic `faults` goes wrong on purpose, in both dialects. Such a case may only return, panic with a message, or say that it ran out of memory if it asks for more than there can be.

`sample/` holds one pruned program and its log. Don't regenerate the log with the compiler that it tests.
