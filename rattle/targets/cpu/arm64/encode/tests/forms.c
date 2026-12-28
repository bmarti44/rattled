// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// Runs each form of a list on this processor, from the same states on x86-64 as on ARM64, and prints the states after it.
//
//   forms LIST                 all of them
//   forms LIST NAME RUN        only what the registers and the memory hold before one run
//
// A line of the list is NAME, SETUP and the form's bytes in hexadecimal, or `refused`, with tabs between them. SETUP has words:
//   gN:CLASS                   general register N takes the values of a class
//   vN:CLASS                   vector register N does
//   m:BASE:INDEX:SCALE:DISP:CLASS  memory does, and the base and the index get what leads there. `-` is no register
//   dense                      the last two of these meet in each pair. Otherwise they go on together
//   flags                      all flags are tried. Otherwise they change from run to run
//   div:KIND:PLACE             rdx:rax fits the divisor, which is in register PLACE or, for `m`, in memory
//   cas                        rax often has what the memory has
//   s:N                        N bytes at r15 are printed
//   -, nan:W, low:W            nothing here. The last two are for a script that compares
//
// Register n is Xn and Vn on ARM64. The flags are C, Z, S and O, and PF is always O, since ARM64 has one flag for both.
// The output has a line `>NAME SETUP` for each form, then one for each run, and then `<RUNS SKIPPED HASH`, whose hash is of all
// states before. A run's line has each register that SETUP names or that has changed, and the bytes of memory that have. What
// isn't there is as before. A run that x86-64 would end with a trap for its quotient is skipped.

#define _GNU_SOURCE
#include <setjmp.h>
#include <signal.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

typedef uint64_t u64;
typedef uint32_t u32;
typedef uint8_t u8;

// The code below knows where each of these lies.
struct state {
  u64 r[16];
  u64 v[32];
  u64 flags;      // 384
  u64 code;       // 392
  u64 saved;      // 400
  u64 others[6];  // 408: X23, X24, X25, X29, X30 and how far SP moved
};
_Static_assert(offsetof(struct state, others) == 408, "the code below knows this");

struct state now;
void enter(struct state *);
void leave(void);

#if defined(__x86_64__)
#define LOAD(n) "movups now+128+16*" #n "(%rip), %xmm" #n "\n"
#define KEEP(n) "movups %xmm" #n ", now+128+16*" #n "(%rip)\n"
#define EACH(F) F(0) F(1) F(2) F(3) F(4) F(5) F(6) F(7) F(8) F(9) F(10) F(11) F(12) F(13) F(14) F(15)
__asm__(
    ".text\n.globl enter\nenter:\n"
    "push %rbx\npush %rbp\npush %r12\npush %r13\npush %r14\npush %r15\n"
    "mov %rsp, now+400(%rip)\n"
    EACH(LOAD)
    "pushq now+384(%rip)\npopfq\n"
    "mov now+0(%rip), %rax\nmov now+8(%rip), %rcx\nmov now+16(%rip), %rdx\nmov now+24(%rip), %rbx\n"
    "mov now+40(%rip), %rbp\nmov now+48(%rip), %rsi\nmov now+56(%rip), %rdi\n"
    "mov now+64(%rip), %r8\nmov now+72(%rip), %r9\nmov now+80(%rip), %r10\nmov now+88(%rip), %r11\n"
    "mov now+96(%rip), %r12\nmov now+104(%rip), %r13\nmov now+112(%rip), %r14\nmov now+120(%rip), %r15\n"
    "mov now+32(%rip), %rsp\n"
    "jmp *now+392(%rip)\n"
    ".globl leave\nleave:\n"
    "mov %rax, now+0(%rip)\nmov %rcx, now+8(%rip)\nmov %rdx, now+16(%rip)\nmov %rbx, now+24(%rip)\n"
    "mov %rsp, now+32(%rip)\nmov %rbp, now+40(%rip)\nmov %rsi, now+48(%rip)\nmov %rdi, now+56(%rip)\n"
    "mov %r8, now+64(%rip)\nmov %r9, now+72(%rip)\nmov %r10, now+80(%rip)\nmov %r11, now+88(%rip)\n"
    "mov %r12, now+96(%rip)\nmov %r13, now+104(%rip)\nmov %r14, now+112(%rip)\nmov %r15, now+120(%rip)\n"
    "mov now+400(%rip), %rsp\n"
    "pushfq\npopq now+384(%rip)\ncld\n"
    EACH(KEEP)
    "vzeroupper\n"
    "pop %r15\npop %r14\npop %r13\npop %r12\npop %rbp\npop %rbx\nret\n");

