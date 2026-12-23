// SPDX-License-Identifier: Apache-2.0
// Tests what confine.c refuses and how timers.c keeps timers, without a guest or the model, which
// lets a guest make only some of these calls. `check.sh` runs it.
#define _GNU_SOURCE
#include "confine.h"
#include <asm/ioctls.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/kd.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

static int failed;

static void expect(const char *what, long wanted, long found) {
  if (found == wanted) return;
  printf("%s: %ld instead of %ld\n", what, found, wanted);
  failed = 1;
}

#define ANSWER(number, ...) answer(number, (long[6]){__VA_ARGS__})

// Linux itself lets a process type only into its controlling terminal.
static void test_terminal(void) {
  int master = posix_openpt(O_RDWR | O_NOCTTY);
  setsid();
  must(grantpt(master) == 0 && unlockpt(master) == 0, "pty");
  int terminal = open(ptsname(master), O_RDWR);
  must(terminal >= 0, "pty");
  expect("typing", -EPERM, ANSWER(SYS_ioctl, terminal, TIOCSTI, (long)"x"));
  expect("pasting", -EPERM, ANSWER(SYS_ioctl, terminal, TIOCLINUX, (long)"\3"));
  expect("changing a key", -EPERM, ANSWER(SYS_ioctl, terminal, KDSKBENT, (long)"\0\0\0"));
  expect("changing a key's text", -EPERM, ANSWER(SYS_ioctl, terminal, KDSKBSENT, (long)"\0x"));
}

static void test_signals(void) {
  int self = getpid();
  siginfo_t info = {.si_code = AIMED};
  expect("a forged code", -EPERM, ANSWER(SYS_rt_sigqueueinfo, self, 0, (long)&info));
  expect("one for a thread", -EPERM, ANSWER(SYS_rt_tgsigqueueinfo, self, self, 0, (long)&info));
  info.si_code = SI_QUEUE;
  expect("an honest code", 0, ANSWER(SYS_rt_sigqueueinfo, self, 0, (long)&info));
  expect("one for a thread", 0, ANSWER(SYS_rt_tgsigqueueinfo, self, self, 0, (long)&info));
  expect("tgkill", 0, ANSWER(SYS_tgkill, self, self, 0));
}

int main(void) {
  test_terminal();
  test_signals();
  return failed;
}
