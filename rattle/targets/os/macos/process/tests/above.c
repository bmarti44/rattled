// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// Says where its arguments, its environment and their lists lie, and fails unless that is as `IsAbove` in
// `../src/Loading.antt` has it. `start.py` starts it with lists of many shapes.

#ifndef ON_GITHUBS_MACS
#error "this tests macOS itself with code from a port, so it runs only on GitHub's Macs, by the workflow macos.yml"
#endif

#include <stdint.h>
#include <stdio.h>
#include <string.h>

static uintptr_t low = UINTPTR_MAX, high = 0;

static void see(const void *start, size_t size) {
  uintptr_t from = (uintptr_t)start;
  if (from < low) low = from;
  if (from + size > high) high = from + size;
}

static void see_list(char **list) {
  size_t count = 0;
  for (; list[count]; count++) see(list[count], strlen(list[count]) + 1);
  see(list, 8 * (count + 1));
}

int main(int argc, char **argv, char **envp) {
  // `main` has saved X29 and X30 below the SP that its caller had.
  uintptr_t sp = (uintptr_t)__builtin_frame_address(0) + 16;
  see_list(argv);
  see_list(envp);
  printf("%#lx to %#lx, with SP at %#lx", low, high, sp);
  return !(sp <= low && high < 1ul << 47);
}
