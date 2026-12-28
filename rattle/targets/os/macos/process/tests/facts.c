// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
//
// Tries on this Mac what `../src/Process.antt` promises of macOS: how an instruction or a signal ends the process, and
// what each of the runtime's own functions does. What it calls undefined isn't tried. Of what `../src/Loading.antt`
// assumes, it looks at two moments whether there is one thread, with the default floating-point mode.
#ifndef ON_GITHUBS_MACS
#error "this tests macOS itself with code from a port, so it runs only on GitHub's Macs, by the workflow macos.yml"
#endif
#include <errno.h>
#include <mach/mach.h>
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <unistd.h>

// From <os/os_sync_wait_on_address.h>, which older SDKs don't have.
int os_sync_wait_on_address(void *at, uint64_t value, size_t size, uint32_t flags);
int os_sync_wait_on_address_with_timeout(void *at, uint64_t value, size_t size, uint32_t flags, uint32_t clock, uint64_t ns);
int os_sync_wake_by_address_any(void *at, size_t size, uint32_t flags);
int os_sync_wake_by_address_all(void *at, size_t size, uint32_t flags);
ssize_t write_nocancel(int f, const void *bytes, size_t size) __asm("_write$NOCANCEL");

#define PAGE 16384ul
static int failures;

static void check(int ok, const char *what) {
    printf("%s %s\n", ok ? "ok  " : "FAIL", what);
    failures += !ok;
}

// How a child ends that does this: its signal, or 1000 and its exit code.
#define ENDS(...) ({ \
    fflush(stdout); \
    pid_t child = fork(); \
    if (child == 0) { __VA_ARGS__; _exit(0); } \
    int status = 0; \
    waitpid(child, &status, 0); \
    WIFSIGNALED(status) ? WTERMSIG(status) : 1000 + WEXITSTATUS(status); })

// How a child ends that runs `udf #0`, or 0 if it still runs after half a second.
static int ends_in_time(int unblocks) {
    fflush(stdout);
    pid_t child = fork();
    if (child == 0) {
        sigset_t traps = 0x618;
        if (unblocks && pthread_sigmask(SIG_UNBLOCK, &traps, 0) != 0) _exit(1);
        __asm__ volatile("udf #0");
    }
    int status = 0;
    for (int i = 0; i < 50; i++) {
        usleep(10000);
        if (waitpid(child, &status, WNOHANG) == child) return WIFSIGNALED(status) ? WTERMSIG(status) : 1000;
    }
    kill(child, SIGKILL);
    waitpid(child, &status, 0);
    return 0;
}