static u64 to_processor(int f) {
  return 0x202 | (f & 1) | (f >> 3 & 1) << 2 | (f >> 1 & 1) << 6 | (f >> 2 & 1) << 7 | (f >> 3 & 1) << 11;
}

static int from_processor(u64 f) {
  return (f & 1) | (f >> 6 & 1) << 1 | (f >> 7 & 1) << 2 | (f >> 11 & 1) << 3;
}

// `jmp [rip]`, and the address after it.
static size_t way_back(u8 *at) {
  u64 to = (u64)leave;
  memcpy(at, "\xff\x25\0\0\0\0", 6);
  memcpy(at + 6, &to, 8);
  return 14;
}
#elif defined(__aarch64__)
__asm__(
    ".text\n.globl enter\nenter:\n"
    "stp x29, x30, [sp, #-176]!\n"
    "stp x19, x20, [sp, #16]\nstp x21, x22, [sp, #32]\nstp x23, x24, [sp, #48]\n"
    "stp x25, x26, [sp, #64]\nstp x27, x28, [sp, #80]\n"
    "stp d8, d9, [sp, #96]\nstp d10, d11, [sp, #112]\nstp d12, d13, [sp, #128]\nstp d14, d15, [sp, #144]\n"
    "mov x28, x0\nmov x9, sp\nstr x9, [x28, #400]\n"
    "ldp q0, q1, [x28, #128]\nldp q2, q3, [x28, #160]\nldp q4, q5, [x28, #192]\nldp q6, q7, [x28, #224]\n"
    "ldp q8, q9, [x28, #256]\nldp q10, q11, [x28, #288]\nldp q12, q13, [x28, #320]\nldp q14, q15, [x28, #352]\n"
    "ldr x9, [x28, #384]\nmsr nzcv, x9\nldr x26, [x28, #392]\nadr x27, leave\n"
    "ldp x23, x24, [x28, #408]\nldp x25, x29, [x28, #424]\nldr x30, [x28, #440]\n"
    "ldp x0, x1, [x28, #0]\nldp x2, x3, [x28, #16]\nldp x4, x5, [x28, #32]\nldp x6, x7, [x28, #48]\n"
    "ldp x8, x9, [x28, #64]\nldp x10, x11, [x28, #80]\nldp x12, x13, [x28, #96]\nldp x14, x15, [x28, #112]\n"
    "br x26\n"
    ".globl leave\nleave:\n"
    "stp x0, x1, [x28, #0]\nstp x2, x3, [x28, #16]\nstp x4, x5, [x28, #32]\nstp x6, x7, [x28, #48]\n"
    "stp x8, x9, [x28, #64]\nstp x10, x11, [x28, #80]\nstp x12, x13, [x28, #96]\nstp x14, x15, [x28, #112]\n"
    "mrs x9, nzcv\nstr x9, [x28, #384]\n"
    "stp x23, x24, [x28, #408]\nstp x25, x29, [x28, #424]\nstr x30, [x28, #440]\n"
    "ldr x9, [x28, #400]\nmov x10, sp\nsub x10, x10, x9\nstr x10, [x28, #448]\nmov sp, x9\n"
    "stp q0, q1, [x28, #128]\nstp q2, q3, [x28, #160]\nstp q4, q5, [x28, #192]\nstp q6, q7, [x28, #224]\n"
    "stp q8, q9, [x28, #256]\nstp q10, q11, [x28, #288]\nstp q12, q13, [x28, #320]\nstp q14, q15, [x28, #352]\n"
    "ldp d8, d9, [sp, #96]\nldp d10, d11, [sp, #112]\nldp d12, d13, [sp, #128]\nldp d14, d15, [sp, #144]\n"
    "ldp x19, x20, [sp, #16]\nldp x21, x22, [sp, #32]\nldp x23, x24, [sp, #48]\n"
    "ldp x25, x26, [sp, #64]\nldp x27, x28, [sp, #80]\n"
    "ldp x29, x30, [sp], #176\nret\n");

