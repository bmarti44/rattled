# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Breaks one rule of the comparison of proofs at a time in copies of the repository, and says which tests notice.

mutate.py FOLDER.. divides the cases among these copies. Nothing of it leaves the machine.
"""

import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

R, S, L, T, A, W = "tools/ci/receipts.py", "tools/ci/shares.py", "tools/ci/shared_library.py", "tools/ci/target_proofs.py", "tools/ci/arm64_shares.py", ".github/workflows/tests.yml"
ALL = ["test_receipts", "test_shared_library", "test_target_proofs", "test_shares"]
ARM = ["test_arm64_shares.Workflow", "test_arm64_shares.Shared.test_what_was_offered_in_a_way_that_nobody_can_read", "test_arm64_shares.BesideAnArchive.test_four_jobs_without_one_receipt_are_not_green", "test_arm64_shares.Shared.test_a_step_of_the_tenth_that_was_taken", "test_arm64_shares.Shared.test_a_step_that_its_maker_made_only_after_handing_over", "test_arm64_shares.Shared.test_too_few_made_again"]
CASES = [
 ("an end counts by its id alone", R, 'if its.get("began") == made._replace(what="began", archive="", outputs=dict.fromkeys(made.outputs, "")):', 'if its.get("began"):', ALL),
 ("an end needs no beginning", R, 'errors.append(f"{made.step} was made, but no receipt says that {number} began it")', 'pass', ALL),
 ("an id used twice is no fault", R, '        if len(its) > 1:\n', '        if False:\n', ALL),
 ("a file that is gone is no fault", R, 'if os.path.islink(rattle / path) or not is_right(rattle / path):', 'if False:', ALL),
 ("a link counts as the file", R, 'if os.path.islink(rattle / path) or not is_right(rattle / path):', 'if not is_right(rattle / path):', ALL),
 ("any kind of file will do", R, 'is_right = os.path.isfile if PROOF.fullmatch(it.step) else os.path.isdir', 'is_right = os.path.exists', ALL),
 ("the logics aren't looked for", R, ' + [it for it in folders if os.path.join(package, it) in LOGICS]', '', ALL),
 ("unreadable folders are skipped", R, 'onerror=unreadable', 'onerror=None', ALL),
 ("an unreadable record folder is skipped", R, '                unreadable(why)\n', '', ALL),
 ("a report may lack a field", R, 'wrong = [f"no `{name}`" for name, kind in FIELDS.items() if not isinstance(data.get(name), kind)]', 'wrong = []', ALL),
 ("a report may have no proof", R, 'wrong.append("it made no proof")', 'pass', ALL),
 ("a green job may have no proof", R, 'errors.append("no receipt says that this job made a proof")', 'pass', ALL),
 ("unfinished steps aren't compared by path", R, '((it.step, it.key), (it.place() if by_path else "", ""))', '((it.step, it.key),)', ALL),
 ("paths of taken steps aren't kept", R, 'for path, digest in it.outputs.items() if by_path else ():', 'for path, digest in it.outputs.items() if by_path and it.what == "made" else ():', ALL),
 ("offers aren't compared", R, 'see(step, key, digest, part, "was offered {}")', 'pass', ALL),
 ("archives aren't compared", R, 'see(it.step, it.key, it.archive, part, did)', 'see(it.step, it.key, "", part, did)', ALL),
 ("files aren't compared", R, 'see(it.place(path), "", digest, part, did)', 'see(it.place(path), "", "", part, did)', ALL),
 ("early goes by the id", S, 'early=row in share["early"]', 'early=row[0] in [it[0] for it in share["early"]]', ALL),
 ("a changed early receipt is no fault", S, 'for it in share["early"] if it not in found]', 'for it in share["early"] if False]', ALL),
 ("compiler theorems are left out of the report", L, 'receipts.report(f"library-{part}.json", int(part), tested, steps,', 'receipts.report(f"library-{part}.json", int(part), tested, [it for it in steps if not (it.key and it.step.startswith("compiler/"))],', ALL),
 ("a stored proof isn't offered", L, 'offered.append([it.step, it.key, digest(stored)])', 'pass', ALL),
 ("an unreadable stored proof ends it", L, '            except OSError as why:\n                errors.append(f"unreadable copy', '            except KeyError as why:\n                errors.append(f"unreadable copy', ALL),
 ("the library isn't made again", L, 'if (it.step, it.key) not in fresh and', 'if False and', ALL),
 ("notices count for the first attempt only", L, 'and item["created_at"] >= began', '', ALL),
 ("notices of the attempt itself don't count", L, 'item["created_at"] >= began', 'False', ALL),
 ("the notices are only asked for at the first attempt's jobs", W, "steps.checkout.outcome == 'success' && github.run_attempt != 1 }}\n        env:\n          GH_TOKEN: ${{ github.token }}\n          SINCE", "steps.checkout.outcome == 'success' && github.run_attempt == 2 }}\n        env:\n          GH_TOKEN: ${{ github.token }}\n          SINCE", ALL),
 ("an unreadable archive ends the comparison", T, 'except (OSError, ValueError) as why:\n            errors.append(why)', 'except ValueError as why:\n            errors.append(why)', ALL),
 ("the step taken first isn't left out", T, 'if not (it.what == "taken" and f"{it.key}.tar" == required)', 'if True', ALL),
 ("what is packed isn't checked", T, 'if library.digest(entry) != archive:', 'if False:', ALL),
 ("the wait is longer than it says", W, '--kill-after=1m 30m', '--kill-after=1m 40m', ALL),
 ("a whole report may name faults", R, 'if data.get("whole") is not True or data.get("errors"):', 'if data.get("whole") is not True:', ALL),
 ("the hint can turn it red", S, 'except Exception as why:  # whatever', 'except KeyError as why:  # whatever', ALL),
 ("any time counts", S, 'LEAST <= seconds < 10**6', 'LEAST <= seconds', ALL),
 ("ARM64 shares without zstd", W, 'run: if command -v zstd > /dev/null; then echo "share=yes" >> "$GITHUB_OUTPUT"; fi', 'run: echo "share=yes" >> "$GITHUB_OUTPUT"', ARM),
 ("a cut-off offer ends the report", A, 'except (OSError, ValueError, TypeError) as why:\n            errors.append(f"nothing says what', 'except OSError as why:\n            errors.append(f"nothing says what', ARM),
 ("a tenth may be taken", A, 'for it in taken if it.step in due]', 'for it in taken if False]', ARM),
 ("a late maker counts", A, 'if not makers.get((it.step, it.key), {}).get(other)]', 'if other not in makers.get((it.step, it.key), {})]', ARM),
 ("what wasn't offered may be taken", A, 'if [it.key, it.archive] != offered.get(it.step)]', 'if False]', [*ARM, "test_arm64_shares.Shared.test_a_step_that_was_never_offered_or_never_made"]),
 ("too few made again", A, 'if 10 * len(both) < len(both) + len(steps):', 'if False:', ARM),
 ("a green ARM64 job may have no proof", R, 'errors.append("no receipt says that this job made a proof")', 'pass', ARM),
]
env = {"HOME": os.environ["HOME"], "PATH": os.environ["PATH"], "PYTHONPATH": "../ci"}


def run(root, tests):
    command = [sys.executable, "-B", "-m", "unittest", *tests]
    done = subprocess.run(command, cwd=root / "tools/dev", env=env, capture_output=True, text=True)
    return sorted({*re.findall(r"^(?:FAIL|ERROR): (\w+)", done.stderr, re.M)}), re.findall(r"Ran (\d+)", done.stderr)


def one(root, name, file, old, new, tests):
    path = root / file
    text = path.read_text()
    if text.count(old) != 1:
        return f"??      {name}: the text is there {text.count(old)} times"
    path.write_text(text.replace(old, new))
    try:
        failed, ran = run(root, tests)
    finally:
        path.write_text(text)
    return f"{'ok    ' if failed and ran else 'UNSEEN'}  {name}: {len(failed)} {', '.join(failed[:3])}"


def share(number):
    said = []
    for case in CASES[number :: len(ROOTS)]:
        said.append(one(ROOTS[number], *case))
        print(said[-1], flush=True)
    return said


ROOTS = [Path(it).resolve() for it in sys.argv[1:]]
unchanged = run(ROOTS[0], ALL), run(ROOTS[0], sorted({it for *_, tests in CASES for it in tests if it not in ALL}))
print("unchanged:", *unchanged, flush=True)
if any(failed or not ran for failed, ran in unchanged):
    sys.exit("The tests fail without a change too")
with ThreadPoolExecutor() as pool:
    lines = [line for said in pool.map(share, range(len(ROOTS))) for line in said]
bad = [line for line in lines if not line.startswith("ok")]
print(f"{len(lines)} changes, {len(lines) - len(bad)} noticed")
sys.exit("\n".join(bad) or 0)
