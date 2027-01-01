# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""What notices a shard or a program of variants_test that no machine ran, whatever Bazel says of the whole test."""

import unittest

from shards_for_tests import kept, line, logs, variant_shards


def ran(*shards):
    """Each has Bazel's run, shard and attempt, and then its log."""
    return variant_shards.ran((which, log.split("\n")) for which, log in shards)


def four(run=1, **instead):
    """A share of five programs, and what other shards say `instead`."""
    says = {1: "a e", 2: "b", 3: "c", 4: "d"} | {int(name[1:]): its for name, its in instead.items()}
    return [((run, shard, 1), line("2/4", shard, 4, its)) for shard, its in says.items()]


class Shards(unittest.TestCase):
    def wrong(self, *shards):
        return variant_shards.wrong_with(ran(*shards))

    def test_each_shard_once(self):
        self.assertEqual(self.wrong(*four()), [])
        self.assertEqual(self.wrong(*four()[::-1]), [])
        self.assertEqual(self.wrong(((1, 1, 1), line("1/1", 1, 1, "a"))), [])

    def test_a_shard_that_counts_twice_stands_in_for_no_other(self):
        first, second, third, fourth = four()
        self.assertEqual(
            self.wrong(first, second, second, fourth), ["shard 2 of run 1 is there 2 times", "shard 3 of 4 didn't run in run 1"]
        )
        self.assertEqual(
            self.wrong(first, second, ((1, 3, 1), second[1]), fourth),
            ["shard 3 of run 1 says that it is 2 of 4", "b ran in 2 shards of run 1"],
        )
        self.assertEqual(self.wrong(first, second, fourth), ["shard 3 of 4 didn't run in run 1"])
        self.assertEqual(self.wrong(first, second, third), ["shard 4 of 4 didn't run in run 1"])
        self.assertEqual(self.wrong(*four(), ((1, 5, 1), fourth[1]))[0], "shard 5 of run 1 says that it is 4 of 4")

    def test_a_program_that_two_shards_ran(self):
        self.assertEqual(self.wrong(*four(_3="c b")), ["b ran in 2 shards of run 1"])

    def test_only_a_named_program_may_leave_shards_empty(self):
        self.assertEqual(self.wrong(*four(_3="")), ["shard 3 of run 1 finished no program"])
        for share, its, good in (
            ("hello", ["hello"], True),
            ("assuming boxes", ["assuming", "boxes"], True),
            ("assuming boxes", ["hello"], False),
            ("assuming boxes", ["assuming"], False),
            ("hello", [], False),
            ("1/1", ["hello"], False),
            ("17/18", ["hello"], False),
        ):
            shards = [((1, shard, 1), line(share, shard, 4, *its * (shard == 1))) for shard in range(1, 5)]
            self.assertEqual(not self.wrong(*shards), good, share)

    def test_a_shard_has_to_say_what_it_finished(self):
        first, second, third, fourth = four()
        for silent in ("", "killed", f"{second[1]}\n{second[1]}", line("2/4", "x", 4, "b"), "variants-shard-v1\tshare=2/4"):
            with self.subTest(silent):
                said = self.wrong(first, ((1, 2, 1), silent), third, fourth)
                self.assertEqual(said, ["shard 2 of run 1 doesn't say what it finished"])
        self.assertEqual(self.wrong(), ["no shard has a log"])

    def test_shards_of_another_division(self):
        for other in (line("1/4", 2, 4, "b"), line("2/4", 2, 5, "b")):
            self.assertRegex(self.wrong(four()[0], ((1, 2, 1), other), *four()[2:])[0], "the shards are of different shares")

    def test_the_last_attempt_of_a_shard_counts(self):
        first, second, third, fourth = four()
        again = ((1, 2, 2), second[1])
        self.assertEqual(self.wrong(first, again, ((1, 2, 1), "killed"), third, fourth), [])
        self.assertEqual(self.wrong(first, second, again, fourth), ["shard 3 of 4 didn't run in run 1"])
        self.assertEqual(len(self.wrong(first, second, ((1, 2, 2), "killed"), third, fourth)), 1)

    def test_what_bazel_and_its_options_say_has_to_be_there(self):
        shards = ran(*four())
        for (runs, of, wanted), wrong in (
            ((1, 4, "2/4"), []),
            ((2, 4, "2/4"), [*(f"shard {shard} of 4 didn't run in run 2" for shard in range(1, 5))]),
            ((1, 5, "2/4"), ["these are the shards of 2/4 in 4, and not of 2/4 in 5"]),
            ((1, 4, "3/4"), ["these are the shards of 2/4 in 4, and not of 3/4 in 4"]),
        ):
            self.assertEqual(variant_shards.wrong_with(shards, runs, of, wanted)[: len(wrong) or None], wrong)
        whole = kept()
        self.assertEqual(variant_shards.wrong_with(whole, 1, 4, "1/1"), [])
        lost = whole[2]["says"]["programs"].pop()
        self.assertEqual(variant_shards.wrong_with(whole, 1, 4, "1/1"), [f"{lost} didn't run in run 1"])

    def test_only_the_runs_that_bazel_counted(self):
        """Their numbers begin at 1, as those of shards and attempts do."""
        again = four(run=2)
        odd = "shard {} of run {}, attempt {}, is none that Bazel counted".format
        for more, runs, wrong in (
            (again, 2, []),
            (again, 1, [odd(shard, 2, 1) for shard in range(1, 5)]),
            (four(run=0), 1, [odd(shard, 0, 1) for shard in range(1, 5)]),
            (four(run=0), 0, [odd(shard, 0, 1) for shard in range(1, 5)]),
            ([((1, 0, 1), again[0][1])], 1, [odd(0, 1, 1)]),
            ([((1, 1, 0), again[0][1])], 1, [odd(1, 1, 0)]),
        ):
            with self.subTest(more=more[0][0], runs=runs):
                said = variant_shards.wrong_with(ran(*four(), *more), runs, 4, "2/4")
                self.assertEqual([it for it in said if "none that" in it], wrong)
                self.assertEqual(not said, not wrong)

    def test_a_selection_without_a_program(self):
        for share in (" ", "   "):
            shards = ran(*(((1, shard, 1), line(share, shard, 4)) for shard in range(1, 5)))
            self.assertEqual(variant_shards.wrong_with(shards, 1, 4, share), ["no program was named"])
            self.assertEqual(variant_shards.wrong_together([{"shards": shards}]), ["no program was named"])

    def test_no_run_completes_another(self):
        self.assertEqual(self.wrong(*four(), *four(run=2)), [])
        half = self.wrong(*four()[:2], *four(run=2)[2:])
        missing = [f"shard {shard} of 4 didn't run in run {run}" for run, shard in ((1, 3), (1, 4), (2, 1), (2, 2))]
        self.assertEqual([it for it in half if "didn't" in it], missing)
        self.assertEqual(self.wrong(*four(), *four(run=3))[:1], ["shard 1 of 4 didn't run in run 2"])
        self.assertEqual(self.wrong(*four(), *four(run=2, _1="a")), ["run 2 finished other programs than run 1"])