// C is the opposite of CF.
static u64 to_processor(int f) {
  return (u64)(f >> 2 & 1) << 31 | (u64)(f >> 1 & 1) << 30 | (u64)(~f & 1) << 29 | (u64)(f >> 3 & 1) << 28;
}

static int from_processor(u64 f) {
  return (~f >> 29 & 1) | (f >> 30 & 1) << 1 | (f >> 31 & 1) << 2 | (f >> 28 & 1) << 3;
}

// `br x27`.
static size_t way_back(u8 *at) {
  memcpy(at, "\x60\x03\x1f\xd6", 4);
  return 4;
}
#else
#error "this is for x86-64 and ARM64"
#endif

// ---- values

static const u64 INTS[] = {
    0, 1, ~0ull, 2, 5, 7, 8, 15, 16, 31, 32, 33, 63, 64, 65, 0x7f, 0x80, 0xff, 0x100, 0x17f, 0x7fff, 0x8000, 0xffff, 0x10000,
    0x18000, 0x7fffffff, 0x80000000, 0xffffffff, 0x100000000, 0x100000001, 0x180000000, 0x7fffffffffffffff, 0x8000000000000000,
    0x8000000000000001, 0xffffffff80000000, 0xffffffffffffff80, 0x0123456789abcdef, 0xfedcba9876543210, 0x00ff00ff0f0f3355,
    0xfffffffffffffffb,
};
static const u64 BYTES[] = {0, 1, 0xff, 0x7f, 0x80, 0x81, 2, 0xfe, 0x0f, 0x10, 0x55, 0xaa, 0x40, 0xc0, 7, 0x8f};
static const u64 WORDS[] = {
    0, 1, 0xffff, 0x7fff, 0x8000, 0x8001, 0xff, 0x100, 0x7f, 0x80, 0xff80, 0xff7f, 0x1234, 0xedcb, 2, 0x5555,
};
static const u64 DOUBLES[] = {
    0, 1, 0xffffffff, 0x7fffffff, 0x80000000, 0x80000001, 0xffff, 0x8000, 0x7fff, 0xffff8000, 0xffff7fff, 0x10000, 0x12345678,
    0xedcba987, 2, 0x01000001,
};
static const u64 QUADS[] = {
    0, 1, ~0ull, 0x7fffffffffffffff, 0x8000000000000000, 0x8000000000000001, 0xffffffff, 0x100000000, 0x7fffffff, 0x80000000,
    0xffffffff80000000, 0x0123456789abcdef, 0xfedcba9876543210, 2, 0x5555555555555555, 0x00000001ffffffff,
};
static const u64 COUNTS_32[] = {
    0, 1, 5, 15, 16, 30, 31, 32, 33, 63, 64, 127, 128, 255, 256, 0x80000000, 0xffffffff, 0x7fffffff,
};
static const u64 COUNTS_64[] = {
    0, 1, 5, 7, 8, 15, 16, 17, 31, 32, 33, 62, 63, 64, 65, 127, 128, 255, 256, 65536, 0x100000000, 0x100000001,
    0x8000000000000000, ~0ull,
};
// Zeros, infinities, a quiet NaN of each sign, denormals, halves, and the numbers around 2^31, 2^32 and 2^63.
static const u64 SINGLES[] = {
    0, 0x80000000, 0x3f800000, 0xbf800000, 0x7f800000, 0xff800000, 0x7fc00000, 0xffc12345, 0x00000001, 0x807fffff, 0x00800000,
    0x7f7fffff, 0xff7fffff, 0x3f000000, 0xbf000000, 0x3fc00000, 0x40200000, 0xc0200000, 0x3f7fffff, 0x3eaaaaab, 0x4effffff,
    0x4f000000, 0xcf000000, 0xcf000001, 0x4f800000, 0x5effffff, 0x5f000000, 0xdf000000, 0xdf000001, 0x4b000001, 0x42f6e979,
    0x501502f9,
};
static const u64 FLOATS[] = {
    0, 0x8000000000000000, 0x3ff0000000000000, 0xbff0000000000000, 0x7ff0000000000000, 0xfff0000000000000, 0x7ff8000000000000,
    0xfff8000012345678, 1, 0x800fffffffffffff, 0x0010000000000000, 0x7fefffffffffffff, 0xffefffffffffffff, 0x3fe0000000000000,
    0xbfe0000000000000, 0x3ff8000000000000, 0x4004000000000000, 0xc004000000000000, 0x3fefffffffffffff, 0x3fd5555555555555,
    0x41dfffffffc00000, 0x41dfffffffe00000, 0x41e0000000000000, 0xc1e0000000000000, 0xc1e00000001fffff, 0xc1e0000000200000,
    0x41f0000000000000, 0x43dfffffffffffff, 0x43e0000000000000, 0xc3e0000000000000, 0xc3e0000000000001, 0x47f0000000000000,
    0x36a0000000000000, 0x3690000000000001, 0x47efffffefffffff, 0x4330000000000001,
};
static const u64 INDEXES[] = {0, 1, ~0ull, 5, (u64)-7, 64, (u64)-300, 2};

