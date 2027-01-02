# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Run the test binary with no inherited Cargo settings or jobserver handles."""
import os
import sys

os.closerange(3, os.sysconf("SC_OPEN_MAX"))
os.execve(sys.argv[1], sys.argv[1:], {"LC_ALL": "C", "RATTLED_ANSWER_LIMITS": "[]", "TMPDIR": os.environ["TMPDIR"]})
