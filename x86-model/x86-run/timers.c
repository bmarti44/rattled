// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: a new process starts with no timers, and a timer that is
// deleted is forgotten.
// Keeps the guest's timers as timers of the runner.
#define _GNU_SOURCE
#include "timers.h"
#include "confine.h"
#include <errno.h>
#include <stdlib.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

// The timers that the guest has now, in no order.
static struct timer {
  int id, signal, thread, overrun;
} *timers;
static unsigned count, room;
static int withdrawn = -1;

static struct timer *find(int id) {
  for (unsigned i = 0; i < count; i++)
    if (timers[i].id == id) return &timers[i];
  return NULL;
}

// Every timer sends the runner a signal that is harmless to it.
static long create(int clock, const struct sigevent *given, int *answer) {
  struct timer asked = {.signal = SIGALRM};
  struct sigevent event = given ? *given : (struct sigevent){0};
  if (answer == NULL) return -EFAULT;
  if (clock == CLOCK_REALTIME_ALARM || clock == CLOCK_BOOTTIME_ALARM) return -EPERM;
  if (event.sigev_signo > 0 && event.sigev_signo <= 64) {
    asked.signal = event.sigev_signo;
    if (event.sigev_notify == SIGEV_THREAD_ID) asked.thread = event._sigev_un._tid;
    if (asked.thread > 0) event.sigev_notify = SIGEV_SIGNAL;
    event.sigev_signo = SIGSTKFLT;
  }
  if (clock < 0) clock |= ~7;  // it names a process or thread, taken to be the caller
  if (syscall(SYS_timer_create, clock, given ? &event : NULL, &asked.id) != 0) return -errno;
  if (count == room) timers = realloc(timers, (room += 16) * sizeof *timers);
  must(timers != NULL, "realloc");
  *answer = asked.id;
  timers[count++] = asked;
  return 0;
}

int keep_time(long number, const long *a, long *result) {
  struct timer *timer;
  switch (number) {
  case BECOME:
    while (count > 0) syscall(SYS_timer_delete, timers[--count].id);
    return 0;
  case SYS_timer_create:
    *result = create(a[0], (struct sigevent *)a[1], (int *)a[2]);
    return 1;
  case SYS_timer_getoverrun:
    timer = find(a[0]);
    *result = timer ? timer->overrun : -EINVAL;
    return 1;
  case SYS_timer_settime:
  case SYS_timer_delete:
    if ((*result = perform(number, a)) != 0) return 1;
    timer = find(withdrawn = a[0]);
    timer->overrun = 0;
    if (number == SYS_timer_delete) *timer = timers[--count];
    return 1;
  case SYS_timer_gettime:
  case SYS_alarm:
  case SYS_getitimer:
  case SYS_setitimer:
    *result = perform(number, a);
    return 1;
  default: return 0;
  }
}

void forget_timers(void) { count = 0, withdrawn = -1; }

int describe_timer(siginfo_t *found) {
  const struct timer *timer = find(found->si_timerid);
  if (timer == NULL) return 0;  // deleted, perhaps by an earlier program
  found->si_signo = timer->signal;
  ((long *)found)[15] = timer->thread;
  return 1;
}

int withdrawn_timer(siginfo_t *found) {
  if (withdrawn < 0) return 0;
  *found = (siginfo_t){.si_code = SI_TIMER};
  found->si_timerid = withdrawn;
  withdrawn = -1;
  return 1;
}

void note_overrun(unsigned id, int overrun) {
  struct timer *timer = find(id);
  if (timer != NULL) timer->overrun = overrun;
}
