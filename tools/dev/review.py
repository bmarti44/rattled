"""Has Astra review this checkout, by the prompt in a file, or go on with an earlier review.

Astra and the agents that it starts can read this repository and the installed tools. Your other files
and your shell's variables can hold passwords, so they see none of those files and only KEPT of these.
"""

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

import pinned

KEPT = ("HOME", "PATH", "LANG", "USER")
# They write their commands for bash, but Codex runs them in the user's shell. This makes zsh read them like bash.
LIKE_BASH = "setopt no_nomatch no_equals sh_word_split ksh_arrays bash_rematch"


def environment(scratch):
    Path(scratch, ".zshenv").write_text(LIKE_BASH + "\n", encoding="utf-8")
    kept = {name: os.environ[name] for name in KEPT if name in os.environ}
    return kept | {"TERM": "dumb", "TMPDIR": str(scratch), "ZDOTDIR": str(scratch), "GIT_CONFIG_GLOBAL": "/dev/null"}


def command(prompt, session):
    readable = [pinned.state().parent / ".git", pinned.FOLDER, Path("/opt/homebrew")]
    files = {":minimal": "read", ":tmpdir": "write", **{str(folder): "read" for folder in readable if folder.is_dir()}}
    table = ",".join(f"{json.dumps(place)}={json.dumps(access)}" for place, access in files.items())
    settings = (
        'model_reasoning_effort="xhigh"',
        'default_permissions="review"',
        f'permissions.review.filesystem={{{table},":workspace_roots"={{"."="read"}}}}',
        "permissions.review.network.enabled=false",
    )
    options = ["-m", "gpt-6.3-astra", *(word for setting in settings for word in ("-c", setting))]
    how = ["resume", *options, session] if session else ["--subagents", *options]
    return ["codex", "--search", "exec", *how, prompt]


def main(file, session=None):
    words, log = command(Path(file).read_text(encoding="utf-8"), session), pinned.state() / f"review-{pinned.ROOT.name}.log"
    print(f"Its steps: {log}", flush=True)
    with tempfile.TemporaryDirectory() as scratch, open(log, "w", encoding="utf-8") as steps:
        done = subprocess.run(words, cwd=pinned.ROOT, env=environment(scratch), stdin=subprocess.DEVNULL, stderr=steps)
    found = re.search(r"^session id: (\S+)", log.read_text(encoding="utf-8"), re.MULTILINE)
    print(f"  For the next round: ./dev review PROMPT {found[1] if found else 'SESSION'}")
    return done.returncode
