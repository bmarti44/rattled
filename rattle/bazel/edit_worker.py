#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""A local Bazel worker for one theorem at a time. The compiler itself checks each edit.

Bazel owns and empties the declared output tree. Only the running prover remembers earlier proofs.
There is no store to trust, share or delete. Do not add --keeps-proofs or copy back a previous tree.
"""

import contextlib
import json
import os
import select
import subprocess
import sys
import tempfile


def unpack(words):
    """When Bazel chooses a one-shot action it leaves the two argument files for us to read."""
    for word in words:
        if word.startswith("@"):
            with open(word[1:], encoding="utf-8") as lines:
                for line in lines:
                    yield line.removesuffix("\n")
        else:
            yield word


class Session:
    def __init__(self, compiler):
        self.compiler = compiler
        self.child = self.errors = self.words = None

    def close(self):
        if self.child is not None:
            with contextlib.suppress(BrokenPipeError):
                self.child.stdin.close()
            try:
                self.child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.child.kill()
                self.child.wait()
            self.child.stdout.close()
            self.child = None
        if self.errors is not None:
            self.errors.close()
            self.errors = None

    def check(self, words):
        # The same process can check edits of all the crate's files. A change of options, output,
        # interfaces or the file list in the command needs a new process. The compiler is a worker tool,
        # so changing it starts a new worker in Bazel too.
        resumed = self.child is not None and self.child.poll() is None and self.words == words
        if not resumed:
            self.close()
            self.words = words.copy()
            self.errors = tempfile.TemporaryFile()  # noqa: SIM115 - closed with the child after its last edit
            self.child = subprocess.Popen(
                [self.compiler, "theorem", "--incremental", *words[1:]],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=self.errors,
            )
        else:
            self.child.stdin.write(b"\n")
            self.child.stdin.flush()

        # Rattle writes diagnostics before the last line. A pipe for those could fill and block both ends.
        answer = [self.child.stdout.readline() for _ in range(5)]
        self.errors.seek(0)
        report = self.errors.read().decode("utf-8", errors="replace")
        self.errors.seek(0)
        self.errors.truncate()
        if not all(
            line.startswith(field) and line.endswith(b"\n")
            for line, field in zip(answer[:4], (b"made:", b"moved:", b"fixed:", b"again:"))
        ) or answer[-1] not in (b"ok\n", b"failed\n"):
            self.close()
            return 1, report + "error: the incremental prover did not give a complete answer\n"
        if os.environ.get("RATTLE_EDIT_COUNTS") == "1":
            mode = "resumed" if resumed else "started"
            counts = b"".join(answer[:4]).decode("utf-8", errors="replace")
            report += f"Rattle proof worker {mode}\n{counts}"
        if answer[-1] == b"failed\n":
            return 1, report
        return 0, report

    def reply(self, request):
        words = request["arguments"]
        if not words or words[0] != "theorem" or "--tests" in words or "--if-io-tests" in words:
            raise ValueError("only the theorem of a crate without its test harness can keep running")
        status, output = self.check(words)
        return {"requestId": request.get("requestId", 0), "exitCode": status, "output": output}


def serve(compiler):
    session = Session(compiler)
    try:
        while True:
            # Reclaim the prover's memory when no edits arrive. This worker is not multiplexed.
            if session.child is not None and not select.select([sys.stdin], [], [], 120)[0]:
                session.close()
            line = sys.stdin.buffer.readline()
            if not line:
                break
            request = json.loads(line)
            try:
                reply = session.reply(request)
            except (ValueError, OSError) as error:
                session.close()
                reply = {"requestId": request.get("requestId", 0), "exitCode": 1, "output": f"error: {error}\n"}
            print(json.dumps(reply), flush=True)
    finally:
        session.close()


if __name__ == "__main__":
    tool, *args = sys.argv[1:]
    if args == ["--persistent_worker"]:
        serve(tool)
    else:
        os.execv(tool, [tool, *unpack(args)])
