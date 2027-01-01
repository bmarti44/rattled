# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""What unittest and contextlib have themselves only since Python 3.11. A Mac's own Python is 3.9."""

import contextlib
import os


def enter(case, context):
    """Enters it now, and leaves it when this test is over, whatever came of it."""
    found = context.__enter__()
    case.addCleanup(context.__exit__, None, None, None)
    return found


@contextlib.contextmanager
def inside(folder):
    """Work in this folder, and then in the one from before."""
    before = os.getcwd()
    os.chdir(folder)
    try:
        yield
    finally:
        os.chdir(before)
