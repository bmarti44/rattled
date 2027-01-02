# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""main.py MODE WORK OUT: what job.sh runs once the compilers and the steps' inputs are there."""

import json
import shutil
import sys
from pathlib import Path

import same
import times
import words
from forms import FORMS, OUTPUTS, digest, form_said, prepared, run, words_of

LABELS = {name: label for label, name in OUTPUTS.items()}


def actions_of(file):
    """Each step's words and environment, as Bazel gives them."""
    found = {}
    for action in json.loads(file.read_bytes())["actions"]:
        said = action.get("arguments", [])
        if "--output" not in said:
            continue
        label = LABELS.get(Path(said[said.index("--output") + 1]).name)
        kind = action["mnemonic"].removeprefix("Rattle").lower()
        if label is None or kind not in said:
            continue
        said = said[said.index(kind) :]
        assert label not in found, label
        assert not any(word.startswith("@") or word.endswith(".params") or word in ("--no-module-files", "--trial") for word in said), said
        found[label] = said, {it["key"]: it.get("value", "") for it in action.get("environmentVariables", [])}
    assert set(found) == set(OUTPUTS), set(OUTPUTS) - set(found)
    return found


def tape(one, cwd, actions, work, out):
    """Each form proves the small program on one thread. They have to ask the kernel the same, and its answers have to stand when it is asked again."""
    folder = work / "tape"
    folder.mkdir()
    said, env = actions["logic"]
    prepared(folder, "logic")
    assert run([one, *words_of(folder, "logic", said)], cwd, {**env, "NAMES_FORM": "old"}, work / "tape.log") == 0
    said, env = actions["contracts"]
    assert run([one, *words_of(folder, "contracts", said)], cwd, {**env, "NAMES_FORM": "old"}, work / "tape.log") == 0
    said, env = actions["small"]
    asked = {}
    for form in FORMS:
        given = words_of(folder, "small", said)
        given[given.index("--threads") + 1] = "1"
        frames = work / f"{form}.frames"
        status = run([one, *given], cwd, {**env, "NAMES_FORM": form, "ENGINE_WRITE": str(frames)}, work / "tape.log")
        assert status == 0, (work / "tape.log").read_text()[-2000:]
        form_said(work / "tape.log", form)
        asked[form] = frames.stat().st_size, digest(frames)
        for path in folder.glob(OUTPUTS["small"] + "*"):
            shutil.rmtree(path) if path.is_dir() else path.unlink()
        print("asked of the kernel:", form, *asked[form], flush=True)
    (out / "asked.json").write_text(json.dumps(asked) + "\n")
    answers = set()
    for form in FORMS:
        status = run([one, *words_of(folder, "small", said)], cwd, {**env, "NAMES_FORM": form, "ENGINE_REPLAY": str(work / "old.frames")}, work / "tape.log")
        lines = [line for line in (work / "tape.log").read_text(errors="replace").splitlines() if line.startswith("engine-checked ")]
        assert status == 41 and len(lines) == 1, (form, status, lines)
        answers.add(lines[0])
        print("the kernel's answers again:", form, lines[0], flush=True)
    assert len(answers) == 1, answers
    shutil.rmtree(folder)
    assert len(set(asked.values())) == 1, ("the forms ask the kernel differently", asked)


def main(mode, work, out):
    cwd, actions, one = work / "cache/execroot/_main", actions_of(work / "actions.json"), work / "one/rattle"
    if mode == "times":
        rattles = {form: work / form / "rattle" for form in FORMS}
        times.run(rattles, cwd, actions, work, out, keeps=(0, 2))
    elif mode == "same":
        # In the second form it also measures the searches that the third one saves.
        for label, (said, env) in actions.items():
            actions[label] = said, {**env, "NAMES_TIMED": str(out / f"searches.{label}")}
        same.run(one, cwd, actions, work, out, list(OUTPUTS))
        for label in OUTPUTS:
            file = out / f"searches.{label}"
            if file.exists():
                print("searches that a remembered count saves:", label, file.read_text().strip(), flush=True)
    elif mode == "words":
        words.run(one, cwd, *actions["logic"], work, out, FORMS)
    elif mode == "tape":
        tape(one, cwd, actions, work, out)
    else:
        raise SystemExit("no such mode")


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]))