// A class has values of `size` bytes. One alone lies in the low bytes with others above it, or each lane has the next.
struct class {
  const char *name;
  const u64 *values;
  int count, size, alone;
};
#define OF(list) list, sizeof list / sizeof *list
static const struct class CLASSES[] = {
    {"i", OF(INTS), 8, 1},    {"f32", OF(SINGLES), 4, 1},  {"f64", OF(FLOATS), 8, 1},   {"ps", OF(SINGLES), 4, 0},
    {"pd", OF(FLOATS), 8, 0}, {"b", OF(BYTES), 1, 0},      {"w", OF(WORDS), 2, 0},      {"d", OF(DOUBLES), 4, 0},
    {"q", OF(QUADS), 8, 0},   {"cd", OF(COUNTS_32), 4, 0}, {"cq", OF(COUNTS_64), 8, 0},
};

struct input {
  char kind;
  int reg, base, index;
  long long scale, disp;
  const struct class *class;
};

struct form {
  char *name, *setup, *code;
  struct input inputs[8];
  int count, dense, flags, cas, read;
  char divides[4];
  int divisor;  // a register, or -1 for memory
};

static void fail(const char *why, const char *what) {
  fprintf(stderr, "error: %s: %s\n", why, what);
  exit(2);
}

static const struct class *class_of(const char *name) {
  for (size_t k = 0; k < sizeof CLASSES / sizeof *CLASSES; k++)
    if (!strcmp(CLASSES[k].name, name)) return &CLASSES[k];
  fail("no such class", name);
  return NULL;
}

static struct form parse(char *line) {
  struct form form = {0};
  form.name = strtok(line, "\t");
  form.setup = strtok(NULL, "\t");
  form.code = strtok(NULL, "\t\n");
  if (!form.code) fail("a line without three parts", form.name ? form.name : "");
  char copy[512], *rest = copy, *word;
  if (strlen(form.setup) >= sizeof copy) fail("too long", form.setup);
  strcpy(copy, form.setup);
  while ((word = strsep(&rest, " "))) {
    if (form.count == 8) fail("too many inputs", form.setup);
    struct input *it = &form.inputs[form.count];
    char class[8], base[4], index[4];
    if (!strcmp(word, "dense")) form.dense = 1;
    else if (!strcmp(word, "flags")) form.flags = 1;
    else if (!strcmp(word, "cas")) form.cas = 1;
    else if (!strcmp(word, "-") || !strncmp(word, "nan:", 4) || !strncmp(word, "low:", 4)) continue;
    else if (sscanf(word, "s:%d", &form.read) == 1) continue;
    else if (sscanf(word, "div:%3[^:]:%3s", form.divides, base) == 2) form.divisor = *base == 'm' ? -1 : atoi(base);
    else if (sscanf(word, "m:%3[^:]:%3[^:]:%lld:%lld:%7s", base, index, &it->scale, &it->disp, class) == 5) {
      it->kind = 'm';
      it->base = *base == '-' ? -1 : atoi(base);
      it->index = *index == '-' ? -1 : atoi(index);
      it->class = class_of(class);
      form.count++;
    } else if (sscanf(word, "%c%d:%7s", &it->kind, &it->reg, class) == 3 && strchr("gv", it->kind) && it->reg < 16) {
      it->class = class_of(class);
      form.count++;
    } else fail("no such word", word);
  }
  if (form.dense && form.count < 2) fail("nothing to pair", form.setup);
  if (form.read > 64) fail("too much to read", form.setup);
  return form;
}

