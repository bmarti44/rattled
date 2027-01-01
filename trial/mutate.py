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
DAMAGED = ["test_arm64_shares.Shared.test_a_file_that_was_damaged_as_it_was_unpacked_is_seen_even_outside_the_tenth"]
LOST = ["test_arm64_shares.BesideAnArchive.test_a_job_that_lost_one_receipt_is_not_whole"]
WAYS = ["test_arm64_shares.Workflow", "test_shared_library"]
READY = ["test_ready"]
CASES = [
 ('reports only if the parts share', '.github/workflows/tests.yml', "REPORTS: ${{ github.ref_type == 'branch' && github.ref_name != 'main' && 'yes' || '' }}", 'REPORTS: ${{ needs.compiler.outputs.sharing }}', WAYS),
 ('reports also on a tag', '.github/workflows/tests.yml', "REPORTS: ${{ github.ref_type == 'branch' && github.ref_name != 'main' && 'yes' || '' }}", "REPORTS: ${{ github.ref_name != 'main' && 'yes' || '' }}", WAYS),
 ('no report if they share nothing', '.github/workflows/tests.yml', 'id: reported\n        if: ${{ !cancelled() && env.REPORTS }}', 'id: reported\n        if: ${{ !cancelled() && needs.compiler.outputs.sharing }}', WAYS),
 ('no report of a later attempt', '.github/workflows/tests.yml', 'id: reported\n        if: ${{ !cancelled() && env.REPORTS }}', 'id: reported\n        if: ${{ !cancelled() && env.REPORTS && github.run_attempt == 1 }}', WAYS),
 ("its report isn't kept", '.github/workflows/tests.yml', 'Keep that for the last job\n        if: ${{ !cancelled() && env.REPORTS }}', 'Keep that for the last job\n        if: ${{ !cancelled() && needs.compiler.outputs.sharing }}', WAYS),
 ('compares only if the parts share', '.github/workflows/tests.yml', "id: loads\n        if: ${{ !cancelled() && steps.checkout.outcome == 'success' && github.ref_type == 'branch' && github.ref_name != 'main' }}", "id: loads\n        if: ${{ !cancelled() && steps.checkout.outcome == 'success' && needs.compiler.outputs.sharing }}", WAYS),
 ('compares not on a large machine', '.github/workflows/tests.yml', "id: loads\n        if: ${{ !cancelled() && steps.checkout.outcome == 'success' && github.ref_type == 'branch' && github.ref_name != 'main' }}", "id: loads\n        if: ${{ !cancelled() && steps.checkout.outcome == 'success' && !inputs.machine && github.ref_type == 'branch' && github.ref_name != 'main' }}", WAYS),
 ('gets none on a large machine', '.github/workflows/tests.yml', "Get what the ARM64 jobs made and took\n        if: ${{ !cancelled() && steps.checkout.outcome == 'success' && github.ref_type == 'branch' && github.ref_name != 'main' }}", "Get what the ARM64 jobs made and took\n        if: ${{ !cancelled() && steps.checkout.outcome == 'success' && !inputs.machine && github.ref_type == 'branch' && github.ref_name != 'main' }}", WAYS),
 ('the last job looks at no red run of a large machine', '.github/workflows/tests.yml', '(success() || (github.ref_type', '(success() || (!inputs.machine && github.ref_type', WAYS),
 ('no keys if they share nothing', '.github/workflows/tests.yml', 'elif [ "$REPORTS" ] && command -v zstd', 'elif [ "$SHARING" ] && command -v zstd', WAYS),
 ('a wrong name', '.github/workflows/tests.yml', 'elif [ "$REPORTS" ]; then', 'elif [ "$REPORT" ]; then', WAYS),
 ('takes in a later attempt', '.github/workflows/tests.yml', "if: ${{ github.run_attempt == 1 && github.ref_type == 'branch' && github.ref_name != 'main' }}\n        # Only a successful", "if: ${{ github.ref_type == 'branch' && github.ref_name != 'main' }}\n        # Only a successful", WAYS),
 ('takes on main', '.github/workflows/tests.yml', "if: ${{ github.run_attempt == 1 && github.ref_type == 'branch' && github.ref_name != 'main' }}\n        # Only a successful", "if: ${{ github.run_attempt == 1 && github.ref_type == 'branch' }}\n        # Only a successful", WAYS),
 ('its own comparison left out after an archive', '.github/workflows/tests.yml', "steps.earlier.outcome == 'success' && !steps.sharing.outputs.share }}", "steps.earlier.outcome == 'success' && steps.sharing.outputs.share }}", WAYS),
 ('x86-64 compares not on main', '.github/workflows/tests.yml', "!inputs.machine && github.ref_type == 'branch'\n              && !needs.compiler.outputs.sharing }}\n        run: python3 tools/ci/shared_library.py compare found", "!inputs.machine && github.ref_type == 'branch' && github.ref_name != 'main'\n              && !needs.compiler.outputs.sharing }}\n        run: python3 tools/ci/shared_library.py compare found", WAYS),
 ('a line gone from the table', 'rattle/docs/THREAT_MODEL.md', '| Started again, and they share nothing | `run` | none | by key |\n', '', WAYS),
 ('another word in the table', 'rattle/docs/THREAT_MODEL.md', '| A branch, on a large machine | none | `arm64_shares.py` |', '| A branch, on a large machine | none | none |', WAYS),
 ('a second job of the gate is no fault', 'tools/ci/ready.py', 'found == [(name, "success", ["success"]) for name in sorted(names)]', '{it[0] for it in found if it[1:] == ("success", ["success"])} == {*names}', READY),
 ('a job of the gate may be red', 'tools/ci/ready.py', '(name, "success", ["success"])', '(name, "failure", ["success"])', READY),
 ('a skipped job of a large machine is a fault', 'tools/ci/ready.py', 'if it[0] in names or it[1:] != ("skipped", [])]', ']', READY),
 ('a job of the gate counts only by its step', 'tools/ci/ready.py', 'if ran or job["name"] in GATES | GATE_AT_ONCE]', 'if ran]', READY),
 ("an end counts by its id alone", R, 'if its.get("began") == made._replace(what="began", archive="", outputs=dict.fromkeys(made.outputs, "")):', 'if its.get("began"):', ALL),
 ("an end needs no beginning", R, 'errors.append(f"{made.step} was made, but no receipt says that {number} began it")', 'pass', ALL),
 ("an id used twice is no fault", R, '        if len(its) > 1:\n', '        if False:\n', ALL),
 ("a file that is gone is no fault", R, 'if os.path.islink(rattle / path) or not is_right(rattle / path):', 'if False:', ALL),
 ("a link counts as the file", R, 'if os.path.islink(rattle / path) or not is_right(rattle / path):', 'if not is_right(rattle / path):', ALL),
 ("any kind of file will do", R, 'is_right = os.path.isfile if PROOF.fullmatch(it.step) else os.path.isdir', 'is_right = os.path.exists', ALL),
 ("the logics aren't looked for", R, ', *filter(LOGIC.fullmatch, folders)]', ']', ALL),
 ("unreadable folders are skipped", R, 'onerror=unreadable', 'onerror=None', ALL),
 ("an unreadable record folder is skipped", R, '                unreadable(why)\n', '                pass\n', ALL),
 ("a report may lack a field", R, 'wrong = [f"no `{name}`" for name, kind in FIELDS.items() if not isinstance(data.get(name), kind)]', 'wrong = []', ALL),
 ("a report may have no proof", R, 'wrong.append("it made no proof")', 'pass', ALL),
 ("a green job may have no proof", R, 'errors.append("no receipt says that this job made a proof")', 'pass', ALL),
 ("unfinished steps aren't compared by path", R, '((it.step, it.key, "archive"), (it.place(), "", which))', '((it.step, it.key, "archive"),)', ALL),
 ("paths of taken steps aren't kept", R, 'for path, digest in it.outputs.items():\n', 'for path, digest in it.outputs.items() if it.what == "made" else ():\n', ALL),
 ("offers aren't compared", R, 'see(step, key, "archive", digest, part, "was offered {}")', 'pass', ALL),
 ("archives aren't compared", R, 'see(it.step, it.key, "archive", it.archive, part, did)', 'see(it.step, it.key, "archive", "", part, did)', ALL),
 ("files aren't compared", R, 'see(*place, digest, part, did)', 'pass', ALL),
 ("early goes by the id", S, 'early=row in share["early"]', 'early=row[0] in [it[0] for it in share["early"]]', ALL),
 ("a changed early receipt is no fault", S, 'for it in share["early"] if it not in found]', 'for it in share["early"] if False]', ALL),
 ("compiler theorems are left out of the report", L, 'receipts.report(f"library-{part}.json", int(part), tested, steps,', 'receipts.report(f"library-{part}.json", int(part), tested, [it for it in steps if not (it.key and it.step.startswith("compiler/"))],', ALL),
 ("a stored proof isn't offered", L, 'offered.append([it.step, it.key, digest(stored)])', 'pass', ALL),
 ("an unreadable stored proof ends it", L, '        except OSError as why:\n            errors.append(f"unreadable copy', '        except KeyError as why:\n            errors.append(f"unreadable copy', ALL),
 ("the library isn't made again", L, 'if (it.step, it.key) not in fresh and', 'if False and', ALL),
 ("notices count for the first attempt only", L, 'and item["created_at"] >= began', '', ALL),
 ("notices of the attempt itself don't count", L, 'item["created_at"] >= began', 'False', ALL),
 ("the notices are only asked for at the first attempt's jobs", W, "steps.checkout.outcome == 'success' && github.run_attempt != 1 }}\n        env:\n          GH_TOKEN: ${{ github.token }}\n          SINCE", "steps.checkout.outcome == 'success' && github.run_attempt == 2 }}\n        env:\n          GH_TOKEN: ${{ github.token }}\n          SINCE", ALL),
 ("an unreadable archive ends the comparison", T, 'except (OSError, ValueError) as why:\n            errors.append(why)', 'except ValueError as why:\n            errors.append(why)', ALL),
 ("the step taken first isn't left out", T, 'standing = [it for it in steps if it.what != "taken" or it.place() not in again]', 'pass', ALL),
 ("what is packed isn't checked", T, 'if library.digest(entry) != archive:', 'if False:', ALL),
 ("the wait is longer than it says", W, '--kill-after=1m 29m', '--kill-after=1m 30m', ALL),
 ("a whole report may name faults", R, 'is not True or data.get("errors") or any(', 'is not True or any(', ALL),
 ("the hint can turn it red", S, 'except Exception as why:  # whatever', 'except KeyError as why:  # whatever', ALL),
 ("any time counts", S, 'LEAST <= seconds < 10**6', 'LEAST <= seconds', ALL),
 ("ARM64 shares without zstd", W, 'if command -v zstd > /dev/null; then echo "share=yes" >> "$GITHUB_OUTPUT"; fi', 'run: echo "share=yes" >> "$GITHUB_OUTPUT"', ARM),
 ("a cut-off offer ends the report", A, 'except (OSError, ValueError, TypeError) as why:\n            errors.append(f"nothing says what', 'except OSError as why:\n            errors.append(f"nothing says what', ARM),
 ("a tenth may be taken", A, 'for it in taken if it.step in due]', 'for it in taken if False]', ARM),
 ("a late maker counts", A, 'if not makers.get((it.step, it.key), {}).get(other)]', 'if other not in makers.get((it.step, it.key), {})]', ARM),
 ("what wasn't offered may be taken", A, 'if [it.key, it.archive] != offered.get(it.step)]', 'if False]', [*ARM, "test_arm64_shares.Shared.test_a_step_that_was_never_offered_or_never_made"]),
 ("too few made again", A, 'if 10 * len(both) < len(both) + len(steps):', 'if False:', ARM),
 ("a green ARM64 job may have no proof", R, 'errors.append("no receipt says that this job made a proof")', 'pass', ARM),
 # New since 357e2971ee.
 ("only two names are checked logics", R, 'LOGIC = re.compile(r".+\\.logic")', 'LOGIC = re.compile(r"checked_(linux_)?logic\\.logic")', ALL),
 ("files without a receipt are no fault", R, 'if os.path.exists(rattle / package / "BUILD.bazel"):', 'if False:', [*ALL, "test_arm64_shares.BesideAnArchive.test_a_job_that_lost_one_receipt_is_not_whole"]),
 ("an ARM64 job that shares needs no receipt of each file", A, 'steps, errors = shares.looked_at(name)', 'steps, errors = shares.looked_at(name)\n        errors = [it for it in errors if "has no receipt" not in it]', LOST),
 ("an ARM64 job that doesn't share needs no receipt of each file", A, 'errors += receipts.faults(shares.RATTLE, steps)', 'errors += [it for it in receipts.faults(shares.RATTLE, steps) if "has no receipt" not in it]', LOST),
 ("a job of its own isn't compared by path", R, 'see(*place, digest, part, did)', 'by_path and see(*place, digest, part, did)', ALL),
 ("jobs with other options are compared by path", R, '"" if by_path else part', '""', ALL),
 ("a take counts for a maker", R, '                if it.what == "made":\n                    makers', '                if True:\n                    makers', ALL),
 ("a taken step needs no hash of its files", R, 'bool(digest) == (it.what != "began") for', 'bool(digest) == (it.what == "made") for', ALL),
 ("a record that is a link is looked into", R, 'if os.path.islink(folder):', 'if False:', ALL),
 ("the receipts can be a link", R, 'if folder.is_symlink():', 'if False:', ALL),
 ("an error at a size ends the account", R, '            except OSError as why:\n                unreadable(why)', '            except KeyError as why:\n                unreadable(why)', ALL),
 ("a row can have another length", R, 'if len(row) != len(Step._fields):', 'if False:', ALL),
 ("two steps of a report can have one id", R, 'if len({it.id for it in steps}) != len(steps):', 'if False:', ALL),
 ("a whole report can have an unended step", R, ' or any(it.what == "began" for it in steps):', ':', ALL),
 ("a target's job leaves unended steps out", T, 'job = {"steps": steps,', 'job = {"steps": [it for it in steps if it.what != "began"],', ALL),
 ("a target's job leaves out the step that was taken first", T, 'job = {"steps": steps,', 'job = {"steps": standing,', ALL),
 ("a target's job leaves its offers out", T, '"offered": [*offered.values()]', '"offered": []', ALL),
 ("a target's job leaves another notice", T, 'job}, notice=notice)', 'job})', ALL),
 ("the second build may leave out the theorem", T, 'expected[f"{required.key}.tar"] = required.archive', 'pass', ALL),
 ("an archive goes before what was set aside", T, 'elif not digest and source.exists():', 'elif source.exists():', ALL),
 ("the files say whether the lookup found something", T, 'found, (steps, errors) = os.environ.get("FOUND", "no answer"), receipts.read(RATTLE)', 'found, (steps, errors) = (library.digest(where / "sample.json") if (where / "sample.json").exists() else ""), receipts.read(RATTLE)', ALL),
 ("the lookup doesn't say that it found something", T, 'library.output("found", sample)', 'pass', ALL),
 ("a list can say anything", T, ' and receipts.HASH.fullmatch(digest)}', '}', ALL),
 ("there can be a list that no lookup has found", T, '            if not there:\n', '            if True:\n', ALL),
 ("a job without its list can supply proofs", T, 'return {}, [*errors, f"nothing says which', 'return {}, [] and [*errors, f"nothing says which', ALL),
 ("the workflow doesn't hand on what the compiler's lookup said", W, 'FOUND: ${{ steps.theorems.outputs.found }}', 'FOUND: ""', ALL),
 ("the workflow doesn't hand on what the target's lookup said", W, 'FOUND: ${{ steps.earlier.outputs.found }}', 'FOUND: ""', ALL),
 ("the offer is written where it is read", A, '{loads}.new"', '{loads}.json"', ["test_arm64_shares.Waiting.test_an_offer_that_was_cut_off_spoils_nothing"]),
 # New since b2cfc7d446.
 ("the receipt of what the second build makes again may be lost", T, 'errors.append(f"the receipt of {required.step}, which this job took, is gone or says something else by now")', 'pass', ALL),
 ("what was taken before the second build is read again", T, 'steps = [*steps, required]', 'pass', ALL),
 ("the same step in another configuration counts as made again", T, 'if it.what != "taken" or it.place() not in again]', 'if it.what != "taken" or it.key != required.key]', ALL),
 ("the same step in another configuration needs its source", T, 'if required and it.what == "taken" and it.key == required.key:', 'if False:', ALL),
 ("the lookup reads its list back", T, 'hashlib.sha256(listed).hexdigest()', 'library.digest(folder / "sample.json")', ALL),
 ("ARM64 shares though its lookup left proofs", W, 'if [ "$EARLIER" = success ] && [ "$(ls -A rattle/build/checked)" ]; then', 'if false; then', ARM),
 ("ARM64 can't share if its lookup found nothing", W, 'if [ "$EARLIER" = success ] && [ "$(ls -A rattle/build/checked)" ]; then', 'if [ "$EARLIER" = success ]; then', ARM),
 ("a part passes over theorems that its lookup left", W, 'elif [ "$(ls -A rattle/build/compiler-theorems 2> /dev/null)" ]; then', 'elif false; then', ALL),
 *((f"{more} may differ", R, '                see(*file, digest, part, did)\n                see(*place, digest, part, did)\n', f'                if not path.endswith("{more}"):\n                    see(*file, digest, part, did)\n                    see(*place, digest, part, did)\n', ["test_receipts"]) for more in (".below", ".layouts", ".records", ".contracts")),
 ("only the first two executions are compared", R, '            steps.append((part, which, it))\n', '            steps.append((part, which, it))\n            if sum(one.step == it.step for *_, one in steps) > 2:\n                continue\n', ["test_receipts"]),
 ("whoever made a keyed step made the one without a key", R, 'makers.setdefault(file, set()).add(part)', 'makers.setdefault(place, set()).add(part)', ["test_receipts"]),
 # New since f804f1e5f6.
 ("files of one key aren't compared", R, 'see(*file, digest, part, did)', 'pass', ALL),
 ("files of one key aren't compared, between two ARM64 jobs", R, 'see(*file, digest, part, did)', 'pass', DAMAGED),
 ("files of one key are compared in one configuration", R, 'file = (path, it.key, "") if', 'file = (it.place(path), it.key, "") if', ALL),
 ("files of one key are compared if the options are the same", R, 'file = (path, it.key, "") if', 'file = (path, it.key, which) if', ALL),
 ("only the first file of a step is compared", R, 'for path, digest in it.outputs.items():\n', 'for path, digest in [*it.outputs.items()][:1]:\n', ALL),
 ("any path is a step", R, 'STEP = re.compile(r".+\\.(contracts|typing|theorem|linked-theorem|logic)")', 'STEP = re.compile(r"(?:.+\\.)?([\\w-]+)")', ALL),
 ("a step can have any other files", R, 'and it.outputs.keys() == {it.step, *(it.step + more for more in MORE if kind[1] == "contracts")}', 'and it.step in it.outputs', ALL),
 ("contracts can lack a file", R, 'MORE = (".below", ".layouts", ".records")', 'MORE = (".below", ".layouts")', ALL),
 ("those with a key make up for all others", S, 'if all(key for _, key in twice):', 'if not twice:', ALL),
 ("it is another list than the lookup's", T, 'if hashlib.sha256(data).hexdigest() != found:', 'if False:', ALL),
 ("another list isn't compared", T, 'errors.append("the list of the earlier', 'raise ValueError("the list of the earlier', ALL),
 ("a fault in the list leaves out what was readable", T, 'for key, digest in expected if', 'for key, digest in (() if errors else expected) if', ALL),
 ("without the compiler's folder nothing is compared", T, 'errors.append("missing compiler proof folder")', 'raise ValueError("missing compiler proof folder")', ALL),
 ("the compiler's folder can be missing", T, 'errors.append("missing compiler proof folder")', 'pass', ALL),
 ("what lies in the place of a proof leaves that one out", T, '        if digest:\n', '        if digest and not source.exists() and not source.is_symlink():\n', ALL),
 ("what lies in the place of a proof is no fault", T, 'errors.append(f"invalid earlier proof for {it.step}")', 'pass', ALL),
 ("two fresh archives can have one key", T, '!= it.archive:  # the archive has one', '!= it.archive and False:  # the archive has one', ALL),
 ("older samples of a logic count beside it", "tools/ci/costs.py", 'action = older if older in sampled else action', 'pass', ["test_costs"]),
 ("the verdict's test copies the old folder", "rattle/tests/verdict/command.sh", 'axioms/logic.logic "$work/stale"', 'axioms/logic "$work/stale"', ["test_recheck_caches"]),
 ("the verdict's test replaces the old folder", "rattle/tests/verdict/command.sh", "rm -r ../logic.logic && cp -r '$work/stale' ../logic.logic", "rm -r ../log" "ic && cp -r '$work/stale' ../log" "ic", ["test_recheck_caches"]),
 ("the ARM64 wait is longer than it says", W, '--kill-after=1m 14m', '--kill-after=1m 15m', ALL),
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
    changed = text.replace(old, new)
    if file.endswith(".py"):
        compile(changed, file, "exec")
    path.write_text(changed)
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
