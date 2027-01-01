#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Run rustc with time on the isolated trial machine. Log only the crate name, phase and times."""

import shlex
import sys
from pathlib import Path

wrapper = Path(sys.argv[1])
text = wrapper.read_text()
start = r'''began=$(date +%s.%N)
crate=probe
for ((i=1; i<$#; i++)); do
  if [[ ${!i} == --crate-name ]]; then
    i=$((i+1))
    crate=${!i}
    break
  fi
done
kind=program
if [[ $PWD == */build/cargo/image* ]]; then kind=library; fi
'''
prefix = 'exec "${@/#link-arg='
assert text.count(prefix) == 1
place = shlex.quote(sys.argv[2] + "/rustc")
measured = 'exec /usr/bin/time -ao ' + place + ' -f "$began $(date +%s.%N) $kind $crate %e %U %S %M %x" '
wrapper.write_text(text.replace("# Cargo runs", start + "# Cargo runs").replace(prefix, measured + prefix[5:]))
