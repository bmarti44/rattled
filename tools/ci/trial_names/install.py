# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Instrument a private copy of the client. Never edit the checkout or kernel sources."""

import sys
from pathlib import Path


def install(root):
    path = root / "antt/crates/antt-elab/src/session/kernel.rs"
    assert path.is_file() and not path.is_symlink()
    body = path.read_text()

    def sub(source, before, after, number):
        assert source.count(before) == number, before
        return source.replace(before, after)

    body = sub(
        body,
        "pub struct Judge<T>(T);",
        """// Changed by the Rattled project for a trial. Keep the recorder outside both kernels.
mod tape;
pub struct Judge<T>(T, Option<u64>);""",
        1,
    )
    body = sub(body, "Judge(antt_judge::Kernel::open())", "Judge(antt_judge::Kernel::open(), tape::open())", 2)
    body = sub(body, "Judge(antt_proved::Kernel::open())", "Judge(antt_proved::Kernel::open(), None)", 1)
    body = sub(body, "Box::new(Judge(self.0.connect()))", "Box::new(Judge(self.0.connect(), None))", 2)
    body = body.replace(
        "Box::new(Judge(self.0.connect(), None))",
        """match self.1 {
            Some(id) => tape::connect(id, self.0.connect()),
            None => Box::new(Judge(self.0.connect(), None)),
        }""",
        1,
    )
    path.write_text(body)
    tape = path.with_suffix("") / "tape.rs"
    tape.parent.mkdir(exist_ok=True)
    with tape.open("xb") as out:
        out.write(Path(__file__).with_name("tape.rs").read_bytes())


if __name__ == "__main__":
    install(Path(sys.argv[1]))