static u64 junk(u64 x) {
  x += 0x9e3779b97f4a7c15;
  x = (x ^ x >> 30) * 0xbf58476d1ce4e5b9;
  x = (x ^ x >> 27) * 0x94d049bb133111eb;
  return x ^ x >> 31;
}

static void fill(u8 *to, const struct class *class, int at, u64 seed) {
  u64 other[2] = {junk(seed), junk(seed + 1)};
  memcpy(to, other, 16);
  for (int lane = 0; lane < (class->alone ? 1 : 16 / class->size); lane++) {
    u64 value = class->values[(at + lane) % class->count];
    memcpy(to + lane * class->size, &value, class->size);
  }
}

// ---- running

#define DATA 0x700000000ull
#define PAGE 4096
#define PLACE (DATA + PAGE + PAGE / 2)
#define READ (DATA + 3 * PAGE)
#define CANARY 0x6b6565704b454550ull

static u8 clean[PAGE], expected[PAGE];
static u8 *const page = (u8 *)(DATA + PAGE), *const reads = (u8 *)READ;
static sigjmp_buf back;
static volatile sig_atomic_t is_running, came;

static void on_signal(int number) {
  if (!is_running) {
    if (number == SIGALRM) {
      alarm(1);
      return;
    }
    signal(number, SIG_DFL);
    raise(number);
    return;
  }
  is_running = 0;
  came = number;
  siglongjmp(back, 1);
}

static int runs_of(const struct form *form) {
  int most = 24, n = form->count;
  for (int k = 0; k < n; k++)
    if (form->inputs[k].class->count > most) most = form->inputs[k].class->count;
  if (form->dense) return form->inputs[n - 2].class->count * form->inputs[n - 1].class->count * (form->flags ? 2 : 1);
  return form->flags && most < 48 ? 48 : most;
}

