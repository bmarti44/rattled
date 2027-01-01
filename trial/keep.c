/* By the Rattled project. SPDX-License-Identifier: Apache-2.0
   A library that DYLD_INSERT_LIBRARIES loads into the step. If the step crashes, it writes the registers of all threads, with the
   vector registers, and all memory that the process may have written to the file KEEP_AT. Then the process ends by the same signal.
   The file: lines of text up to one that says "memory", then for each region a line "START SIZE KEPT" in hexadecimal and KEPT bytes,
   and at last a line that begins with "address" and one that says "end".

   The crashed thread never goes on. Its instruction may run again only if it can't succeed: a breakpoint, or an access to an address that
   nobody can use. macOS's own report is exact then.
   But this library asks the system for memory too, which may have put that where the crashed thread had looked for memory given back. The
   instruction would succeed, and the program would hang, since all other threads are suspended, or even end well. So in that
   case, and in any other, the signal is sent once more. With KEEP_PLANT this takes the address itself, to test that.

   The other threads are suspended while this writes, and any of them may hold a lock. So it takes none: it calls only the system, and
   lists the files in memory before the program starts. */
#include <fcntl.h>
#include <mach-o/dyld.h>
#include <mach/mach.h>
#include <mach/mach_vm.h>
#include <pthread.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/ucontext.h>
#include <unistd.h>

static const int SIGNALS[] = {SIGSEGV, SIGBUS, SIGILL, SIGTRAP, SIGABRT};
static char at[1024], images[1 << 20];
static size_t images_length;
static int is_planted;
static atomic_int has_begun;

static void put(int file, const char *bytes, size_t count) {
    for (ssize_t wrote; count; bytes += wrote, count -= wrote)
        if ((wrote = write(file, bytes, count)) <= 0) return;
}
static void text(int file, const char *words) { put(file, words, strlen(words)); }
static void hex(int file, unsigned long long number, int least) {
    char digits[16];
    int first = 16;
    do digits[--first] = "0123456789abcdef"[number & 15]; while ((number >>= 4) || first > 16 - least);
    put(file, digits + first, 16 - first);
}
static void named(int file, const char *name, unsigned long long number) { text(file, name); hex(file, number, 1); }

static void show(int file, const char *name, const arm_thread_state64_t *of) {
    static const char *const NAMES[] = {" x0 ", " x1 ", " x2 ", " x3 ", " x4 ", " x5 ", " x6 ", " x7 ", " x8 ", " x9 ", " x10 ", " x11 ",
        " x12 ", " x13 ", " x14 ", " x15 ", " x16 ", " x17 ", " x18 ", " x19 ", " x20 ", " x21 ", " x22 ", " x23 ", " x24 ", " x25 ",
        " x26 ", " x27 ", " x28 "};
    text(file, name);
    named(file, " pc ", of->__pc); named(file, " lr ", of->__lr); named(file, " sp ", of->__sp); named(file, " fp ", of->__fp);
    named(file, " cpsr ", of->__cpsr);
    for (int index = 0; index < 29; index++) named(file, NAMES[index], of->__x[index]);
    text(file, "\n");
}

/* Each vector register as 32 digits, the upper half first. */
static void show_vectors(int file, const char *name, const arm_neon_state64_t *of) {
    text(file, name);
    named(file, "-vectors fpsr ", of->__fpsr); named(file, " fpcr ", of->__fpcr);
    for (int index = 0; index < 32; index++) {
        char called[] = {' ', 'v', '0' + index / 10, '0' + index % 10, ' ', 0};
        if (index < 10) called[2] = called[3], called[3] = ' ', called[4] = 0;
        text(file, called);
        hex(file, (unsigned long long)(of->__v[index] >> 64), 16); hex(file, (unsigned long long)of->__v[index], 16);
    }
    text(file, "\n");
}

/* Whether nobody could use this address, since it isn't mapped or has no rights. The processor ignores the highest byte. */
static int is_dead(mach_vm_address_t address) {
    address &= (1ull << 56) - 1;
    mach_vm_address_t start = address;
    mach_vm_size_t size = 0;
    vm_region_basic_info_data_64_t of;
    mach_msg_type_number_t length = VM_REGION_BASIC_INFO_COUNT_64;
    mach_port_t name;
    if (mach_vm_region(mach_task_self(), &start, &size, VM_REGION_BASIC_INFO_64, (vm_region_info_t)&of, &length, &name)) return 1;
    return address < start || of.protection == VM_PROT_NONE;
}

