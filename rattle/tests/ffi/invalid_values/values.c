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
