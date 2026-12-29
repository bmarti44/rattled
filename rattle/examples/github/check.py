#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Run the example's checks on a local transcript, then its build step with an argument recorder."""

import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest.mock import patch

workflow = Path(__file__).with_name("rattled-proofs.yml").read_text(encoding="utf-8")
metadata = textwrap.dedent(workflow.split("python3 -I - <<'PY'\n")[1].split("\n          PY\n")[0])
build = textwrap.dedent(workflow.split("ARTIFACT: ")[1].split("run: |\n")[1].split("\n      - name:")[0])
repo = "Andersonlimahw/rattle-verified-systems-poc"
sha = "a" * 40


class Origin(unittest.TestCase):
    def setUp(self):
        source = {"id": 12, "full_name": repo, "fork": False}
        self.run_info = {
            "repository": source,
            "head_repository": source.copy(),
            "path": ".github/workflows/rattled-proofs.yml",
            "event": "push",
            "head_branch": "main",
            "status": "completed",
            "conclusion": "success",
            "head_sha": sha,
            "id": 68,
            "run_attempt": 2,
        }
        self.comparison = {"status": "ahead", "merge_base_commit": {"sha": sha}}
        self.origin = {"id": 68, "head_branch": "main", "head_sha": sha, "repository_id": 12, "head_repository_id": 12}
        self.item = {"id": 491, "name": "arithmetic-proofs-2", "expired": False, "size_in_bytes": 987, "workflow_run": self.origin}
        self.runs = {"workflow_runs": [self.run_info]}
        self.files = {"artifacts": [self.item], "total_count": 1}
        self.responses = {
            "actions/workflows/rattled-proofs.yml/runs?event=push&branch=main&status=success&per_page=1": self.runs,
            f"compare/{sha}...main": self.comparison,
            "actions/runs/68/artifacts?name=arithmetic-proofs-2": self.files,
        }

    def reply(self, command):
        self.assertEqual(command[:2], ["gh", "api"])
        self.assertTrue(command[2].startswith(f"repos/{repo}/"))
        return json.dumps(self.responses[command[2].removeprefix(f"repos/{repo}/")]).encode()

    def selected(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "answers"
            output.touch()
            env = {"GITHUB_OUTPUT": str(output), "GITHUB_REPOSITORY": repo, "GITHUB_REPOSITORY_ID": "12"}
            with patch.dict(os.environ, env, clear=True), patch("subprocess.check_output", self.reply):
                try:
                    exec(metadata, {})
                except SystemExit as exc:
                    if exc.code:
                        raise
            return output.read_text()

    def test_previous_run(self):
        self.assertEqual(self.selected(), "run=68\nartifact=491\n")

    def test_fresh(self):
        for obj, empty in ((self.runs, {"workflow_runs": []}), (self.files, {"artifacts": []}), (self.item, {"expired": True})):
            with patch.dict(obj, empty):
                self.assertEqual(self.selected(), "")

    def test_wrong_origin(self):
        for obj, wrong in (
            (self.run_info, {"event": "pull_request", "head_branch": "other", "path": "other.yml", "conclusion": "failure"}),
            (self.run_info["repository"], {"full_name": "someone/else", "id": 13}),
            (self.run_info["head_repository"], {"fork": True, "id": 14}),
            (self.comparison, {"status": "diverged", "merge_base_commit": {"sha": "b" * 40}}),
            (self.item, {"name": "arithmetic-proofs-1", "id": "42", "size_in_bytes": 3000000}),
            (self.files, {"total_count": 2}),
            (self.origin, {"id": 96, "head_branch": "other", "head_sha": "c" * 40, "repository_id": 13, "head_repository_id": 14}),
        ):
            for key, value in wrong.items():
                with self.subTest(key=key, value=value), patch.dict(obj, {key: value}), self.assertRaises(SystemExit):
                    self.selected()


class Builds(unittest.TestCase):
    def test_publication(self):
        self.assertNotIn("pull_request_target", workflow)
        self.assertNotIn("actions/cache", workflow)
        self.assertIn(f"if: github.repository == '{repo}' && github.event.repository.fork == false", workflow)
        self.assertIn("artifact-ids: ${{ steps.previous.outputs.artifact }}", workflow)
        before, after = workflow.split("uses: actions/upload-artifact@")
        self.assertEqual(
            before.strip().splitlines()[-1].strip(),
            "if: success() && github.event_name == 'push' && github.ref == 'refs/heads/main'"
            " && github.event.repository.fork == false",
        )
        self.assertEqual(
            [line.strip() for line in after.splitlines() if "path:" in line], ["path: ${{ runner.temp }}/out/next.proofs"]
        )

    def check_build(self, event, ref, received, expected, fault=""):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            home = root / "tools"
            runner = home / ".local/bin/rattle-run"
            runner.parent.mkdir(parents=True)
            runner.write_text(
                """#!/bin/bash
set -euo pipefail
[[ $1 == --disk-cache=off && $2 == --output && ${!#} == "$RUNNER_TEMP/systems" ]] || exit 1
cmp systems/src/main.rt "${!#}/src/main.rt"
echo "${3##*/}" >> calls
case ${3##*/} in
  fresh) [[ $# == 4 ]] || exit 1 ;;
  checked) [[ $# == 6 && $4 == --suggested-proofs && $5 == "$RUNNER_TEMP/incoming/next.proofs" ]] || exit 1 ;;
  producer) [[ $# == 6 && $4 == --save-proofs && $5 == "$RUNNER_TEMP/out/next.proofs" ]] || exit 1; echo new > "$5" ;;
  *) exit 1 ;;
esac
echo good > "$3"
if [[ ${3##*/} == "$FAULT" ]]; then echo different > "$3"; fi
"""
            )
            runner.chmod(0o700)
            (root / "systems/src").mkdir(parents=True)
            (root / "systems/src/main.rt").write_text("fn main() {}")
            work = root / "job"
            (work / "incoming").mkdir(parents=True)
            if received:
                (work / "incoming/next.proofs").write_text("rows")
            if fault == "extra":
                (work / "incoming/extra").touch()
            if fault == "large":
                (work / "incoming/next.proofs").write_bytes(b"1" * 1048577)
            if fault == "link":
                (work / "incoming/next.proofs").unlink()
                (work / "incoming/next.proofs").symlink_to(root / "systems/src/main.rt")
            env = {
                "PATH": "/bin:/usr/bin",
                "HOME": str(home),
                "RUNNER_TEMP": str(work),
                "GITHUB_EVENT_NAME": event,
                "GITHUB_REF": ref,
                "ARTIFACT": "491" if received else "",
                "FAULT": fault,
            }
            result = subprocess.run(["bash", "-c", build], cwd=root, env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode == 0, not fault, result.stderr)
            self.assertEqual((root / "calls").read_text().split(), expected)
            self.assertEqual((work / "out/next.proofs").exists(), "producer" in expected)

    def test_main_and_other_refs(self):
        self.check_build("push", "refs/heads/main", False, ["fresh", "producer"])
        self.check_build("push", "refs/heads/main", True, ["fresh", "checked", "producer"])
        self.check_build("push", "refs/heads/other", True, ["fresh", "checked"])
        self.check_build("pull_request", "refs/pull/1/merge", True, ["fresh", "checked"])
        self.check_build("pull_request", "refs/pull/1/merge", False, ["fresh"])

    def test_difference_or_extra_file_fails(self):
        for fault in ("extra", "large", "link"):
            self.check_build("push", "refs/heads/main", True, ["fresh"], fault)
        self.check_build("push", "refs/heads/main", True, ["fresh", "checked"], "checked")
        self.check_build("push", "refs/heads/main", True, ["fresh", "checked", "producer"], "producer")


if __name__ == "__main__":
    if sys.argv[1:] == ["--show-build"]:
        # The release's test runs this step with the real compiler. The installer and the GitHub calls stay out.
        print(build, end="")
    else:
        unittest.main(argv=[__file__])
