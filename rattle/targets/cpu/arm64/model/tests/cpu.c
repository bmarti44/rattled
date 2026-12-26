// By the Rattled project, after the program that roscopeco's port to ARM64 has for the same purpose.
// SPDX-License-Identifier: Apache-2.0

// Runs single A64 instructions on this processor, each from a given state, and prints the state after it.
//
// Each line of the input is a case: WORD NZCV SP X0..X30 V0..V31, in hexadecimal. `D` before a number adds the address
// of the data, and `C` that of the instruction. The instruction stands in the middle of a block of `BRK`s, each with its
// own number. It runs between two signals, whose handler sets and reads every register, so also SP and X30.
//
// A line of the output is SIGNAL PC NZCV SP X0..X30 V0..V31 BYTES STRAYED after it, and before that PC DATA and SP
// X0..X30 as they were. SIGNAL is `trap` if the next `BRK` stopped it, as it should.
// It is `loop` if the instruction branches to itself.

#define _GNU_SOURCE
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/time.h>
#ifdef __APPLE__
#include <libkern/OSCacheControl.h>
#include <pthread.h>
#else
#include <ucontext.h>
#endif

enum { BLOCK = 512, AT = BLOCK / 2, DATA = 65536, WINDOW = 256, START = (DATA - WINDOW) / 2 };
typedef unsigned __int128 vector;
struct state { uint64_t x[31], sp, pc, nzcv; vector q[32]; };
struct test { uint32_t word; struct state before, after; int signal; uint8_t bytes[WINDOW]; int strayed; };

// A changed word may store anywhere, and the processor ignores the top byte of an address. Most such addresses are at
// some distance from the data, so nothing is mapped for 16 GiB on both sides of it. compare.py notices the others.
static const size_t EMPTY = (size_t)1 << 34;
static uint8_t *data;
static struct test *now;
static struct state caller;
static int is_inside;

#ifdef __APPLE__
static void get(ucontext_t *u, struct state *s) {
  memcpy(s->x, u->uc_mcontext->__ss.__x, 29 * 8);
  s->x[29] = u->uc_mcontext->__ss.__fp; s->x[30] = u->uc_mcontext->__ss.__lr;
  s->sp = u->uc_mcontext->__ss.__sp; s->pc = u->uc_mcontext->__ss.__pc; s->nzcv = u->uc_mcontext->__ss.__cpsr >> 28;
  memcpy(s->q, u->uc_mcontext->__ns.__v, sizeof s->q);
}
static void set(ucontext_t *u, const struct state *s) {
  memcpy(u->uc_mcontext->__ss.__x, s->x, 29 * 8);
  u->uc_mcontext->__ss.__fp = s->x[29]; u->uc_mcontext->__ss.__lr = s->x[30];
  u->uc_mcontext->__ss.__sp = s->sp; u->uc_mcontext->__ss.__pc = s->pc;
  u->uc_mcontext->__ss.__cpsr = (u->uc_mcontext->__ss.__cpsr & 0x0FFFFFFF) | (uint32_t)s->nzcv << 28;
  memcpy(u->uc_mcontext->__ns.__v, s->q, sizeof s->q);
  u->uc_mcontext->__ns.__fpcr = 0;
}
#else
static struct fpsimd_context *floats(ucontext_t *u) {
  struct _aarch64_ctx *it = (void *)u->uc_mcontext.__reserved;
  while (it->magic != FPSIMD_MAGIC) {
    if (!it->magic) abort();
    it = (void *)((char *)it + it->size);
  }
  return (void *)it;
}
static void get(ucontext_t *u, struct state *s) {
  memcpy(s->x, u->uc_mcontext.regs, sizeof s->x);
  s->sp = u->uc_mcontext.sp; s->pc = u->uc_mcontext.pc; s->nzcv = u->uc_mcontext.pstate >> 28 & 15;
  memcpy(s->q, floats(u)->vregs, sizeof s->q);
}
static void set(ucontext_t *u, const struct state *s) {
  memcpy(u->uc_mcontext.regs, s->x, sizeof s->x);
  u->uc_mcontext.sp = s->sp; u->uc_mcontext.pc = s->pc;
  u->uc_mcontext.pstate = (u->uc_mcontext.pstate & ~0xF0000000ull) | s->nzcv << 28;
  memcpy(floats(u)->vregs, s->q, sizeof s->q);
  floats(u)->fpcr = 0;
}
#endif

static void handle(int signal, siginfo_t *info, void *context) {
  (void)info;
  static struct test *seen;
  if (signal == SIGALRM && (!is_inside || now != seen)) {
    seen = is_inside ? now : 0;
    return;
  }
  if (!is_inside) {
    if (signal != SIGTRAP) _Exit(3); // a fault of this program itself
    get(context, &caller);
    caller.pc += 4;
    is_inside = 1;
    set(context, &now->before);
  } else {
    get(context, &now->after);
    now->signal = signal;
    is_inside = 0;
    set(context, &caller);
  }
}

