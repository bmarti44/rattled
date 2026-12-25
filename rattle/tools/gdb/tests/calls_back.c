// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

#include <signal.h>

int inner(int);

int call_back(int value) {
    raise(SIGTRAP); // gdb stops here, and doesn't hand the signal on
    return inner(value) + 1;
}
