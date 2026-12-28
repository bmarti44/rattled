#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# run.sh EXAMPLE: has the example link programs that each start another one, and runs them. No theorem speaks
# of the child, so these are the checks of what it does. They can't show what std's `Command` has to see to:
# that the parent keeps no descriptor of the child's open, that the error's is close-on-exec, and that all
# goes well with 0 to 2 closed in the parent.
set -euo pipefail

example=$PWD/$1
cd "$TEST_TMPDIR"

# starts STATUS OUTPUT ERROR FOLDER COPIES PROGRAM ARGUMENT...: the output is what the program writes to copies of
# descriptor 3, which is open and close-on-exec, and then what it writes to the output that it inherits, as
# `inherited: TEXT`. A blocked signal and an ignored SIGPIPE are what it mustn't inherit. An error is Linux's number
# and the step.
starts() {
    local expected="$1|$2|$3" status=0
    shift 3
    "$example" program "$@"
    chmod +x program
    env --block-signal=TERM ./program > inherited 3> output 4> error || status=$?
    local found="$status|$(cat output <(sed 's/^/inherited: /' inherited))|$(od -An -td4 error | xargs)"
    [[ $found == "$expected" ]] || { echo "$* gave $found, and not $expected"; exit 1; }
}

starts 0 'hello world' '' '' 3:1 /bin/echo hello world
starts 0 /usr '' /usr 3:1 /bin/pwd
starts 0 COLOR=blue '' '' 3:1 /usr/bin/env
starts 0 2 '' '' 3:1 /bin/grep -cE '^SigBlk:.0{16}$|^SigIgn:.[0-9a-f]{12}[02468ace][0-9a-f]{3}$' /proc/self/status

# Two pairs, and then none.
starts 0 $'one\ntwo' '' '' '3:1 3:2' /bin/sh -c 'echo one; echo two >&2'
starts 0 'inherited: one' '' '' '' /bin/echo one

# The fifth word is the number of the process group, and the first the shell's own.
# shellcheck disable=SC2016 # the shell that is started expands it
leads='read -r own _ _ _ group _ < /proc/$$/stat; [ "$own" = "$group" ] && echo leads || echo follows'
starts 0 follows '' '' 3:1 /bin/sh -c "$leads"
starts 0 leads '' '' 'group 3:1' /bin/sh -c "$leads"

# ENOENT twice, and EBADF.
starts 127 '' '-2 3' '' 3:1 /bin/no-such-program
starts 127 '' '-2 2' /no-such-folder 3:1 /bin/pwd
starts 127 '' '-9 1' '' 99:1 /bin/pwd