// Sets the state before a run, and gives the place in memory, or 0 if the run is skipped.
static u64 prepare(const struct form *form, int run, int *flags) {
  static const int STEPS[] = {1, 3, 7, 11, 13, 17, 19, 23};
  int k = run, n = form->count;
  *flags = (run * 5 + 3) % 16;
  if (form->flags && form->dense) {
    k = run / 2;
    *flags = (k * 6 & 14) | (run & 1);
  } else if (form->flags) {
    *flags = run % 16;
    k = run + run / 16;
  }
  for (int r = 0; r < 16; r++) now.r[r] = junk(run * 64 + r);
  for (int v = 0; v < 32; v++) now.v[v] = junk(run * 64 + 16 + v);
  memcpy(expected, clean, PAGE);
  u64 place = PLACE;
  u8 content[16] = {0};

  // What leads to memory comes last, since such a register may be an operand too.
  for (int pass = 0; pass < 2; pass++) {
    for (int j = 0; j < n; j++) {
      const struct input *it = &form->inputs[j];
      if ((it->kind == 'm') != pass) continue;
      int at = k * STEPS[j] + 5 * j;
      if (form->dense && j == n - 1) at = k % it->class->count;
      if (form->dense && j == n - 2) at = k / form->inputs[n - 1].class->count;
      u8 bytes[16];
      fill(bytes, it->class, at, run * 64 + 48 + 2 * j);
      if (it->kind == 'g') memcpy(&now.r[it->reg], bytes, 8);
      if (it->kind == 'v') memcpy(&now.v[2 * it->reg], bytes, 16);
      if (it->kind != 'm') continue;
      memcpy(content, bytes, 16);
      u64 start = PLACE - (u64)it->disp, index = INDEXES[run % 8];
      if (it->index < 0) {
        now.r[it->base] = start;
      } else if (it->base < 0) {
        now.r[it->index] = start / it->scale;
        place = now.r[it->index] * it->scale + it->disp;
      } else if (it->base == it->index) {
        now.r[it->base] = start / (it->scale + 1);
        place = now.r[it->base] * (it->scale + 1) + it->disp;
      } else {
        now.r[it->index] = index;
        now.r[it->base] = start - index * it->scale;
      }
      memcpy(expected + (place - DATA - PAGE), content, 16);
    }
  }
  if (form->cas && run % 2) {
    u64 same;
    memcpy(&same, content, 8);
    now.r[0] = run % 4 == 1 ? same : same ^ 0x123400000000;
  }
  if (form->read) now.r[15] = READ;
  if (!*form->divides) return place;

  u64 by = 0, high = now.r[2] & ~0xffffffffull;
  int is_wide = !strcmp(form->divides + 1, "64");
  if (*form->divides == 'i') {
    // As after `cdq`, which is the only way that ARM64's words are right for.
    now.r[2] = is_wide ? (u64)((int64_t)now.r[0] >> 63) : high | (u32)((int32_t)now.r[0] >> 31);
  }
  if (form->divisor < 0) memcpy(&by, content, 8);
  else by = now.r[form->divisor];
  if (*form->divides == 'i') {
    int64_t a = is_wide ? (int64_t)now.r[0] : (int32_t)now.r[0], b = is_wide ? (int64_t)by : (int32_t)by;
    return b == 0 || (b == -1 && a == (is_wide ? INT64_MIN : INT32_MIN)) ? 0 : place;
  }
  if (!is_wide) by = (u32)by;
  if (by == 0 || form->divisor == 2) return 0;
  now.r[2] = is_wide ? now.r[2] % by : high | (u32)now.r[2] % by;
  return place;
}

static u64 hash_of(u64 hash, const void *bytes, size_t count) {
  for (size_t k = 0; k + 8 <= count; k += 8) {
    u64 word;
    memcpy(&word, (const u8 *)bytes + k, 8);
    hash = (hash ^ word) * 0x100000001b3;
    hash ^= hash >> 29;
  }
  return hash;
}

static void put_r(int r) { printf(" r%d=%016llx", r, (unsigned long long)now.r[r]); }

static void put_v(int v) {
  printf(" v%d=%016llx:%016llx", v, (unsigned long long)now.v[2 * v + 1], (unsigned long long)now.v[2 * v]);
}

static void show(const struct form *form, u64 place, int flags) {
  if (!place) {
    printf(" skipped\n");
    return;
  }
  for (int r = 0; r < 16; r++) put_r(r);
  for (int v = 0; v < 16; v++) put_v(v);
  printf(" at=%llx m=", (unsigned long long)place);
  for (int k = 0; k < 16; k++) printf("%02x", expected[place - DATA - PAGE + k]);
  printf(" CZSO=%d%d%d%d\n", flags & 1, flags >> 1 & 1, flags >> 2 & 1, flags >> 3 & 1);
}

