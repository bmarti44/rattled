// SPDX-License-Identifier: Apache-2.0
// Tests what confine.c refuses and how timers.c keeps timers, without a guest or the model, which
// lets a guest make only some of these calls. `check.sh` runs it.
#define _GNU_SOURCE
#include "confine.h"
#include "timers.h"
#include <asm/ioctls.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/kd.h>
#include <netinet/in.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/socket.h>
#include <sys/uio.h>
#include <time.h>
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

// Without --net a guest may use the sockets it has, but not name a peer or set a protocol option.
static void test_offline(void) {
  int ends[2];
  must(socketpair(AF_UNIX, SOCK_DGRAM, 0, ends) == 0, "socketpair");
  // Two options of 16 and 20 bytes: the length, the level with the type, and a value.
  long types[] = {(long)SCM_RIGHTS << 32, (long)IP_TTL << 32};
  long options[] = {16, types[0] | SOL_SOCKET, 20, types[1] | IPPROTO_IP, 1};
  struct iovec data = {"x", 1};
  struct msghdr message = {.msg_iov = &data, .msg_iovlen = 1, .msg_control = options};
  message.msg_controllen = 16;
  expect("an option of the socket", 1, ANSWER(SYS_sendmsg, ends[0], (long)&message));
  message.msg_controllen = 36;
  expect("an option of a protocol", -EACCES, ANSWER(SYS_sendmsg, ends[0], (long)&message));

  struct sockaddr peer = {.sa_family = AF_UNIX};
  message = (struct msghdr){.msg_name = &peer, .msg_iov = &data, .msg_iovlen = 1};
  expect("a message to no address", 1, ANSWER(SYS_sendmsg, ends[0], (long)&message));
  expect("bytes to no address", 1, ANSWER(SYS_sendto, ends[0], (long)"x", 1, 0, (long)&peer, 0));
  message.msg_namelen = 2;
  expect("a message to a peer", -EACCES, ANSWER(SYS_sendmsg, ends[0], (long)&message));
  expect("bytes to a peer", -EACCES, ANSWER(SYS_sendto, ends[0], (long)"x", 1, 0, (long)&peer, 2));
}

static int set_timer(void) {
  int timer;
  long result;
  struct sigevent event = {.sigev_notify = SIGEV_SIGNAL, .sigev_signo = SIGUSR1};
  struct itimerspec later = {.it_value.tv_sec = 1000};
  keep_time(SYS_timer_create, (long[6]){CLOCK_MONOTONIC, (long)&event, (long)&timer}, &result);
  must(result == 0, "timer_create");
  keep_time(SYS_timer_settime, (long[6]){timer, 0, (long)&later}, &result);
  must(result == 0, "timer_settime");
  return timer;
}

static void test_timers(void) {
  int other = set_timer();
  siginfo_t found = {.si_code = SI_TIMER};
  found.si_timerid = set_timer();
  expect("the signal of a timer", 1, describe_timer(&found));
  expect("the guest's number for it", SIGUSR1, found.si_signo);
  long result;
  keep_time(SYS_timer_delete, (long[6]){other}, &result);
  expect("the signal of a timer after another has gone", 1, describe_timer(&found));
  keep_time(SYS_timer_delete, (long[6]){found.si_timerid}, &result);
  expect("the signal of a deleted timer", 0, describe_timer(&found));

  set_timer();
  forget_timers();
  expect("a change to a timer of the parent", 0, withdrawn_timer(&found));
}

int main(void) {
  test_terminal();
  test_signals();
  test_offline();
  test_timers();
  return failed;
}
