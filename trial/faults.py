"""Spoils the accounts of this run in several ways, one at a time, and requires `par_tests.py account` to refuse each.

    faults.py ACCOUNT ACCOUNT
"""
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

import copy
import json
import pathlib
import subprocess
import sys
import tempfile

LARGE = "antt-elab:antt_elab (unit tests)"
right = [json.loads(pathlib.Path(file).read_text(encoding="utf-8")) for file in sys.argv[1:]]
test, program = right[0]["here"][LARGE][0], right[0]["here"][""][0]


def lacks_a_test(accounts):
    accounts[0]["here"][LARGE].remove(test)


def has_a_test_twice(accounts):
    accounts[1]["here"][LARGE].append(test)


def has_an_unknown_test(accounts):
    accounts[0]["here"][LARGE].append("tests::nobody::knows_it")


def names_another_test(accounts):
    accounts[0]["here"][LARGE][0] = "tests::nobody::knows_it"


def lacks_a_program(accounts):
    accounts[0]["here"][""].remove(program)


def has_a_program_twice(accounts):
    accounts[1]["here"][""].append(program)


def lacks_a_share(accounts):
    accounts.pop()


def has_a_share_twice(accounts):
    accounts[1] = accounts[0]


def refused(accounts):
    with tempfile.TemporaryDirectory() as folder:
        files = [pathlib.Path(folder, str(number)) for number in range(len(accounts))]
        for file, account in zip(files, accounts):
            file.write_text(json.dumps(account), encoding="utf-8")
        told = subprocess.run(
            [sys.executable, "-B", "antt/tools/par-tests/par_tests.py", "account", *files], stdout=subprocess.PIPE, text=True
        )
    return told.returncode == 1 and "error: " in told.stdout, told.stdout.strip()


missed = 0
for fault in (lacks_a_test, has_a_test_twice, has_an_unknown_test, names_another_test, lacks_a_program, has_a_program_twice,
              lacks_a_share, has_a_share_twice):  # fmt: skip
    accounts = copy.deepcopy(right)
    fault(accounts)
    seen, said = refused(accounts)
    missed += not seen
    print(f"{'refused' if seen else 'MISSED'}: an account {fault.__name__.replace('_', ' ')}\n    {said[:300]}")
assert not refused(right)[0], "the true accounts are refused"
print("accepted: the true accounts")
sys.exit(1 if missed else 0)
