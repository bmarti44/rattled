# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Distinguish work by a proof command from waiting for resources."""

import contextlib
import gzip
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/ci"))
import theorem_times as times


def event(kind, name, start, end, thread=1, process=1):
    return dict(cat=kind, name=name, ph="X", ts=start, dur=end - start, tid=thread, pid=process)


def action(label, start, end, thread=1):
    return event("action processing", f"Checking the theorem of {label}", start, end, thread) | {
        "args": {"mnemonic": "RattleTheorem"}
    }


def run(start, end, thread=1, process=1):
    return event("general information", "subprocess.run", start, end, thread, process)


class TheoremTimes(unittest.TestCase):
    def test_enclosing_action_and_thread(self):
        a = action("//pkg:a", 10, 100)
        events = [
            run(25, 95),
            run(25, 45, thread=2),
            run(25, 45, process=2),
            run(25, 101),
            run(9, 50),
            run(100, 105),
            run(106, 112) | {"ph": "B"},
            event("action resource lock", "Acquiring resources for: " + a["name"], 10, 25),
            event("action resource lock", "Acquiring resources for: unrelated", 15, 29),
            a,
            action("//pkg:b", 100, 115),
        ]
        self.assertEqual(list(times.commands(events)), [("//pkg:a", (25, 95), 15, 90), ("//pkg:b", (100, 105), 0, 15)])

    def test_misses_and_retries_do_not_count_as_one(self):
        events = [action("//pkg:a", 10, 20), action("//pkg:b", 20, 50), run(21, 34), run(34, 49)]
        with self.assertRaisesRegex(ValueError, "single recorded subprocess"):
            times.report(events)
        lines = times.report([*events, action("//pkg:c", 50, 100), run(50, 100)])
        self.assertIn("1 of 3", lines[0])
        self.assertTrue(lines[-1].endswith("//pkg:c"))

    def test_elapsed_counts_overlaps_once_and_reorders_by_cpu(self):
        events = [
            action("//abc:a", 0, 10_000_000),
            action("//abc:b", 4_000_000, 12_000_000, 2),
            run(3_000_000, 9_000_000),
            run(7_000_000, 11_000_000, 2),
        ]
        lines = times.report(events)
        self.assertIn("8.000 s", lines[1])
        self.assertEqual(lines[-2].split(), ["6.000", "-", "0.000", "10.000", "//abc:a"])
        costs = {"bazel-out/k8-fastbuild/bin/abc/a.theorem": 7.5, "bazel-out/k8-fastbuild/bin/abc/b.theorem": 9.5}
        lines = times.report(events, costs, top=1)
        self.assertIn("8.000 s", lines[1])
        self.assertEqual(lines[-1].split(), ["4.000", "9.5", "0.000", "8.000", "//abc:b"])
        self.assertNotIn("//abc:a", "\n".join(lines))

    def test_ambiguous_and_unrelated_samples(self):
        a = "bazel-out/k8/bin/cli/cmd/cmd.crate.theorem"
        b = "bazel-out/k8/bin/cli/cmd/cmd.tests.theorem"
        steps = {
            a: 75,
            a.replace("k8", "arm"): 35,
            b: 0.5,
            b + ".cache": 700,
            b.replace(".theorem", ".typing"): 59,
            "other/" + b: 23,
        }
        labels = {"//cli/cmd:cmd.crate": 1, "//cli/cmd:cmd.tests": 1}
        self.assertEqual(times.samples(steps, labels), {"//cli/cmd:cmd.crate": None, "//cli/cmd:cmd.tests": 0.5})
        events = [action("//cli/cmd:cmd.tests", 0, 20), run(1, 15), action("//cli/cmd:cmd.tests", 30, 45), run(32, 41)]
        self.assertEqual(times.report(events, steps)[-1].split()[1], "-")

    def test_root_slashes_and_coverage(self):
        events = [action("//:root", 0, 20), run(1, 9), action("//a:b/c", 30, 50), run(32, 49)]
        steps = {"bazel-out/k8/bin/root.theorem": 2, "bazel-out/k8/bin/a/b/c.theorem": 4}
        self.assertEqual(times.report(events, steps)[-2].split()[-1], "//a:b/c")
        events.extend([action("//a/b:c", 50, 80), run(54, 65)])
        rows = times.report(events, steps, reported=4)
        self.assertIn("reported 4 theorem actions", "\n".join(rows))
        self.assertIn("CPU samples for 1 of 3", "\n".join(rows))
        self.assertEqual([r.split()[1] for r in rows[-3:]], ["2.0", "-", "-"])

    def test_malformed_measurements(self):
        for events in ({}, [None], [123], ["bad"], []):
            with self.subTest(events=events), self.assertRaises(ValueError):
                times.report(events)
        for steps in ([], {"bazel-out/k8/bin/a.theorem": -1}, {"bazel-out/k8/bin/a.theorem": float("nan")}):
            with self.subTest(steps=steps), self.assertRaises(ValueError):
                times.report([action("//:a", 0, 10), run(2, 8)], steps)

    def test_machine_usage_in_overlapping_commands(self):
        def sample(t, cores):
            return {"name": "CPU usage (total)", "ph": "C", "ts": t * 1_000_000, "args": {"system cpu": cores}}

        events = [sample(i, n) for i, n in enumerate([9, 1, 2, 3, 4, 5, 0, 6])]
        spans = [(1_500_000, 3_700_000), (1_600_000, 2_100_000), (2_000_000, 4_500_000), (6_500_001, 7_800_000)]
        self.assertEqual(times.host_cpu(list(reversed(events)), spans), (4, 3))
        self.assertIsNone(times.host_cpu(events, [(1_000_000, 1_200_000)]))
        for broken in (events[1:], events[:-1], events[::2], [*events, events[2]], [*events[:-1], sample(7, -1)]):
            with self.subTest(broken=broken):
                self.assertIsNone(times.host_cpu(broken, [(0, 8_000_000)]))
        log = [*events, action("//a:b", 0, 8_000_000), run(1_500_000, 4_500_000)]
        self.assertIn("2.00 busy cores in 3 one-second samples", "\n".join(times.report(log)))

    def test_invalid_or_unavailable_host_meter(self):
        span = [(0, 1_000_000)]
        sample = {"name": "CPU usage (total)", "ph": "C", "ts": 0}
        for value in (None, -1, True, "3", float("inf"), float("nan"), 10**400):
            bad = dict(sample, args={"system cpu": value})
            self.assertIsNone(times.host_cpu([bad], span))
        self.assertIsNone(times.host_cpu([sample], span))
        self.assertIsNone(times.host_cpu([], span))
        self.assertIsNone(times.host_cpu([dict(sample, args={"system cpu": 3})], []))
        self.assertIsNone(
            times.host_cpu([dict(sample, ts=t, args={"system cpu": 1e308}) for t in (0, 1_000_000)], [(0, 2_000_000)])
        )

    def test_gzip_files(self):
        with tempfile.TemporaryDirectory() as d:
            profile, costs = Path(d, "profile-2.gz"), Path(d, "proofs-2.json.gz")
            with gzip.open(profile, "wt") as f:
                json.dump({"traceEvents": [action("//pkg:a", 0, 20), run(10, 20)]}, f)
            with gzip.open(costs, "wt") as f:
                json.dump({"steps": {"bazel-out/k8/bin/pkg/a.theorem": 5.2}}, f)
            text = io.StringIO()
            with patch.object(sys, "argv", ["times", str(profile), "--proofs", str(costs)]), contextlib.redirect_stdout(text):
                times.main()
            self.assertIn("5.2", text.getvalue())
            self.assertIn("//pkg:a", text.getvalue())
            for kinds in ([], None, "bad", {"RattleTheorem": [-1, 0]}):
                with gzip.open(costs, "wt") as f:
                    json.dump({"steps": {}, "kinds": kinds}, f)
                with (
                    self.subTest(kinds=kinds),
                    patch.object(sys, "argv", ["times", str(profile), "--proofs", str(costs)]),
                    contextlib.redirect_stderr(io.StringIO()),
                    self.assertRaises(SystemExit) as status,
                ):
                    times.main()
                self.assertEqual(status.exception.code, 2)
            profile.write_bytes(b"bad data")
            with (
                patch.object(sys, "argv", ["times", str(profile)]),
                contextlib.redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit) as status,
            ):
                times.main()
            self.assertEqual(status.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