static uint64_t number(uint64_t pc) {
  char *word = strtok(0, " \n");
  uint64_t base = *word == 'D' ? (uint64_t)data + START : *word == 'C' ? pc : 0;
  return base + strtoull(word + (base != 0), 0, 16);
}

static void show(const struct state *s) {
  printf(" %llx", (unsigned long long)s->sp);
  for (int i = 0; i < 31; i++) printf(" %llx", (unsigned long long)s->x[i]);
}

int main(int count, char **arguments) {
  if (count != 2) return 2;
  size_t cases = strtoul(arguments[1], 0, 10), blocks = (cases + 31) / 32 * 32, size = blocks * BLOCK * 4; // whole pages, of 64 KB at most
  void *far = (void *)0x300000000; // so that a branch by up to 128 MB meets no other code
#ifdef __APPLE__
  uint32_t *code = mmap(far, size, PROT_READ | PROT_WRITE | PROT_EXEC, MAP_PRIVATE | MAP_ANON | MAP_JIT, -1, 0);
  pthread_jit_write_protect_np(0);
#else
  uint32_t *code = mmap(far, size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
#endif
  data = mmap(0, 2 * EMPTY, PROT_NONE, MAP_PRIVATE | MAP_ANON | MAP_NORESERVE, -1, 0);
  if (data == MAP_FAILED || mprotect(data += EMPTY, DATA, PROT_READ | PROT_WRITE)) return 2;
  struct test *tests = calloc(cases, sizeof *tests);
  static char line[8192], other_stack[1 << 18];
  if (code != far || !tests) return 2;
  for (size_t j = 0; j < blocks * BLOCK; j++) code[j] = 0xD4200000 | (j % BLOCK) << 5;
  for (size_t i = 0; i < cases; i++) {
    uint32_t *block = code + i * BLOCK;
    struct test *t = &tests[i];
    if (!fgets(line, sizeof line, stdin)) return 2;
    t->word = block[AT] = strtoul(strtok(line, " \n"), 0, 16);
    t->before.pc = (uint64_t)(block + AT);
    t->before.nzcv = number(t->before.pc);
    t->before.sp = number(t->before.pc);
    for (int j = 0; j < 31; j++) t->before.x[j] = number(t->before.pc);
    for (int j = 0; j < 32; j++) {
      char *digits = strtok(0, " \n"), high[17] = {0};
      memcpy(high, digits, 16);
      t->before.q[j] = (vector)strtoull(high, 0, 16) << 64 | strtoull(digits + 16, 0, 16);
    }
  }
#ifdef __APPLE__
  pthread_jit_write_protect_np(1);
  sys_icache_invalidate(code, size);
#else
  if (mprotect(code, size, PROT_READ | PROT_EXEC)) return 2;
  __builtin___clear_cache((char *)code, (char *)code + size);
#endif
  uint8_t *fresh = mmap(0, DATA, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
  if (fresh == MAP_FAILED) return 2;
  for (int i = 0; i < DATA; i++) fresh[i] = data[i] = (i - START) * 37 + 11;
  if (mprotect(fresh, DATA, PROT_READ)) return 2;
  stack_t stack = {.ss_sp = other_stack, .ss_size = sizeof other_stack};
  struct sigaction action = {.sa_sigaction = handle, .sa_flags = SA_SIGINFO | SA_ONSTACK};
  int signals[] = {SIGTRAP, SIGILL, SIGBUS, SIGSEGV, SIGALRM};
  if (sigaltstack(&stack, 0)) return 2;
  for (int i = 0; i < 5; i++) sigaction(signals[i], &action, 0);

  struct itimerval often = {{0, 20000}, {0, 20000}}; // ends a branch to itself, at the second signal
  setitimer(ITIMER_REAL, &often, 0);

  for (size_t i = 0; i < cases; i++) {
    now = &tests[i];
    __asm__ volatile("brk #1" ::: "memory");
    memcpy(now->bytes, data + START, WINDOW);
    memcpy(data + START, fresh + START, WINDOW);
    now->strayed = memcmp(data, fresh, DATA) != 0; // it wrote outside of the window
    if (now->strayed) memcpy(data, fresh, DATA);
  }
  memset(&often, 0, sizeof often);
  setitimer(ITIMER_REAL, &often, 0);
  for (size_t i = 0; i < cases; i++) {
    struct test *t = &tests[i];
    printf("%llx %llx", (unsigned long long)t->before.pc, (unsigned long long)((uint64_t)data + START));
    show(&t->before);
    printf(" %s %llx %llx", t->signal == SIGTRAP ? "trap" : t->signal == SIGILL ? "ill" : t->signal == SIGBUS ? "bus" : t->signal == SIGALRM ? "loop" : "segv",
           (unsigned long long)t->after.pc, (unsigned long long)t->after.nzcv);
    show(&t->after);
    for (int j = 0; j < 32; j++) printf(" %016llx%016llx", (unsigned long long)(t->after.q[j] >> 64), (unsigned long long)t->after.q[j]);
    printf(" ");
    for (int j = 0; j < WINDOW; j++) printf("%02x", t->bytes[j]);
    printf(" %d\n", t->strayed);
  }
}
