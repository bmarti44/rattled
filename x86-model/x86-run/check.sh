#!/bin/sh
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: test.c tests the host shim, and a program tries bad arguments.
# Builds the runner, tests its host shim, boots a tiny kernel and compares the output and status of a few programs with native runs.
# BUILD_ONLY skips the runs, and BOOT_ONLY all but the boots.
set -e
[ "$(uname -sm)" = "Linux x86_64" ] || { echo "The runner needs x86-64 Linux."; exit 1; }
export LC_ALL=C  # some systems map a file of 200 MB for other locales, which is slow on the model
cd "$(dirname "$0")"
if [ -n "${SUDO_USER:-}" ] && [ "$(stat -c %u .)" != "$(id -u)" ]; then echo "Run this without sudo."; exit 1; fi
lake build --wfail
if grep -nwE "sorry|axiom|native_decide|unsafe|_unsafe_rec|implemented_by" -r X86Run X86Run.lean; then exit 1; fi
if grep -nwE "extern|csimp" -r X86Run/Boot X86Run/Fast; then exit 1; fi
[ -z "$BUILD_ONLY" ] || exit 0
cc -Wall -Wextra -Werror -o .lake/test test.c confine.c timers.c
.lake/test
runner=$PWD/.lake/build/bin/x86-run examples=$PWD/../x86-user/examples

observe() { { echo some input | timeout 600 "$@" && echo status 0 || echo status $?; } 2> /dev/null; }

same() {
  model=$(observe "$runner" "$@") native=$(observe "$@")
  [ "$model" = "$native" ] && return
  printf 'differs: %s\non the model:\n%s\nnatively:\n%s\n' "$*" "$model" "$native"
  exit 1
}

# A kernel that prints 7 and halts.
cc -static -nostdlib -e 0x401000 -x assembler -o .lake/kernel - << 'END'
mov $0x3F8, %dx; mov $0x37, %al; out %al, %dx; hlt
END
boots() { [ "$(observe "$runner" --boot .lake/kernel "$@")" = "7status 0" ] || { echo "the test kernel did not boot: $*"; exit 1; }; }
boots --cores 4
boots --amd
boots --interpreter
[ -z "$BOOT_ONLY" ] || exit 0  # the runs below need Landlock
"$runner" "$examples/hello" > /dev/null  # says why, if this computer cannot run processes

# Linux refuses all but the second of these calls before it looks at the bad pointer.
cc -w -o .lake/errors -x c - << 'END'
#include <errno.h>
#include <stdio.h>
#include <sys/epoll.h>
#include <sys/random.h>
#include <sys/uio.h>
#include <time.h>
#define TRY(call) (errno = 0, call, printf(#call ": %d\n", errno))
int main(void) {
  void *bad = (void *)8;
  TRY(readv(0, bad, 1025));
  TRY(readv(0, bad, 1024));
  TRY(epoll_wait(epoll_create1(0), bad, -1, 0));
  TRY(getrandom(bad, 8, 99));
  TRY(nanosleep(&(struct timespec){0, -1}, bad));
}
END
same "$PWD/.lake/errors"

for example in hello echo threads; do same "$examples/$example"; done
same "$(command -v ls)" -l /usr
same "$(command -v sha256sum)"
same /bin/sh -c '/bin/echo a; tr a-z A-Z | rev'
echo ok
