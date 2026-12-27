#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# A whole link refuses a program with a system call that Rattled can't make on ARM64. An incremental build keeps its
# first runtime, so it finds no such call. Then the call itself has to stop the program and say its name: Linux must
# never see x86-64's number for it.
set -euo pipefail

rattle=$(realpath -s "$RATTLE")
core=$(realpath -s "$(dirname "$0")/../../../../library/core/core")
mkdir -p "$1"
cd "$1"

# Only the library may declare a system call, and a crate with this name counts as a part of it.
cat > os.rt << END
#![allow(unproved_code)]
#[system_call = "getpid"]
pub unsafe fn getpid() -> isize;
#[system_call = "getppid"]
pub unsafe fn getppid() -> isize;
END

build() {
  "$rattle" build --unproved --crate-name app --library-crates core,os "$@" \
    "core=$core.rti" os=os.rt,core app=app.rt,core,os
}

# main BODY: the program, which can make one call that has an answer and one that has none.
main() {
  cat > app.rt << END
#![allow(unproved_code)]
fn main() -> u8 { $1 }
END
}

# runs STATUS SAID: the incremental build passes, and its program ends so.
runs() {
  local answer status=0
  read -r answer <&"${COPROC[0]}" || answer=ended
  [ "$answer" = ok ] || { echo "the build failed:"; cat errors; exit 1; }
  ./app 2> said || status=$?
  [ "$status $(cat said)" = "$1 $2" ] || { echo "expected $1 $2, and found $status $(cat said)"; exit 1; }
}
edit() {
  main "$1"
  echo >&"${COPROC[1]}"
}

main 'if unsafe { os::getpid() } > 0 { 3 } else { 4 }'
coproc build --incremental --output app 2> errors
runs 3 ""

edit 'if unsafe { os::getppid() } > 0 { 5 } else { 6 }'
runs 133 "Rattled can't make this system call on ARM64 yet: getppid"
if build --output whole 2> refused; then echo "expected the whole link to fail"; exit 1; fi
grep -F 'the program makes the system call `getppid`' refused

edit 'if unsafe { os::getpid() } > 0 { 7 } else { 8 }'
runs 7 ""
