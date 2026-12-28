"""script_of.py DEFS NAME PROGRAM FINDS_USED LIMIT...: the script that this defs.bzl writes for such a test."""
import re, sys
from types import SimpleNamespace as N
defs, name, program, finds, *limits = sys.argv[1:]
text = open(defs).read()
i = text.index("_SIGNAL ="); j = text.index("_run_test = rule(")
env = {}
exec(text[i:j].replace("def _run_test_impl", "def impl"), env)
env["_script"] = lambda ctx, text, files, p=None: "#!/bin/sh\n" + text
f = N(input=None, output=None, errors=None)
ctx = N(attr=N(ulimits=limits, finds_used=finds == "yes", variables={}, arguments=[], signal="", status=0, program=None),
        executable=N(program=N(short_path=program)), file=f, files=N(input=[], output=[], errors=[]))
sys.stdout.write(env["impl"](ctx))