static unsigned char *map(size_t size) {
    return mmap(0, size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
}

static int are(const unsigned char *at, size_t size, int byte) {
    for (size_t i = 0; i < size; i++) if (at[i] != byte) return 0;
    return 1;
}

static int is_alone_in_default_mode(void) {
    thread_act_array_t threads;
    mach_msg_type_number_t count = 0;
    task_threads(mach_task_self(), &threads, &count);
    uint64_t mode;
    __asm__ volatile("mrs %0, fpcr" : "=r"(mode));
    return count == 1 && mode == 0;
}

int main(void) {
    check(is_alone_in_default_mode(), "one thread, and floating point as Arm's default has it");

    // Instructions
    check(ENDS(__asm__ volatile("udf #0")) == SIGILL, "`udf #0` ends in SIGILL");
    check(ENDS(__asm__ volatile("brk #1")) == SIGTRAP, "`brk #1` ends in SIGTRAP");

    // A blocked signal comes from whoever starts the process. `pthread_sigmask` lets it through again.
    sigset_t traps = 0x618, before;
    check(sigmask(SIGILL) + sigmask(SIGTRAP) + sigmask(SIGSEGV) + sigmask(SIGBUS) == (int)traps, "0x618 is the four signals of a trap");
    pthread_sigmask(SIG_BLOCK, &traps, &before);
    check(ends_in_time(0) == 0, "a trap hangs while its signal is blocked");
    check(ends_in_time(1) == SIGILL, "it ends the process once `pthread_sigmask` has unblocked it");
    pthread_sigmask(SIG_SETMASK, &before, 0);

    // Signals from outside, which `is_killed` allows at any time
    check(ENDS(sigset_t one = sigmask(SIGILL); pthread_sigmask(SIG_BLOCK, &one, 0); kill(getpid(), SIGILL);
               pthread_sigmask(SIG_UNBLOCK, &one, 0)) == SIGILL, "a signal that was sent while it was blocked ends it then");
    char path[] = "/tmp/facts.XXXXXX";
    int file = mkstemp(path);
    unlink(path);
    check(ENDS(struct rlimit none = {0, 0}; signal(SIGXFSZ, SIG_DFL); setrlimit(RLIMIT_FSIZE, &none); write(file, "x", 1)) == SIGXFSZ,
          "a write past the largest size of a file ends in SIGXFSZ");

    // Pages
    volatile unsigned char *pages = map(4 * PAGE);
    check((uintptr_t)pages % PAGE == 0 && (uintptr_t)pages >= PAGE, "`mmap` gives the start of a page, and not page zero");
    check((uintptr_t)pages + 4 * PAGE < 1ul << 47, "`mmap` stays below 2^47");
    check(are((unsigned char *)pages, 4 * PAGE, 0), "`mmap` gives zeros");
    unsigned char *odd = map(1);
    odd[PAGE - 1] = 1;
    check(are(odd, PAGE - 1, 0), "`mmap` of 1 byte gives a whole page");
    memset((void *)pages, 7, 4 * PAGE);
    check(mprotect((void *)(pages + PAGE), PAGE, PROT_NONE) == 0, "`mprotect` takes the rights of one page");
    check(are((unsigned char *)pages, PAGE, 7) && are((unsigned char *)pages + 2 * PAGE, 2 * PAGE, 7), "the others keep their bytes");
    check(ENDS(pages[0] = 1; pages[2 * PAGE] = 1) == 1000, "the others keep their rights");
    int ends[] = {ENDS((void)pages[PAGE]), ENDS(pages[2 * PAGE - 1] = 1), ENDS(((void (*)(void))(pages + 2 * PAGE))()),
                  ENDS(*(volatile unsigned char *)(uintptr_t)main = 1), ENDS((void)*(volatile unsigned char *)PAGE)};
    int is_fault = 1;
    for (int i = 0; i < 5; i++) is_fault &= ends[i] == SIGSEGV || ends[i] == SIGBUS;
    check(is_fault, "a read, a write and a jump that the page doesn't allow end in SIGSEGV or SIGBUS");
    check((int)munmap((void *)pages, 2 * PAGE) == 0, "`munmap` takes pages, also one without rights");
    int gone = ENDS((void)pages[0]);
    check(gone == SIGSEGV || gone == SIGBUS, "they are gone");
    check(are((unsigned char *)pages + 2 * PAGE, 2 * PAGE, 7), "the rest of the mapping stays");
    size_t sizes[] = {0, 1ul << 47, 1ul << 62, ~0ul - 20000, ~0ul - 16383, ~0ul - 4095, ~0ul};
    int refuses = 1;
    for (int i = 0; i < 7; i++) {
        errno = 0;
        refuses &= (uintptr_t)map(sizes[i]) == ~0ul && 0 < errno && errno < 4096;
    }
    check(refuses, "`mmap` refuses with -1, and an `errno` below 4096");
    errno = 0;
    int is_gone = mprotect((void *)pages, PAGE, PROT_NONE) == -1 && 0 < errno && errno < 4096;
    errno = 0;
    int is_odd = mprotect((void *)(pages + 2 * PAGE + 1), PAGE, PROT_NONE) == -1 && 0 < errno && errno < 4096;
    check(is_gone && is_odd, "`mprotect` refuses a page that is gone, and an address inside a page, with -1 and an `errno` that isn't 0");

    // Waiting
    uint32_t word = 5;
    os_sync_wait_on_address(&word, 6, 4, 0);
    check(word == 5, "a wait for another value returns, and changes nothing");
    os_sync_wait_on_address_with_timeout(&word, 5, 4, 0, 32 /* OS_CLOCK_MACH_ABSOLUTE_TIME */, 1000000);
    check(word == 5, "a wait with a limit returns, and changes nothing");
    os_sync_wake_by_address_any(&word, 4, 0);
    os_sync_wake_by_address_all(&word, 4, 0);
    check(word == 5, "a wake changes nothing");
    check(sched_yield() == 0, "`sched_yield` gives 0");

    // Ending, and pipes
    check(ENDS(_exit(300)) == 1000 + 300 % 256, "`_exit` gives the low 8 bits");
    int pipes[2];
    if (pipe(pipes)) return 2;
    close(pipes[0]);
    // Whoever starts a program may have it ignore the signal from the start, as GitHub's machines do.
    check(ENDS(signal(SIGPIPE, SIG_DFL); write(pipes[1], "x", 1)) == SIGPIPE, "a write to a closed pipe ends in SIGPIPE");
    check(ENDS(signal(SIGPIPE, SIG_IGN); _exit(write(pipes[1], "x", 1) == -1 && errno == EPIPE ? 3 : 4)) == 1003,
          "or fails with EPIPE, once that is ignored");
    if (pipe(pipes)) return 2;
    char got[8] = {0};
    check(write_nocancel(pipes[1], "text", 4) == 4 && read(pipes[0], got, 8) == 4 && !memcmp(got, "text", 5),
          "`write$NOCANCEL` writes");

    // The stack and the thread
    unsigned char room[32];
    memset(room, 0xa5, sizeof room);
    struct rlimit limit;
    getrlimit(RLIMIT_STACK, &limit);
    check(getrlimit(RLIMIT_STACK, (void *)(room + 8)) == 0 && are(room, 8, 0xa5) && are(room + 24, 8, 0xa5)
              && !memcmp(room + 8, &limit.rlim_cur, 8) && !memcmp(room + 16, &limit.rlim_max, 8),
          "`getrlimit` writes the soft limit, then the hard one, and nothing else");
    errno = 77;
    check(*__error() == 77, "`__error` leaves the number as it is");
    check(__error() == __error() && (uintptr_t)__error() % 4 == 0, "`__error` gives the same place, at a multiple of 4");
    uintptr_t top = (uintptr_t)pthread_get_stackaddr_np(pthread_self()), here = (uintptr_t)room;
    check(top % PAGE == 0 && here < top && top - pthread_get_stacksize_np(pthread_self()) < here, "the thread's stack is where pthread says");

    check(is_alone_in_default_mode(), "still one thread, and the same mode");

    printf("%d failed\n", failures);
    return failures != 0;
}
