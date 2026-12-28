// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// Shows on an ARM64 processor that an access that isn't aligned doesn't happen as a whole, as `is_whole` of src/Order.antt has
// it. `herd7` takes any access as whole, so order.py can't show that.
//
//   cc -O2 -pthread tear.c -o tear && ./tear        exits with 0 if it saw a store and a load in halves
//
// An Apple M1 reads either half first, and a Neoverse N2 only the low one. Arm's manual promises no order.
//
// The 8 bytes lie across two cache lines. Each half counts up.
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>

static _Alignas(64) unsigned char lines[128];
static uint32_t *const low = (uint32_t *)(lines + 60), *const high = (uint32_t *)(lines + 64);
static atomic_int writer_does, is_over;
enum { ROUNDS = 40000000 };

static void *writer(void *none) {
  for (uint64_t i = 1; !atomic_load(&is_over); i++) {
    uint64_t both = (i & 0xFFFFFFFF) * 0x100000001;
    switch (atomic_load(&writer_does)) {
      case 0: __asm__ volatile("str %x0, [%1]" : : "r"(both), "r"(low) : "memory"); break;
      case 1: __asm__ volatile("str %w0, [%1]\n dmb ish\n str %w0, [%2]" : : "r"(both), "r"(low), "r"(high) : "memory"); break;
      case 2: __asm__ volatile("str %w0, [%2]\n dmb ish\n str %w0, [%1]" : : "r"(both), "r"(low), "r"(high) : "memory"); break;
    }
  }
  return none;
}

// Whether the first number is ahead of the second one.
static int is_ahead(uint32_t a, uint32_t b) { return (int32_t)(a - b) > 0; }

int main(void) {
  pthread_t thread;
  pthread_create(&thread, 0, writer, 0);
  static const char *const shows[] = {
      "a store: others see its high half first",
      "a load: it reads its low half first",
      "a load: it reads its high half first",
  };
  int has_seen[3];
  for (int kind = 0; kind < 3; kind++) {
    atomic_store(&writer_does, kind);
    // Until the writer has gone over to this kind.
    for (volatile int i = 0; i < 10000000; i++) {}
    long seen = 0;
    for (long i = 0; i < ROUNDS; i++) {
      uint64_t a, b;
      if (kind == 0) {
        // The high half first. If the store were whole, the low one, read later, couldn't be behind.
        __asm__ volatile("ldr %w0, [%2]\n dmb ishld\n ldr %w1, [%3]" : "=&r"(a), "=&r"(b) : "r"(high), "r"(low) : "memory");
        seen += is_ahead(a, b);
      } else {
        // The writer has one half always at least as far as the other. A whole load can't see it behind.
        __asm__ volatile("ldr %x0, [%1]\n dmb ishld" : "=&r"(a) : "r"(low) : "memory");
        uint32_t l = a, h = a >> 32;
        seen += kind == 1 ? is_ahead(h, l) : is_ahead(l, h);
      }
    }
    printf("%-42s %ld times of %d\n", shows[kind], seen, ROUNDS);
    has_seen[kind] = seen != 0;
  }
  atomic_store(&is_over, 1);
  pthread_join(thread, 0);
  return !(has_seen[0] && (has_seen[1] || has_seen[2]));
}
