<!-- Changed by the Rattled project: what else runs these. -->
# The reference's tests

Run these after a change to the reference, the grammar or the library. A change to `core` alone can make the reference miscompile, and `../check.sh` doesn't see that. `./dev test` without targets runs them too, which takes half an hour with 4 processors.

```sh
RUN_UNDER=COMMAND reference/tests/run.sh
```

The programs are unproved, so each runs under that command, such as a sandbox or just `env`.

| Folder | What its cases expect, on their `//=` lines |
|---|---|
| `programs/` | What they print and return, once stage 0 has built them. They share the modules in `helpers/`, and the default allocator. One has an impl that stage 0 has to refuse until a list allows it. |
| `verdicts/` | The reference's verdict and its reason, without its checks of `main` and of sizes. |