static void run_form(const struct form *form, u8 *code) {
  size_t length = 0;
  for (const char *at = form->code; at[0] && at[1]; at += 2) {
    unsigned byte;
    if (sscanf(at, "%2x", &byte) != 1 || length > PAGE - 64) fail("no code", form->name);
    code[length++] = byte;
  }
  length += way_back(code + length);
  __builtin___clear_cache((char *)code, (char *)code + length);

  unsigned named_r = 0, named_v = 0;
  for (int k = 0; k < form->count; k++) {
    if (form->inputs[k].kind == 'g') named_r |= 1u << form->inputs[k].reg;
    if (form->inputs[k].kind == 'v') named_v |= 1u << form->inputs[k].reg;
  }
  // These outlive a jump out of the handler.
  static struct state before;
  static volatile int run, done, skipped;
  static u64 place, hash;
  int runs = runs_of(form);
  done = skipped = 0;
  hash = 0xcbf29ce484222325;
  alarm(20);
  for (run = 0; run < runs; run++) {
    int flags;
    place = prepare(form, run, &flags);
    if (!place) {
      skipped++;
      continue;
    }
    done++;
    memcpy(page, expected, PAGE);
    memset(reads, 0xee, 64);
    hash = hash_of(hash, now.r, sizeof now.r);
    hash = hash_of(hash, now.v, sizeof now.v);
    hash = hash_of(hash, expected, PAGE);
    hash = hash_of(hash, &(u64){flags}, 8);
    now.flags = to_processor(flags);
    now.code = (u64)code;
    for (int k = 0; k < 5; k++) now.others[k] = CANARY + k;
    now.others[5] = 0;
    before = now;

    printf("%d\t", run);
    if (sigsetjmp(back, 0) == 0) {
      is_running = 1;
      enter(&now);
      is_running = 0;
    } else {
      printf(" signal=%d\tf=?\n", (int)came);
      if (came == SIGALRM) break;
      continue;
    }
    for (int r = 0; r < 16; r++)
      if (now.r[r] != before.r[r] || named_r >> r & 1) put_r(r);
    for (int v = 0; v < 16; v++)
      if (memcmp(&now.v[2 * v], &before.v[2 * v], 16) || named_v >> v & 1) put_v(v);
    for (int k = 0; k < 6; k++)
      if (now.others[k] != before.others[k]) printf(" kept%d=%016llx", k, (unsigned long long)now.others[k]);
    if (memcmp(page, expected, PAGE)) {
      int first = 0, last = PAGE - 1;
      while (page[first] == expected[first]) first++;
      while (page[last] == expected[last]) last--;
      printf(" m%+d=", first - (int)(place - DATA - PAGE));
      for (int k = first; k <= last; k++) printf("%02x", page[k]);
    }
    if (form->read) {
      printf(" s=");
      for (int k = 0; k < form->read; k++) putchar(reads[k] < 2 ? '0' + reads[k] : '?');
    }
    printf("\tf=%x\n", from_processor(now.flags));
  }
  alarm(0);
  printf("<%d %d %016llx\n", done, skipped, (unsigned long long)hash);
}

int main(int count, char **words) {
  if (count != 2 && count != 4) fail("usage", "forms LIST [NAME RUN]");
  FILE *list = fopen(words[1], "r");
  if (!list) fail("can't read", words[1]);
  void *data = mmap((void *)DATA, 5 * PAGE, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0);
  if (data != (void *)DATA) fail("no memory", "the address that both processors take");
  u8 *code = mmap(NULL, PAGE, PROT_READ | PROT_WRITE | PROT_EXEC, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
  if (code == MAP_FAILED) fail("no memory", "code");
  for (int k = 0; k < PAGE; k++) clean[k] = junk(k);

  static u8 stack[65536];
  sigaltstack(&(stack_t){.ss_sp = stack, .ss_size = sizeof stack}, NULL);
  struct sigaction action = {.sa_handler = on_signal, .sa_flags = SA_ONSTACK | SA_NODEFER};
  int signals[] = {SIGILL, SIGSEGV, SIGBUS, SIGFPE, SIGTRAP, SIGALRM};
  for (int k = 0; k < 6; k++) sigaction(signals[k], &action, NULL);

  static char line[8192];
  while (fgets(line, sizeof line, list)) {
    struct form form = parse(line);
    if (count == 4) {
      if (strcmp(form.name, words[2])) continue;
      int flags;
      u64 place = prepare(&form, atoi(words[3]), &flags);
      show(&form, place, flags);
      return 0;
    }
    int is_refused = !strcmp(form.code, "refused");
    printf(">%s\t%s%s\n", form.name, form.setup, is_refused ? "\trefused" : "");
    if (!is_refused) run_form(&form, code);
  }
  if (count == 4) fail("no such form", words[2]);
  if (fflush(stdout) || ferror(stdout)) fail("can't write", "the output");
  return 0;
}
