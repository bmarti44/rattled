#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""TRIAL. two_parts.py PART BASE-OR-PARTS: tests.py as in a run of all tests, but with only a few targets in each part."""

import sys

import before_a_merge
import tests

SMALL = ["//compiler/base/slices:base_slices_test", "//compiler/base/stack:stack_test"]
before_a_merge.tests = tests
before_a_merge.choose = lambda rules, base: SMALL
tests.part_of = lambda *_: [*SMALL, "//compiler/base/shallow:shallow_test"]
tests.EVERYTHING = ()  # this machine is small
sys.exit(tests.main(*sys.argv[1:]))
