// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// Gives any bits where the program's declarations promise an enum or a `bool`.

#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

typedef struct { uint8_t bytes[40]; } Large;

typedef struct { uint64_t low, high; } Pair;

uint64_t same(uint64_t bits) { return bits; }

Pair same_pair(uint64_t low, uint64_t high) { return (Pair){low, high}; }

Large filled(uint8_t byte, int32_t index, uint8_t other) {
  Large result;
  memset(result.bytes, byte, 40);
  result.bytes[index] = other;
  return result;
}

typedef uint64_t Function(uint64_t);

Function *find_same(void) { return same; }

void pass(void (*to)(uint64_t), uint64_t bits) { to(bits); }

void pass_seventh(void (*to)(int, int, int, int, int, int, uint64_t), uint64_t bits) { to(1, 2, 3, 4, 5, 6, bits); }

void pass_pair(void (*to)(uint64_t, uint64_t), uint64_t first, uint64_t second) { to(first, second); }

void pass_split(void (*to)(int, int, int, int, int, uint64_t, uint64_t), uint64_t first, uint64_t second) {
  to(1, 2, 3, 4, 5, first, second);
}

void pass_on_stack(void (*to)(int, int, int, int, int, int, uint64_t, uint64_t), uint64_t first, uint64_t second) {
  to(1, 2, 3, 4, 5, 6, first, second);
}

// ARM64 has the address in x7 and the length on the stack, and `x8` in its register for a large result's address.
void pass_after_seven(void (*to)(int, int, int, int, int, int, int, uint64_t, uint64_t), uint64_t first, uint64_t second,
                      uint64_t x8) {
#ifdef __aarch64__
  register uint64_t r0 __asm__("x0") = 1;
  register uint64_t r1 __asm__("x1") = 2;
  register uint64_t r2 __asm__("x2") = 3;
  register uint64_t r3 __asm__("x3") = 4;
  register uint64_t r4 __asm__("x4") = 5;
  register uint64_t r5 __asm__("x5") = 6;
  register uint64_t r6 __asm__("x6") = 7;
  register uint64_t r7 __asm__("x7") = first;
  register uint64_t r8 __asm__("x8") = x8;
  register uint64_t r9 __asm__("x9") = second;
  register uint64_t r10 __asm__("x10") = (uint64_t)to;
  __asm__ volatile("str x9, [sp, #-16]!\n blr x10\n add sp, sp, #16"
                   : "+r"(r0), "+r"(r1), "+r"(r2), "+r"(r3), "+r"(r4), "+r"(r5), "+r"(r6), "+r"(r7), "+r"(r8), "+r"(r9),
                     "+r"(r10)
                   :
                   : "x11", "x12", "x13", "x14", "x15", "x16", "x17", "x18", "x30", "v0", "v1", "v2", "v3", "v4", "v5",
                     "v6", "v7", "v16", "v17", "v18", "v19", "v20", "v21", "v22", "v23", "v24", "v25", "v26", "v27", "v28",
                     "v29", "v30", "v31", "cc", "memory");
#else
  (void)x8;
  to(1, 2, 3, 4, 5, 6, 7, first, second);
#endif
}

void pass_after_eight(void (*to)(int, int, int, int, int, int, int, int, uint64_t, uint64_t), uint64_t first,
                      uint64_t second) {
  to(1, 2, 3, 4, 5, 6, 7, 8, first, second);
}

void pass_large(void (*to)(Large), uint8_t byte, int32_t index, uint8_t other) { to(filled(byte, index, other)); }

// Whether this ends the process by SIGILL, after a message with this text.
_Bool is_refused(void (*attempt)(void), const char *text) {
  int ends[2];
  if (pipe(ends) != 0) return 0;

  pid_t child = fork();
  if (child == 0) {
    dup2(ends[1], 2);
    attempt();
    _exit(0);
  }
  close(ends[1]);

  char message[512] = {0};
  size_t size = 0;
  ssize_t count;
  while (size < sizeof message - 1 && (count = read(ends[0], message + size, sizeof message - 1 - size)) > 0) size += count;
  close(ends[0]);

  int status;
  if (waitpid(child, &status, 0) != child) return 0;
  if (WIFSIGNALED(status) && WTERMSIG(status) == SIGILL && strstr(message, text) != 0) return 1;
  fprintf(stderr, "expected `%s`, but got status %d and `%s`\n", text, status, message);
  return 0;
}