static void keep(int number, siginfo_t *info, void *context) {
    if (atomic_exchange(&has_begun, 1)) for (;;) pause(); /* another thread's crash is being kept, and ends the process */
    int file = open(at, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    const ucontext_t *was = context;
    mach_vm_address_t address = (mach_vm_address_t)info->si_addr;
    named(file, "signal ", number); named(file, " code ", info->si_code); named(file, " address ", address);
    named(file, " esr ", was->uc_mcontext->__es.__esr); named(file, " far ", was->uc_mcontext->__es.__far); text(file, "\n");
    show(file, "crashed", &was->uc_mcontext->__ss);
    show_vectors(file, "crashed", &was->uc_mcontext->__ns);
    mach_port_t me = pthread_mach_thread_np(pthread_self());
    thread_act_array_t threads;
    mach_msg_type_number_t count = 0;
    if (task_threads(mach_task_self(), &threads, &count)) count = 0;
    for (unsigned index = 0; index < count; index++)
        if (threads[index] != me) thread_suspend(threads[index]);
    for (unsigned index = 0; index < count; index++) {
        arm_thread_state64_t state;
        mach_msg_type_number_t size = ARM_THREAD_STATE64_COUNT;
        if (threads[index] == me || thread_get_state(threads[index], ARM_THREAD_STATE64, (thread_state_t)&state, &size)) continue;
        show(file, "other", &state);
        arm_neon_state64_t vectors;
        size = ARM_NEON_STATE64_COUNT;
        if (thread_get_state(threads[index], ARM_NEON_STATE64, (thread_state_t)&vectors, &size)) text(file, "other-vectors unknown\n");
        else show_vectors(file, "other", &vectors);
    }
    put(file, images, images_length);
    text(file, "memory\n");
    mach_vm_address_t start = 0;
    mach_vm_size_t size = 0;
    for (;; start += size) {
        vm_region_extended_info_data_t of;
        mach_msg_type_number_t length = VM_REGION_EXTENDED_INFO_COUNT;
        mach_port_t name;
        if (mach_vm_region(mach_task_self(), &start, &size, VM_REGION_EXTENDED_INFO, (vm_region_info_t)&of, &length, &name)) break;
        /* Pages that nothing wrote are in no other place than a file that we have, or are zeros. */
        int is_kept = (of.protection & VM_PROT_READ) && (of.pages_dirtied || of.pages_swapped_out) && of.share_mode != SM_EMPTY;
        hex(file, start, 1); named(file, " ", size); named(file, " ", is_kept ? size : 0);
        named(file, " protection ", of.protection); named(file, " dirty ", of.pages_dirtied);
        named(file, " swapped ", of.pages_swapped_out); text(file, "\n");
        for (mach_vm_size_t done = 0; is_kept && done < size;) {
            size_t part = size - done < (1 << 20) ? size - done : 1 << 20;
            ssize_t wrote = write(file, (const char *)start + done, part);
            if (wrote <= 0) wrote = lseek(file, part, SEEK_CUR) < 0 ? 0 : (ssize_t)part; /* it can't be read */
            if (!wrote) break;
            done += wrote;
        }
    }
    const mach_vm_address_t page = getpagesize();
    if (is_planted) mmap((void *)(address & -page), page, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON | MAP_FIXED, -1, 0);
    text(file, is_dead(address) ? "address still dead\n" : "address in use\n");
    text(file, "end\n");
    close(file);
    /* Nothing below here asks for memory, and no other thread runs. */
    const unsigned class = was->uc_mcontext->__es.__esr >> 26; /* what stopped the thread last: nothing of these if the signal was sent */
    int is_access = (number == SIGSEGV || number == SIGBUS) && (class == 0x20 || class == 0x24) && was->uc_mcontext->__es.__far == address;
    int runs_again = (is_access && address && info->si_code && is_dead(address)) || (number == SIGTRAP && class == 0x3c);
    signal(number, SIG_DFL);
    /* A signal waits until this function has returned, and comes before the thread's next instruction. */
    if (!runs_again && pthread_kill(pthread_self(), number)) kill(getpid(), SIGKILL);
}

/* An inserted library is the first image. AnTT takes its identity from the first, and would trust no file of its own any more. So the
   program is told to be the first, as it is without this library. */
static const struct mach_header *header_of(uint32_t index) {
    for (uint32_t other = 0; index == 0 && other < _dyld_image_count(); other++)
        if (_dyld_get_image_header(other)->filetype == MH_EXECUTE) return _dyld_get_image_header(other);
    return _dyld_get_image_header(index);
}
__attribute__((used, section("__DATA,__interpose"))) static const struct { const void *new, *old; } INSTEAD[] = {
    {(const void *)header_of, (const void *)_dyld_get_image_header}};

__attribute__((constructor)) static void start(void) {
    const char *asked = getenv("KEEP_AT");
    if (!asked || snprintf(at, sizeof at, "%s", asked) >= (int)sizeof at) return;
    is_planted = getenv("KEEP_PLANT") != 0;
    unsetenv("DYLD_INSERT_LIBRARIES"); /* not for a process that this one starts */
    for (unsigned index = 0; index < _dyld_image_count(); index++) {
        int length = snprintf(images + images_length, sizeof images - images_length, "image %llx %s\n",
                              (unsigned long long)_dyld_get_image_header(index), _dyld_get_image_name(index));
        if (length < 0 || images_length + length >= sizeof images) break;
        images_length += length;
    }
    struct sigaction action = {.sa_flags = SA_SIGINFO, .sa_sigaction = keep};
    sigfillset(&action.sa_mask);
    for (unsigned index = 0; index < sizeof SIGNALS / sizeof *SIGNALS; index++) sigaction(SIGNALS[index], &action, 0);
}
