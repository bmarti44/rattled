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

## Results

The projects and edits are fixed. Timings and comparisons are pending.