class Shares(unittest.TestCase):
    def setUp(self):
        self.shares = [{"variants": f"{n}/4", "shards": kept(f"{n}/4")} for n in range(1, 5)]
        self.names = variant_shards.programs()

    def wrong(self, names=None):
        return variant_shards.wrong_together(self.shares, self.names if names is None else names)

    def test_a_whole_run(self):
        self.assertGreater(len(self.names), 50)
        self.assertEqual(self.wrong(), [])
        self.shares = [{"shards": kept()}]  # one machine with everything
        self.assertEqual(self.wrong(), [])

    def test_a_program_that_no_share_ran(self):
        for add, wrong in ((["new"], ["new ran in no share"]), ([], [])):
            self.assertEqual(self.wrong([*self.names, *add]), wrong)
        self.assertEqual(self.wrong(self.names[1:]), [f"{self.names[0]} ran, and is no program of variants.sh"])
        self.shares[1]["shards"][0]["says"]["programs"].remove(self.names[1])
        self.assertEqual(self.wrong(), [f"{self.names[1]} ran in no share"])
        self.assertEqual(self.wrong([]), [])  # nobody said which there are

    def test_a_program_in_two_shares(self):
        self.shares[1]["shards"][0]["says"]["programs"].append(self.names[0])
        self.assertEqual(self.wrong(), [f"{self.names[0]} ran in 2 shares"])

    def test_a_share_that_ran_as_another(self):
        self.shares[1]["shards"] = kept("1/4")
        self.assertIn("share 2/4 ran as 1/4", self.wrong([]))

    def test_a_share_without_shards(self):
        del self.shares[2]["shards"]
        self.assertEqual(self.wrong([]), ["share 3/4: no shard has a log"])
        self.shares[2]["shards"] = [it for it in kept("3/4") if it["shard"] != 2]
        self.assertEqual(self.wrong([]), ["share 3/4: shard 2 of 4 didn't run in run 1"])

    def test_one_named_program(self):
        """./dev test with --test_env=VARIANTS=hello."""
        shards = [((1, shard, 1), line("hello", shard, 4, *["hello"] * (shard == 1))) for shard in range(1, 5)]
        self.assertEqual(variant_shards.wrong_together([{"shards": ran(*shards)}]), [])

    def test_the_lines_of_a_whole_log(self):
        text = [*logs("2/4"), "variants-time-v1\tprogram\tprogram=a", "x\tvariants-shard-v1", "variants-shard-v1\tshard=1"]
        self.assertEqual([it and it["shard"] for it in variant_shards.said(text)], [1, 2, 3, 4, None])


if __name__ == "__main__":
    unittest.main()
