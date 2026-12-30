# Rattled 2.0: the format of `spec.toml`

<!-- By the Rattled project. -->

**A design for [version 2.0](VERSION_2.md), not built.** [An example](VERSION_2_RULES.md#a-small-tool-that-somebody-asked-for). The file stands beside `BUILD.bazel`.

[Phase 12](VERSION_2.md#phase-12-answers-first) compares this format with working without the file and with free-form questions. Confirm or revise the format before Phase 14a. Its exit review uses the [evidence and examples](VERSION_2.md#phase-14-first-half-contracts-before-code-release-12) to check the stated intent independently.

| Field | Needed | What it holds |
|---|---|---|
| `format` | yes | `1` |
| `intent` | yes | The asker's words, unchanged |
| **`[question.Q1]`** | | `Q` and digits, used once |
| `asks` | yes | The smallest example with two readings |
| `answer`, `source` | both or neither | The answer, and where it's from |
| `assumed`, `otherwise` | both or neither, never beside `answer` | What was chosen, and what changes if it's wrong |
| `run` | no | The kept run that raised the question |
| `result` | with `run`, once answered or assumed | `"right"` or `"wrong"`: how that run ended |
| **`[requirement.no_file]`** | | Small letters, digits and `_`, used once |
| `says` | yes | One sentence with one result |
| `from` | yes | Questions (`Q` and digits), or exact words from `intent` |
| `met_by` | no | The path, from the crate on, of one clause, test or limit with the requirement's name: `"lines::counted"`, `"no_file"`. Or `"outside"` |
| `how` | with `"outside"` | What has to hold there |

`format` is a number, `from` a list of texts, and all else text. Nothing is empty.

## A slip is an error

That is an unknown, missing or repeated field, a wrong type, a `from` or `run` that leads nowhere, or a path to two things. All are listed with their lines, and nothing else runs. The error gives the corrected line, or, where only the writer knows it, the field and what is missing.

**Only a part of TOML 1.0 is read:** comments, headers as above, names without quotes or dots, all four kinds of text, numbers in plain digits, and lists of texts. The rest is called unsupported.

## What is open is no slip

It shows after each edit, and refuses only a verdict:

- a question without `answer` or `assumed`
- **a `run` that isn't `"right"`, or no longer ends as it did.** Its end is what raised the question, such as exit status and output. The compiler keeps the new end as a new run, and asks whether that is right
- a requirement whose `met_by` is missing, leads nowhere yet or doesn't hold. An ignored test, or one that asserts nothing, doesn't hold

A **time** refuses no verdict. The requirement stands there as `MET`, `MISSED` or `NOT MEASURED`.

## The compiler shows, and doesn't judge

`--promises` puts beside each sentence the clause as it was proved, the test with its runs, the limit with its number and load, or "assumed". Whether they agree, the reader decides.

`--spec` checks the form and `from`. A build also looks up runs and paths. `--page` prints the file for people, and marks what no requirement quotes, as a hint.
