"""A trial: `everything`, as on the large machine, but of a few targets."""
import sys

import tests

real = tests.all_targets
few = ["//tests/planted/...", "//tests/programs/hello/...", "//tests/programs/cat/...", "//tests/errors/...", "//compiler/pool/..."]
tests.all_targets = lambda named: real(named or few)
tests.COMPILERS = tests.LONG = ()
sys.exit(tests.main(1, 1))
