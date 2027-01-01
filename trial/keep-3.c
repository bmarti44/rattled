/* By the Rattled project. SPDX-License-Identifier: Apache-2.0
   A library that DYLD_INSERT_LIBRARIES loads into the step. If the step crashes, it writes the registers of all threads, with the
   vector registers, and all memory that the process may have written to the file KEEP_AT, and then lets the crash go on as it would have.
   The file: lines of text up to one that says "memory", then for each region a line "START SIZE KEPT" in hexadecimal and KEPT bytes. */
#include <fcntl.h>
#include <mach-o/dyld.h>
#include <mach/mach.h>
#include <mach/mach_vm.h>
#include <pthread.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/ucontext.h>
#include <unistd.h>

static const int SIGNALS[] = {SIGSEGV, SIGBUS, SIGILL, SIGTRAP, SIGABRT};
static char at[1024];
static atomic_int has_begun;

static void show(int file, const char *name, const arm_thread_state64_t *of) {
    dprintf(file, "%s pc %llx lr %llx sp %llx fp %llx cpsr %x", name, (unsigned long long)of->__pc, (unsigned long long)of->__lr,
            (unsigned long long)of->__sp, (unsigned long long)of->__fp, of->__cpsr);
    for (int index = 0; index < 29; index++) dprintf(file, " x%d %llx", index, (unsigned long long)of->__x[index]);
    dprintf(file, "\n");
}

/* Each vector register as 32 digits, the upper half first. */
static void show_vectors(int file, const char *name, const arm_neon_state64_t *of) {
    dprintf(file, "%s-vectors fpsr %x fpcr %x", name, of->__fpsr, of->__fpcr);
    for (int index = 0; index < 32; index++)
        dprintf(file, " v%d %016llx%016llx", index, (unsigned long long)(of->__v[index] >> 64), (unsigned long long)of->__v[index]);
    dprintf(file, "\n");
}

static void keep(int number, siginfo_t *info, void *context) {
    if (atomic_exchange(&has_begun, 1)) for (;;) pause(); /* another thread's crash is being kept */
    int file = open(at, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    const ucontext_t *was = context;
    dprintf(file, "signal %d code %d address %llx esr %x far %llx\n", number, info->si_code, (unsigned long long)info->si_addr,
            was->uc_mcontext->__es.__esr, was->uc_mcontext->__es.__far);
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
        if (thread_get_state(threads[index], ARM_NEON_STATE64, (thread_state_t)&vectors, &size)) dprintf(file, "other-vectors unknown\n");
        else show_vectors(file, "other", &vectors);
    }
    for (unsigned index = 0; index < _dyld_image_count() && index < 2000; index++)
        dprintf(file, "image %llx %s\n", (unsigned long long)_dyld_get_image_header(index), _dyld_get_image_name(index));
    dprintf(file, "memory\n");
    mach_vm_address_t start = 0;
    mach_vm_size_t size = 0;
    for (;; start += size) {
        vm_region_extended_info_data_t of;
        mach_msg_type_number_t length = VM_REGION_EXTENDED_INFO_COUNT;
        mach_port_t name;
        if (mach_vm_region(mach_task_self(), &start, &size, VM_REGION_EXTENDED_INFO, (vm_region_info_t)&of, &length, &name)) break;
        /* Pages that nothing wrote are in no other place than a file that we have, or are zeros. */
        int is_kept = (of.protection & VM_PROT_READ) && (of.pages_dirtied || of.pages_swapped_out) && of.share_mode != SM_EMPTY;
        dprintf(file, "%llx %llx %llx protection %d dirty %u swapped %u\n", start, size, is_kept ? size : 0, of.protection,
                of.pages_dirtied, of.pages_swapped_out);
        for (mach_vm_size_t done = 0; is_kept && done < size;) {
            size_t part = size - done < (1 << 20) ? size - done : 1 << 20;
            ssize_t wrote = write(file, (const char *)start + done, part);
            if (wrote <= 0) wrote = lseek(file, part, SEEK_CUR) < 0 ? 0 : (ssize_t)part; /* it can't be read */
            if (!wrote) break;
            done += wrote;
        }
    }
    dprintf(file, "end\n");
    close(file);
    signal(number, SIG_DFL); /* the instruction runs again, and crashes as before */
    /* A signal that was sent doesn't come again by itself. The thread was in a system call then, whose class is 0x15. */
    if (number == SIGABRT || was->uc_mcontext->__es.__esr >> 26 == 0x15) raise(number);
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
    unsetenv("DYLD_INSERT_LIBRARIES"); /* not for a process that this one starts */
    struct sigaction action = {.sa_flags = SA_SIGINFO, .sa_sigaction = keep};
    sigfillset(&action.sa_mask);
    for (unsigned index = 0; index < sizeof SIGNALS / sizeof *SIGNALS; index++) sigaction(SIGNALS[index], &action, 0);
}
