<!-- By the Rattled project. -->
<!-- SPDX-License-Identifier: Apache-2.0 -->

# What a thread's stack needs from the kernel on ARM64

A frame's loads and stores can stay plain only if a stack never belongs to two threads at once, in ARM's order too.
These are the three places where a stack changes hands. Line numbers are those of Linux 6.12 and xnu-11417.101.15.

| From, to | Where | What gives the order |
|---|---|---|
| A thread that ends, the next one that a program starts | `slots.rt`: `offer` and `take` | Our own code: a compare-exchange that writes, and a swap that reads what it wrote. Both acquire and release. The kernel has no part in it. |
| The thread that starts one, the new thread | `clone`; `pthread_create` | Linux: see below. macOS: POSIX. |
| A thread that unmaps a region, one that maps the same addresses again | `munmap`, then `mmap` | Arm's rule for unmapping, which the kernel follows. A lock only puts the `mmap` after the `munmap`. |

We don't ask Linux to clear a word when a thread ends (`CLONE_CHILD_CLEARTID`; our flags are `0x50f00`), so nothing
depends on the order of that store.

## Starting a thread

- **Linux:** `clone(2)` says nothing about order. In the code, `wake_up_new_task` puts the new thread in a processor's queue
  and then gives up that queue's lock (`kernel/sched/core.c`, 4825 to 4843). The other processor takes the same lock before
  it runs the thread. The comment "Notes on Program-Order guarantees on SMP systems" (4008 to 4047) uses the same argument
  for a thread that moves: "Release/acquire chaining guarantees that B happens after A and C after B".
- **macOS:** POSIX.1-2017 names `pthread_create` among the functions that "synchronize memory with respect to other
  threads" ([4.12](https://pubs.opengroup.org/onlinepubs/9699919799/basedefs/V1_chap04.html)).

### A step for the real port: no assumption

Our own code can order this too, on both systems. **A plain word isn't enough**, if the starting thread only stores 1 with
`STLR` and the new one loads with `LDAR` until it sees 1. A region gets used again, and then the new thread may still see
the 1 of the thread before it, which orders nothing. With an update instead of the load it works:

1. Each region has a word of its own, which nothing else writes. A fresh region has 0 there.
2. The starting thread fills in what the new one needs, and last stores 1 in the word with `STLR`.
3. The new thread swaps 0 into the word with `SWPAL`, until it gets 1. Before that it reads no memory that another thread
   wrote.

An update reads the write just before its own in the order of that word. So two updates never read the same 1, and a new
thread can't get one that the thread before it has already taken. This is what `offer` and `take` do with a slot. It costs
a store and a swap for each thread.

- **There is no such word today.** On Linux the new thread gets its region, function and argument in registers (`R8`, `R9`,
  `RDX`), and reads the program's settings first. On macOS it reads three words at the region's start (`start_thread` in
  `aarch64-macos/runtime/src/kernel.rt`), and they would have to come after the swap. Those words lie in the reserve, which
  code that doesn't check the stack's limit may overwrite, so they are no place for it.
- **What it adds to the proofs:** a loop that waits. It ends because the starting thread's store lands at some point.
- **What stays the kernel's part:** that the new thread starts with the registers that it was given.

## Mapping addresses again

A store of the old owner goes to the old page of memory. So it can't show up in the new one, if the kernel gives the old
page away only once all accesses to it are done:

- **Arm's rule:** `TLBI` "waits for all memory accesses using in-scope old translation information to complete before it is
  considered complete" (Arm ARM, DDI 0487, issue L.b, C5.5.1 for `TLBI ALLE1`, and the same for each `TLBI` without `nXS`;
  quoted from [Arm's list of known issues, 102105 L.b-02](https://documentation-service.arm.com/static/6894bc07e7f7ce6150e88fca?token=),
  C23830). A `DSB` after it waits for that. The `nXS` kind waits only for accesses without the XS attribute.
  [Relaxed virtual memory in Armv8-A](https://arxiv.org/pdf/2203.00642), 3.3, has the longer rule, for each processor, and
  explains it.
- **Linux** invalidates and then frees: `tlb_flush_mmu` (`mm/mmu_gather.c`, 370 to 374), whose first half ends in `DSB ISH`
  (`arch/arm64/include/asm/tlbflush.h`, 478). It clears a new page before it maps it, with a barrier between the two
  (`do_anonymous_page` in `mm/memory.c`, the comment at 4794).
- **macOS** has the same two instructions in `pmap_remove_options_internal` (`osfmk/arm/pmap/pmap.c`, 4440, and `sync_tlb_flush` in
  `osfmk/arm64/tlb.h`, 52). With FEAT_XS it takes the `nXS` kind, unless a page has the XS attribute. I didn't follow when
  it gives the page away.
- **The lock** puts the second call after the first. Linux: `__vm_munmap` (`mm/mmap.c`, 1613) and `vm_mmap_pgoff`
  (`mm/util.c`, 575) take `mmap_lock` to write. macOS: `vm_map_remove_guard` and `vm_map_enter` (`osfmk/vm/vm_map.c`, 8996
  and 2815) take the map's lock.

So the assumption is: **the kernel follows Arm's rule for unmapping, and gives out pages of zeros.** That is less than
"its lock orders our stores".

Not read: the manual itself, whose text comes from the two documents above (its section on this is D8.17); other versions
of either kernel; and Apple's own additions to the processor.
