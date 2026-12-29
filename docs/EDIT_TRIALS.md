# Five projects for the release 0.3 edit trials

We chose these five projects from [the comparison](../tools/ci/projects.json) before running the edit trials. Each has proofs of its own. [The trial inputs](../tools/ci/edit_trials.json) give the commits and the exact substitutions. Keep the selection even if a build fails. Record any correction to an edit alongside the result that called for it.

| Project at the chosen commit | Function | A caller | What keeps proofs |
|---|---|---|---|
| [rattle-starter](https://github.com/rattle-school/rattle-starter/tree/db5d34d1b0ef2048de1d8cb1d2889719ccdc3a08) | `max` | `main` | `rattle-run` |
| [rattle-playground](https://github.com/alexander-shustanov/rattle-playground/tree/faec2fe06d040f44b3ed72e5663c838a8bdc75db) | `max` | `largest` and `parallel_largest` | `rattle-run` |
| [rattle-verified-systems-poc](https://github.com/Andersonlimahw/rattle-verified-systems-poc/tree/bbd2ecb828eb6d3d2e5f535f956a350d41364b9d) | `transfer` | `main` | The project's GitHub builds |
| [vial](https://github.com/edmer664/vial/tree/5a00f20d9499445aa5b6ec69a4a938abb03c2281) | `append_escaped_byte` | `escape_html` | Bazel |
| [rattle-rng](https://github.com/ngomes82/rattle-rng/tree/079ee0482b87611105e701eaccf87fe4cad00cd9) | `counter` | `start` | Bazel |

## How to compare

Start each edit with the original project and a successful proof. Change only a body, change a contract a caller uses, or make a mistake that the proof must refuse. The first two edits must pass. A missing tool, a parse error or a timeout doesn't count as refusing a mistake.

For each edit, build once with what the original proof kept and once without it. Run both in the same place with the same inputs, compiler, library, options and limits. A build that never sees the earlier proofs doesn't measure reuse. Check the results of the proofs and compare the files that each build produces, byte for byte. Compare diagnostics and exit status too, and the program's output when it runs. Keep the time for both builds even if keeping proofs takes longer.

As in the [comparison with upstream](../tools/ci/projects.py), use a GitHub machine with a separate account and cache for outside code. Only proof suggestions can cross from one machine to another. Check them again against the current statements. These development builds give no verdict.

## Results on December 29, 2026

The two ways gave the same answers for **all 15 edits**. All five mistakes failed at the proof of the edited function. A body change and a change to its contract both passed in each project. Keeping proofs didn't consistently save time on these projects. In the trial across machines it added at least 15 seconds to each build on the receiving machine.

Times are in seconds, **with kept proofs / from scratch**. Each number is one build after the original had passed, on a GitHub `ubuntu-24.04` machine. It includes starting the command and writing the result. It excludes setup, the original build, running a finished program and, between machines, moving the proof file.

| Project | Body | Contract | Mistake |
|---|---:|---:|---:|
| rattle-starter | 3.3507 / 3.2614 | 3.2190 / 3.4741 | 1.3679 / 1.2397 |
| rattle-playground | 4.0094 / 4.1979 | 4.2320 / 4.2820 | 1.6003 / 1.7349 |
| rattle-verified-systems-poc | 20.3199 / 3.5352 | 19.1137 / 3.5605 | 16.7628 / 1.4712 |
| vial | 7.0431 / 6.6387 | 6.7962 / 6.6929 | 6.9116 / 7.2340 |
| rattle-rng | 5.9525 / 5.4923 | 4.7866 / 4.5750 | 4.5529 / 4.5648 |

### What each comparison covered

- **The command line.** For `rattle-starter` and `rattle-playground` the first build filled a private cache. The next build reported taking proofs. The other pair ran with `--disk-cache=off`. We compared the exit code, messages apart from the reuse notice, the SHA-256 of the executable and the program's output, errors and exit code. The failed proof had to leave no executable.
- **Bazel.** For `vial` and `rattle-rng` a local worker resumed a theorem step. When only the body changed it reported making just the edited function again. After the contract changed it reported many more functions. The comparison built the same target with the worker off. Both used the ordinary Bazel cache for unchanged dependencies. The two builds agreed on the seven output files, including the contracts, theorem, tests' theorem and typing, by SHA-256. For the mistakes they agreed on the proof error. These targets are libraries.
- **Two GitHub machines.** For `systems`, the only result used from the first machine was a file of arithmetic proof suggestions. The second used 101 sums for the body edit and 95 for the contract edit. A sum can help more than once. The mistake failed before a count was reported. The test made the same comparisons as on the command line, setting aside the counts. The experiment checks the logic again when given suggestions.

### How to repeat the trials

[The original selection](https://github.com/bmarti44/rattled/commit/3f195ec125fd6f786325b19573df32d65fa482d1) is unchanged. The links below give each commit's commands and workflow. A project runs as the separate account set up by `tools/ci/outside`. Use disposable machines as in the workflows.

1. [First run](https://github.com/bmarti44/rattled/actions/runs/52524849040), [script](https://github.com/bmarti44/rattled/blob/9be82404b20664dadac92fe0bc98a6aa96e83de4/tools/ci/try_edits.py) and [workflow](https://github.com/bmarti44/rattled/blob/9be82404b20664dadac92fe0bc98a6aa96e83de4/.github/workflows/diff.yml). Only `rattle-starter` finished. The comparison didn't recognize an explicit counterexample in `rattle-playground` and wrongly expected a fresh worker after restoring the original sources in the two Bazel projects.
2. [Second run](https://github.com/bmarti44/rattled/actions/runs/52533111484), [script](https://github.com/bmarti44/rattled/blob/66790a85bb80ee4e7b70f20fe322d5db372ed43b/tools/ci/try_edits.py) and [workflow](https://github.com/bmarti44/rattled/blob/66790a85bb80ee4e7b70f20fe322d5db372ed43b/.github/workflows/diff.yml). All three finished with those corrections. The comparison also left out Bazel's `.params` command files. A worker had to resume on every edited input. The clean runs had to use no worker.
3. [Two machines](https://github.com/bmarti44/rattled/actions/runs/52532936315), [script](https://github.com/bmarti44/rattled/blob/8b30980dd77bfbda444b0c8d54fdd852860ed172/tools/ci/cross-project.py) and [workflow](https://github.com/bmarti44/rattled/blob/8b30980dd77bfbda444b0c8d54fdd852860ed172/.github/workflows/diff.yml). The [example for a project's own CI](https://github.com/bmarti44/rattled/blob/8b30980dd77bfbda444b0c8d54fdd852860ed172/rattle/examples/github/README.md) belongs to this experimental compiler.

The command-line trial used a development build. The worker and the exchange between machines remain experiments on the linked commits. None of these measurements justifies using a stored proof in a release verdict.
