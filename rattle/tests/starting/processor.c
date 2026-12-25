/* By the Rattled project.
   SPDX-License-Identifier: Apache-2.0

   processor LEAF REGISTER KEEP PROGRAM..: runs a program on a processor that lacks something.

   It runs the program one instruction at a time, and answers each `cpuid` and `xgetbv` itself: as this processor
   does, but at LEAF it clears the bits of REGISTER (a, b, c or d) that KEEP doesn't have. The LEAF `xcr0` stands for
   the answer of `xgetbv`. It ends with the program's status, or as a shell does if a signal ended the program. */

#include <cpuid.h>
#include <errno.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ptrace.h>
#include <sys/user.h>
#include <sys/wait.h>
#include <unistd.h>

#define OSXSAVE (1u << 27)

static const char *changed_leaf;
static char changed_register;
static unsigned keep;

static void fail(const char *what) {
    perror(what);
    exit(125);
}

static void ask(unsigned leaf, unsigned subleaf, unsigned answer[4]) {
    __cpuid_count(leaf, subleaf, answer[0], answer[1], answer[2], answer[3]);
    if (strcmp(changed_leaf, "xcr0") != 0 && strtoul(changed_leaf, NULL, 0) == leaf)
        answer[changed_register - 'a'] &= keep;
}

/* Whether the instruction at `rip` was one of the two. If so, the program has its answer. */
static int answered(pid_t program) {
    struct user_regs_struct registers;
    if (ptrace(PTRACE_GETREGS, program, NULL, &registers) != 0) fail("registers");
    errno = 0;
    unsigned long code = ptrace(PTRACE_PEEKTEXT, program, registers.rip, NULL);
    if (errno != 0) return 0;

    unsigned answer[4];
    if ((code & 0xffff) == 0xa20f) {
        ask(registers.rax, registers.rcx, answer);
        registers.rax = answer[0];
        registers.rbx = answer[1];
        registers.rcx = answer[2];
        registers.rdx = answer[3];
        registers.rip += 2;
    } else if ((code & 0xffffff) == 0xd0010f) {
        ask(1, 0, answer);
        if (!(answer[2] & OSXSAVE)) {
            fprintf(stderr, "`xgetbv` without OSXSAVE is a fault\n");
            exit(125);
        }
        __asm__("xgetbv" : "=a"(answer[0]), "=d"(answer[3]) : "c"(registers.rcx));
        if (strcmp(changed_leaf, "xcr0") == 0) answer[0] &= keep;
        registers.rax = answer[0];
        registers.rdx = answer[3];
        registers.rip += 3;
    } else {
        return 0;
    }
    if (ptrace(PTRACE_SETREGS, program, NULL, &registers) != 0) fail("registers");
    return 1;
}

int main(int count, char **words) {
    if (count < 5) return 125;
    changed_leaf = words[1];
    changed_register = words[2][0];
    keep = strtoul(words[3], NULL, 0);

    pid_t program = fork();
    if (program < 0) fail("fork");
    if (program == 0) {
        if (ptrace(PTRACE_TRACEME, 0, NULL, NULL) != 0) fail("trace");
        execv(words[4], words + 4);
        fail(words[4]);
    }

    for (;;) {
        int status;
        if (waitpid(program, &status, 0) != program) fail("wait");
        if (WIFEXITED(status)) return WEXITSTATUS(status);
        if (WIFSIGNALED(status)) return 128 + WTERMSIG(status);

        int signal = WSTOPSIG(status) == SIGTRAP ? 0 : WSTOPSIG(status);
        while (signal == 0 && answered(program)) continue;
        if (ptrace(PTRACE_SINGLESTEP, program, NULL, signal) != 0) fail("step");
    }
}
