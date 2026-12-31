/* By the Rattled project. SPDX-License-Identifier: Apache-2.0
   short TARGET MOST: keeps memory short from outside. It takes memory until no more than TARGET MiB are free or hold files that
   could be dropped, but never more than MOST MiB, and gives some back when less than half of that is left. The memory is filled at
   random, so the system can't compress it, and wired if the system allows that. With a MOST of 0 it only watches.
   Prints what it sees every 5 seconds: `used` is all but free memory and files, as Bazel's profile counts it more or less. */
#include <mach/mach.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/sysctl.h>
#include <time.h>
#include <unistd.h>

enum { PART = 32 << 20, PARTS = 1024 };

int main(int count, char **words) {
    static char *parts[PARTS];
    if (count != 3) return 2;
    long target = atol(words[1]), most = atol(words[2]) / 32, held = 0, unwired = 0;
    if (most > PARTS) most = PARTS;
    for (long turn = 0;; turn++) {
        vm_statistics64_data_t now;
        mach_msg_type_number_t size = HOST_VM_INFO64_COUNT;
        if (host_statistics64(mach_host_self(), HOST_VM_INFO64, (host_info64_t)&now, &size)) return 3;
        long page = getpagesize(), mib = 1 << 20, all = 0;
        size_t length = sizeof all;
        sysctlbyname("hw.memsize", &all, &length, 0, 0);
        long left = (long)(now.free_count + now.external_page_count) * page / mib;
        if (left > target + 48 && held < most) {
            char *part = mmap(0, PART, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
            if (part != MAP_FAILED) {
                arc4random_buf(part, PART);
                if (mlock(part, PART)) unwired++;
                parts[held++] = part;
            }
        } else if (left < target / 2 && held > 0) {
            munmap(parts[--held], PART);
        }
        if (turn % 25 == 0) {
            struct xsw_usage swap = {0};
            length = sizeof swap;
            sysctlbyname("vm.swapusage", &swap, &length, 0, 0);
            char clock[16];
            time_t seconds = time(0);
            strftime(clock, sizeof clock, "%H:%M:%S", localtime(&seconds));
            printf("%s used %ld free %ld files %ld compressed %ld into %ld swap %llu here %ld unwired %ld MiB, swapped in %llu out %llu\n",
                   clock, all / mib - left, (long)now.free_count * page / mib, (long)now.external_page_count * page / mib,
                   (long)now.total_uncompressed_pages_in_compressor * page / mib, (long)now.compressor_page_count * page / mib,
                   swap.xsu_used / mib, held * 32, unwired * 32, now.swapins, now.swapouts);
            fflush(stdout);
        }
        usleep(200000);
    }
}
