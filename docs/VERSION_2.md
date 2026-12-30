# Version 2.0

<!-- By the Rattled project. -->

[The roadmap](../ROADMAP.md) leads to 1.0. **Nothing here starts before 1.0 is out.**

**Design status.** Phase 12 decides how to write an effect and tests the need for a separate specification file. Until then `#[uses]` and the proposed `spec.toml` are working examples. The promises below apply whichever spelling wins. Releases go out in version order even where the implementation can proceed in parallel.

**Read [the five rules](VERSION_2_RULES.md) first, and [the three for services](VERSION_2_SERVICES.md).** This page calls them by their numbers. [`spec.toml`](VERSION_2_SPEC.md) has a page, too.

## What 2.0 is

Version 1.0 says that a program does what its contracts allow. **Rattled 2.0 is functional at its core, and strongly and statically typed. Each program has two parts that can't be mixed up: a pure one, which is proved, and a small one that touches the world, which the compiler tests hard by itself.** After each edit it says what is proved, tested, measured and still open. Services get new versions while they run, 100,000 open connections, and failures that stay where they happen.

**Why a new major version:** rules 1 to 5 change what a program without marks means. Explicit effects replace `#[unconfined]` and `specs/Allows.antt` in users' crates. `#[total]` and `#[never_panics]` become the default and go. A tool moves old code over and lists what it can't move. The Rust dialect stays: it names its effects once at its root, rules 3 and 5 don't hold there, and the verdict's page calls it "not separated".

## What 2.0 means

1. **Everything that 1.0 and the last 1.x promise still holds, no weaker.** The public projects move over with the tool and get the same results.
2. **The rules are easy.** Of the programs that fresh agents write with only the page of rules, 80% are right at once.
3. **A pure function is proved** to be safe, to end, not to panic, and to make no system call except for memory. That its result comes from its arguments alone is checked and tested. A use of the world can't be hidden, not even in a closure, a `Drop`, a macro or a library.
4. **A contract that says too little is noticed before there is code.** In 40 contracts of ours, one clause each is dropped or weakened. For 32 the compiler shows an answer that is now allowed, and at most 1 in 10 of its questions is pointless.
5. **What isn't proved is tested by the compiler, with no test written.** In ten real programs it reaches 80% of the branches that touch the world, and 45 of 50 faults put there stop the verdict. Compare each trial against the preceding published 1.x release, and the 2.0 freeze against the final 1.x release. An edit's proof is at least as fast and a whole build takes at most a tenth longer.
6. **One answer says what is going on.** Ten fresh agents read only the answers for five programs, and in 45 of 50 cases say rightly what is proved, tested, measured and open.
7. **What got slow is shown with its line.** Of 10 slow loops put into programs, 10 are found, 9 at the right line, and 100 builds of unchanged code raise no alarm.
8. **One process holds 100,000 open connections** on x86-64 and ARM64 Linux, within a stated memory. On macOS it is 10,000, also during updates.
9. **An update closes no connection, and no request is lost or carried out twice.** In the test no answer takes longer than 250 ms, with 10 MB of state and the connection count in condition 8 for each target. A larger state takes longer, if the service allows it. What doesn't fit is refused. If the process fails during the exchange on any target, treat that as a crash and require condition 10.
10. **One failure stays one failure.** If a connection or a job fails, the others notice nothing. If the whole process ends, all connections are lost, and the replies on their way. A change that wasn't answered may have been made or not. If the state is kept on disk, no answered change is lost, and the first right answer comes within a second, if the disk works, old jobs are gone and the service is started again at once.
11. **The executable named in a verdict is the one used in native integration and long-running tests.** An installed release can build and update the example service. Record simulated tests separately against the intermediate code they exercised.

## The phases

[The rules for a phase](../ROADMAP.md#phases) stay the same. Until Phase 17, a program writes `#[total]` where 2.0 needs no mark.

| Phase | Can start after | Needed for release | Version |
|---|---|---|---|
| 12. Answer the design questions | 1.0 ships | Experiments below, published choices and updated examples | Design only |
| 13. Named effects | 12 | Checked calls and effect proofs, alongside `#[unconfined]` | 1.1 |
| 14a. Contracts before code | 12 | The chosen requirements format, evidence and change reports | 1.2, opt in |
| 14b. Generated tests | 13 and 14a | Simulated files and disk failures, deterministic replay, generated and mutation tests | 1.3, opt in |
| 15. Services | 12 for runtime experiments | 13's effects, 14b's replay and disk model, socket and job simulation, expanded condition 5 checks and native service measurements | 1.4 |
| 16. Hot updates | 15 | State conversion, replay of interrupted handovers, native update and recovery tests | 1.5 |
| 17. Defaults and migration | All preceding phases | Migration of public projects, compatibility and the complete evidence report | 2.0 |

Phases 14a and 14b are the two halves of Phase 14. Work on the runtime may proceed while the language and simulator are being built. Run the service exit tests only once the simulator can replay the same operations.

### Phase 12: Answers first

1. **How short is the proof of "one entry changed, and nothing else"?** In the shop, `sold` and `sold_out` take 109 lines by hand today. Which lemmas in `std` bring that under 20? They go in before step 2. Condition 2 doesn't hang on it.
2. **Which form of effects do agents get right?** Ten fresh agents for each form write five programs with only the page of rules: `#[uses(Files)]`, or effects as parameters (`files: &mut impl Files`). The better one is taken, or the attribute if they are under 10 points apart. What counts as right is fixed before. Condition 2 is measured later, on new tasks.
3. **Does a file for what somebody wants help?** Three groups of ten get five wants of one sentence, each with eight hidden requirements, and a script answers what they ask. A works without `spec.toml`, B with it, and C writes its questions down as it likes. Then an answer changes, and other agents change each program. Counted are hidden tests passed, files well formed at once and after one correction, and what became wrong in them unreported. If B isn't 10 points better than A in one half and no worse in the other, or if C is as good, Phase 14a's step 1 is planned again. Under 45 of 50 files well formed at once change the format.
4. **Can the theorem of a program end in "replaced"?** Our model of x86-64 Linux describes `execve` and its late failure (`x86-model/x86-user/lean/X86User/Linux/Execve/Call.lean`), but the layer above doesn't. Does the backend's proof take it as an end?
5. **How long is the pause?** A small program without proofs measures on both Linux targets: writing, reading and converting a state of 10 MB and of 1 GB, `execve` with 100,000 open connections, building the list of clients anew, and the syncs. Can the pause not grow with the state? It also measures a burst: 100,000 requests in two seconds.
6. **What does the interpreter afford?** How many steps of each kind in a second?
7. **What does a disk keep?** On ext4 and XFS, with a recording of what reaches the disk: can a cut damage the block before the one being written, or leave neither file of an exchange? What is a second sync of a file or a folder worth after a failed one?
8. **How does an Apple Silicon service hand over and recover?** Record which descriptors can cross an update, how to rebuild `kqueue` registrations and what happens to pending replies and jobs. On macOS measure the pause for 10 MB and 10,000 connections. Test which file and directory operations preserve an acknowledged change after a restart. Identify the points where the old version can resume and those where recovery needs a new process.

**Exit test:** each question has an answer with numbers. Publish the macOS handover and recovery design with its measurements, durability assumptions and failure cases for Phases 15 and 16. Record the chosen effects notation and requirements format in the examples and exit tests before implementation. If neither form in step 2 gets to 80%, the page is rewritten and tried again. If "replaced" needs a new proof for threads, or the pause is over 250 ms for 10 MB, Phase 16 is planned again. If the disk keeps less than we assume, H4, H7 and H8 of Phase 15 change first.

Record the choices before starting dependent work. Update the [rules](VERSION_2_RULES.md), [service examples](VERSION_2_SERVICES.md), Phase 13 call checks, library signatures, diagnostics and migration examples together. Apply the result of step 3 to Phase 14a and the [specification format](VERSION_2_SPEC.md). Recheck the examples with the chosen syntax. Record the macOS handover and recovery design separately from Linux's `execve` and file system assumptions.

### Phase 13: Named effects. Release 1.1

1. **Named effects** (shown here as `#[uses(..)]`) are checked by the compiler at each call, also without proofs. An unused name is an error, and none stands for "everything". A closure or a `dyn` may use what its type or trait names. A `drop` counts where it happens. Refused are foreign code and the Rust dialect without names at their root, and effects in `async`.
2. **What no system call shows, only the compiler can find.** Refused in pure code are locks, atomics, statics that change, a value's address as a number, walking a `HashMap`, and what isn't part of a value, such as `capacity` and `try_reserve`. Separated code can't make a file or a socket from a bare number, nor read or write by one, as `io::read` and `os::linux::write` do.
3. **Each function's theorem says that it makes only the system calls of its names,** and what the prover can't show is refused. `specs/Allows.antt` isn't built on, since what it doesn't mention may do anything.
4. **Rule 3's check:** a function with effects has no operator that needs a proof (arithmetic, an index, a cast), and no loop in which nothing uses the world. A macro counts as what it becomes. What `std`'s macros add is exempt, not what the caller writes inside.
5. **The verdict's page** lists each library's names and system calls, and apart from them the runtime's own and what is only assumed.

**Exit test:** at least 25 programs that hide an effect, in each way that we know, are refused by rule 2, and 10 that compute beside an effect by rule 3. Each has a twin that passes. With the compiler's check switched off, the prover still refuses each hidden system call and new thread, and lets pass only what step 2 lists. An edit is as fast as before.

### Phase 14, first half: Contracts before code. Release 1.2

The examples and format tests below assume Phase 12 selects `spec.toml`. If the experiment selects a different format, update [the specification](VERSION_2_SPEC.md) and the format tests together. Keep the checks for missing evidence and changes to requirements.

1. **[`spec.toml`](VERSION_2_SPEC.md),** for a whole program that somebody wants: their words, each question with its answer or assumption, and each requirement with a name, a sentence and the one thing that meets it. The compiler reads it strictly and shows the evidence. What is open or unmet shows after each edit, and only a verdict refuses it.
2. **A contract is attacked before there is code.** The compiler asks, with a value wherever there is one:
   - Does any input satisfy `requires`? Is there an answer for each?
   - Are the right examples allowed, and the wrong ones refused for their answer, not their input?
   - Which two answers are both allowed? Which input does no clause speak of? Which clause adds nothing?

   "None found in 300 tries" is never "none". `--accepts 'first([5, 5], 5) == Some(1)'` says accepted, refused or undecided, the first two only with a proof. An answer includes the changed state.
3. **One answer after each edit,** also as data. A result from before the edit is marked as old. `--promises` prints each requirement beside its evidence: a clause as it was really proved, a test with its runs, a limit with its number and load, or "assumed". `--against COMMIT` shows changed clauses, what they newly allow, and inputs that `requires` newly forbids, or "unknown". Each example on our pages, and each check of the format, is tested once its feature is there.

**Review of intent.** Hand an independent reader the requirements, examples and open questions together with `--promises`, `--against COMMIT` and the results of `--accepts` for disputed examples. Record decisions about each gap with the Phase 14a exit evidence. A tool can show what a contract allows. The reader decides whether that matches the request. The compiler has no reviewer scheduling role.

**Exit test:** condition 4 holds. Each slip that we plant in a `spec.toml` is caught, and so is each unmet clause. Its error gives the corrected line, which removes it, or, where only the writer knows it, the field and what is missing. Of the public test files for TOML 1.0, those in our part are read as by Python 3.14, the invalid ones are refused, and the rest are called unsupported. `--against` lists 20 of 20 loosened contracts, and none of 20 harmless edits. `--accepts` gives the right one of its two firm answers in 100 cases that can be decided, and "undecided" in 10 that can't. An edit takes at most 20 ms longer.

### Phase 14, second half: Tests that make themselves. Release 1.3

1. **A simulated system** in `rattle/compiler/interpreter`, for a list of `std`'s operations, each with the failures that it may have. The network and jobs come with Phase 15. The rest is reported as not simulated. A file's contents and name last separately, so a power cut can undo a rename whose folder wasn't synced. Record the source commit, compiler, target, options, digest of the intermediate representation (MIR) and replay choices. Only native tests can supply evidence about the executable's bytes.
2. **Runs that make themselves.** Inputs come from the types and their promises, and the state of the system from the calls. Then each call fails in turn. A pure function runs twice, with other seeds, addresses and capacities. A `#[test]` may have arguments, which the compiler makes.
3. **Planted faults show what nobody has said.** The compiler changes the program, as by ignoring an error or swapping two calls. If a run then ends differently and no test or contract notices, it shows both results, and refuses nothing.
4. **A fault, a question or a gap.** What breaks a contract, a test or a rule is a fault. What only looks odd is a question: it failed and said nothing, a file stays open, or the result changes with the pieces in which the input comes. It comes ready for `spec.toml`, with its kept run. Without that file a test or a clause settles it. **An open question stops a verdict, and it is settled only while the run ends as somebody has called right.** A branch that no run reached is a gap in the tests, and asks nothing.
5. **A run with a failure or a question is kept** as a short text in the repository, with its result and each choice by its meaning, and `--replay` shows it. One that no longer fits never passes as fixed.
6. **Speed and size,** in three kinds that are never mixed. A **bound** is proved. A **count** is of one stated run: the steps and memory of each function and line, and how they grew over five sizes. Only a run with every choice fixed can fail a build by its count. A **time** is of one stated machine, so no verdict hangs on it. But a missed limit makes the command that measures fail, and stands as `MET`, `MISSED` or `NOT MEASURED` in the answer and on the verdict's page.

**Scope of the 1.3 trial.** Choose and publish the ten programs and the branch denominator before measuring. Use programs whose external operations the 1.3 simulator covers. Publish unsupported operations and uncovered branches. Keep network and job workloads for Phase 15, where their failures can also be replayed. The planted faults, counts and questions in the exit test refer to the declared set.

**When:** the proof first, then the runs, for about a second. A development build only warns.

**Exit test.** Meet condition 5 on the declared 1.3 set, condition 6 and the non-timing parts of condition 7. Recheck condition 5 with network and job operations in Phase 15. Of 100 questions, a stranger calls 80 worth an answer. Each failure repeats elsewhere. If the end of a settled run is changed, its question opens again. Planted pure functions whose result changes with a seed or an address are found. For 100,000 short programs of calls on each target, and 1,000 power cuts on Linux, the simulated system allows each real result, and refuses planted impossible ones. It finds that `rattle/tests/programs/replace` can leave an empty file and `replace/durable` can lose its rename, and nothing in a twin that also syncs the folder.

### Phase 15: Services with 100,000 connections. Release 1.4

**First extend the simulator.** Add sockets, partial reads and writes, backpressure, timers, jobs and their exits to Phase 14b's disk and replay support. Compare the recorded traces with native runs on each target. Require replay to reproduce the observed reply order, saved state and failures before using it for the service and update tests.

**Complete condition 5.** Before running the expanded trial, publish the ten real programs, including network and job workloads, the full count of branches that touch the world and the allocation of 50 planted faults across the operations. Include previously unsupported branches in the count. Require at least 80% branch coverage and 45 detected faults. Repeat the comparison of build times on this set. Keep these results separate from the 1.3 trial.

**A state on disk has a history, with eight rules,** also for Phase 16. We assume that what a sync reported stays on the disk, and that a write that is cut off damages only its own blocks.

- **H1. Numbers.** An event gets the next number and a record once `answer` has finished it. The record has all that `answer` got, the time too. An event that ends the process has none.
- **H2. Nothing leaves early.** A reply is sent, and a job started, only when all events up to its own are on the disk.
- **H3. State N** is the state right after event N, with the open clients and the unfinished jobs, and a number of its own. It is written whole into the second file and synced. One exchange of names makes that the file that counts. Only events from N+1 on follow it.
- **H4. Only the last group can be broken.** Records are written in groups, each only when the one before is on the disk. A group begins at a new block, and has a checksum and its state's number, so old data in the file isn't taken for new. The last group is dropped from its first break on, since none of it was answered. A break before another group of the same state is damage: the service names it and doesn't start.
- **H5. Playing back** takes state N, then each later event once. It sends nothing and starts no job.
- **H6. A start** follows H8 first and then H5. Then each open client gets its `Closed`, and each unfinished job one `Finished` with "interrupted". A new state is written before anything is taken in. All this has to fit the service's stack, or each start ends there.
- **H7. After a failed sync of events** the state is written anew from memory, since a second sync may report success for lost data. Until that works, nothing is taken in or sent.
- **H8. A choice lasts before anything builds on it.** Two names choose what counts: the program's and the state's. After each exchange, and first of all at every start, their folders are synced. **Until that has worked, nothing is written, no file is used again, and nothing is taken in.** We assume that an exchange that is cut off leaves one of the two choices whole, and that a sync that works makes the visible one permanent, even after one that failed. An update exchanges the program files only when the new one is on the disk, with a state that both versions can read and no event after it.

1. **`service::run`.** One thread for each processor waits in `epoll` (`kqueue` on macOS) for its own connections, and runs `read` and `write`. No socket waits, not even an accepted one, which in `std` does today. One thread runs `answer`, so events have one order. None of the three can be `#[partial]`.
2. **Nobody waits for room.** The channels come from `rattle/tests/programs/keyed/channel`, whose `send` waits today. Here what doesn't fit goes back, and its connection isn't read until there is room. Connections take turns. **Room for the reply is kept before a request reaches `answer`,** and as long as its job runs. A job without room comes back as an error. `Closed` and `Finished` have places of their own and wait for neither. A client's events stay in order, and its number is never used again.
3. **Limits, stated in one place,** for each client and for all together, and checked before memory is taken: clients, silence, requests and bytes that wait, jobs that run and that wait, and the file. A client over one is closed, also if `answer` sends it too much. `read` gets at most 4 KB at once, and `write` one reply. Both write into a `Room`, which takes no more than its limit. 4,096 clients may wait, and the limit for open files is raised as far as it goes. The state's own size is up to its type's promises. A slow `answer` holds up everybody, so the dearest request is measured.
4. **`service::run_kept`** follows H1 to H8. It sets aside two files of the greatest size, for a full disk. **`Data`** is the written form that the compiler derives for a state, a connection's part, requests, jobs and results, and proves that reading it back gives the same value. A `HashMap` in it is refused.
5. **A request that is sent again.** In the example a session has a number that is never used again, numbers its requests, and sends one at a time. The state keeps the last one's reply, and the same request gets it again. An older number, another request under the same one, and a dropped session are refused.
6. **Jobs:** `out.start(client, job)`, and later the event `Finished` with a result or an error. A job is another program, which may be `#[partial]`, in the Rust dialect or foreign, and the service keeps its verdict. **None of its code runs before its limits, its lock and the descriptor to watch and end it stand.** `std` collects what fails, starts a dead process again, after a wait that grows to a limit and holds up only that kind of job, and never repeats a job. **After a crash old jobs may still run.** We assume that whoever starts the service ends them first, as systemd and containers do. The lock (`flock`) lies beside the state, and a start that finds it held says so at once and ends.
7. **Response times:** `#[limit(replies = ..)]`. The time runs from the moment that was planned for a request to the end of its reply. **A wrong reply is a fault, however quick.** If the generator couldn't keep its pace, the run is invalid.
8. **`pool.map`,** parallel work with pure closures, from `rattle/compiler/pool`. Proved today: if it ends, each output is right and in order. Until its end is proved, it needs `Threads`.

#### Service and update evidence by target

| Target | Open clients through the update | Native evidence | Verdict and recovery scope |
|---|---:|---|---|
| x86-64 Linux | 100,000 | Hour, burst, failures, long run and 20 updates | Check the program and conversion verdicts. Test Linux descriptor transfer and H1 to H8 separately. |
| ARM64 Linux | 100,000 | Same workload on ARM64 | Check the ARM64 verdicts and the same recovery cases on that target. |
| Apple Silicon macOS | 10,000 | Same application, traffic mix and update sequence, including half-sent replies | Test updates and jobs natively. Neither has a macOS verdict. Check recovery under the Mac design recorded in Phase 12. |

**Workload for conditions 8 to 10.** Use the larger shop with new items, deliveries, numbered sessions, jobs and long replies, 10 MB of state on disk and the client count above. 5,000 requests a second come from changing clients. Half of them change something, one in 100 starts a job, and the state is written anew at least 10 times in an hour. The generator has its own control group. A model that shares no code with the shop follows the server's recorded order of events, checks every reply and accounts for every request.

**Native timing check.** Record the runner model, operating system, processor count, memory, build options and executable SHA-256 with the workload, clock and repetitions. Run the declared `#[limit]` tests on the named machine in native CI. For [`quick`](VERSION_2_SERVICES.md#a-service-that-keeps-its-state) use the declared 1,000 clients, 1,000 requests per second and ten seconds. At least 99% of replies must arrive within 5 ms. An invalid load run must be repeated. A missing or missed required measurement blocks the performance claim. It cannot invalidate or establish a theorem. The clock calibration below tests the measuring tool separately.

**Exit test.** Run the workload on both Linux targets on GitHub's ordinary machines (4 processors, 16 GB). Apply the client count above on macOS. Record its host and repeat the hour, burst, client and job failures, full disk, recovery and five-hour tests there. Use the Mac failure cases from Phase 12 where Linux system calls differ. Check condition 5 on the expanded set. Measure update times on all three targets in Phase 16. Report platform-specific failures and recovery tests by target.
- **An hour of it:** no connection closes, and no reply is wrong. The service uses less than 1 GB, including memory the host system uses on its behalf. At least 999 of 1,000 answers take at most 50 ms. In a burst, each client sends one request within a second, and all are answered within two.
- **Killed 100 times,** between a change's sync and its reply, in H6, and at each step of a job. A start beside an old job ends at once. No answered change is lost, no numbered request is carried out twice, not even a late one, and no job stays unfinished. With a full file and an immediate start, the first right answer comes within a second. The simulated system cuts the power and fails the sync at each call, also in the middle of H6, with both files used before. On both sides of each exchange it does this: kill, start, answered change, power cut. Playing back with other capacities gives the same state.
- **One failure in 1,000 connections,** 100 times of each kind: a client breaks off, sends half a request or too much, or takes no answers. A job panics, loops, uses up its stack or memory, sends too much, writes to a wrong address in C, or is killed. The other 999 see no closed connection, no wrong reply and none later than 250 ms, also with queues full both ways, the dearest request that the limits allow, and one byte from which `read` makes too much. The one whose job failed gets its error in time, and its next job succeeds, even after 1,000 bad ones. With all places for jobs taken, or no descriptor left, other requests are answered and `Finished` gets through.
- **A full disk for 10 seconds** closes no connection, and all replies come once their changes are saved. An event that uses up the service's stack loses no answered change. The dearest clearing up, with clients to close and interrupted jobs, fits the real file's stack.
- **Five hours** of new keys, and of changes to one key: memory and file stay under their limits.
- **The clock:** of 20 comparisons of equal files at most 1 raises an alarm, and of 20 with a file a fifth slower 19 do.

### Phase 16: Hot updates. Release 1.5

**Linux handover.** The process replaces itself by `execve` and keeps its number and connections. The following descriptor and `epoll` steps describe Linux. Test the macOS handover with the [same requests and update cases](#service-and-update-evidence-by-target), rebuilding `kqueue` registrations. Exercise failure and recovery against that system's own documented guarantees. Linux-specific failure injection is evidence only for Linux.

1. **The last version's types.** A release copies `src/state.rt`, conversion included, to `src/state/v3.rt`, with its fields open to this crate. `read` and the types of connections, requests, jobs and results are in it too, and the types are converted likewise. That copy never changes, so an update over several versions chains proved steps.
2. **The conversion** is an ordinary pure function from the old state to the new one. It names each old field, or drops it with `field: _`, and **`ensures kept` has to say what the new state keeps.** The compiler also changes each old field and shows what `kept` doesn't notice.
3. **A rehearsal before the pause.** `update` starts the new file beside the old one, under the same limits, and it converts the last state on the disk. That gives an estimate of the pause. A service allows 250 ms, or what its `#[limit(pause = ..)]` says. What doesn't fit is refused here.
4. **The pause.** `std` parks each thread between two operations and writes one handover: the state, the timers, what waits, in order, each client's number, part, unread input and unsent reply bytes, and each job's progress, descriptors, deadline, result bytes and exit status. Only the version that goes on works on it. **The waiting new file reads and converts exactly this handover, and says yes or no.** After a no, or half of the allowed time, the old version goes on.
5. **What is handed on.** `std` marks its descriptors to close in an `execve`. It now lifts that mark from a list: the sockets, the jobs' pipes and processes, the lock and the handover. Whichever version goes on sets it again before any job starts, and builds `epoll` anew.
6. **The exchange,** in the order of H8, and then `execve`. The file that is started keeps its name. `execve` can fail in two ways:
   - **Early:** Linux gives an error. The files are exchanged back, and the old version goes on.
   - **Late, and rarely:** Linux has already let go of the old program, and [kills the process](https://man7.org/linux/man-pages/man2/execve.2.html). That is a crash, and **a state that isn't kept on disk is lost.**
7. **What was half sent.** An old job goes on in the old form, so `std` reads its result whole and then converts it. The new `read` goes on with a client's request where the old one stopped. Generated runs cut requests at each place between the two, and compare with the new one reading it all. **What differs is an open question, and there is no update until somebody has called it right.**
8. **Who may do this:** the compiler refuses the bare call outside `std`, and the program's proof does if `main` doesn't name `Programs`.

Going back is one more update.

**Exit test:** condition 9 holds for 20 updates under Phase 15's workload. 10 convert the state, one over two versions. During each, 100 clients have sent half a request, 100 have got 17 bytes of a reply, requests wait, one job's result is half read, another has ended with output left, and 1,000 clients arrive. One update changes the form of replies and results. One that changes how a request ends is refused until that is called right. Apply the 250 ms ceiling for 10 MB and the no-loss and no-duplicate checks at each target's stated client count. Record the hashes of both executable versions and the result of each update, including refusals.
- **A state of 100 MB** in a service that allows two seconds: no connection closes, and no answer takes longer.
- **Refused with nobody noticing:** a state that can't be read, one that outgrew the limit since the rehearsal, a file for another processor, an update during another.
- **An early failure:** the old version goes on and saves changes.
- **A late one:** the new file is built with a larger `table_space`, which Linux reserves while it loads the file. After the yes, the service's soft limit on address space is lowered to between what the two files take once loaded, and Linux has to kill it in `execve`, before the new program's first call. The next start has the usual limit.
- **In the simulated system,** from step 4 to the first new event, forwards, back and at the next start, the power is cut at each call and each sync fails, also as kill, start, answered change, power cut. Each start then has every answered change. On the real one the new process is killed right after 10 of the 20 updates. After each failure here condition 10 holds.
- **These don't build:** a changed state without its function, one that forgets a field, one without `kept`, one that breaks a promise.

### Phase 17: The new defaults, and proof that it is ready. Release 2.0

1. **Rules 1, 3 and 5 become the default,** and the old marks go, with the tool that moves code over.
2. **As [Phase 11](../ROADMAP.md#phase-11-proof-that-it-is-ready-for-production-release-10), with no other new features.** The conditions above go into [READY.md](READY.md) beside those of 1.0. Run all examples and checks in the guides. Bind each native test to the executable SHA-256, target and build settings. Where a verdict applies, match that digest before running the file. Keep the MIR replay evidence separate. Use the installed release to build and update the example on each named target and to prove it where supported.
3. **An attack** on the promises: a hidden effect, an update that loses data, a test that is called a proof.

**Exit test:** every condition holds. Otherwise what is ready goes out as one more 1.x.

## What gets proved, and what is trusted for it

| What | The statement | Proved, tested or trusted |
|---|---|---|
| A pure function | It is safe, ends, doesn't panic, and makes no system call except for memory, for all inputs that `requires` allows, while stack and memory are enough | Proved |
| Effects | A function makes only the system calls of its names | Proved. Trusted: the table from names to calls. Only the compiler finds what step 2 of Phase 13 lists |
| The channel | What was accepted is what was delivered, followed by what waits, and never more than its size. A refused message goes back to its sender | Proved. Not that a message ever arrives, or is ever accepted |
| Written and read back | It gives the same value. Other bytes give an error or another valid value | Proved for each type |
| The conversion | It ends, and keeps the new promises and what `kept` says | Proved |
| The moment between | What is handed on stays open, with the bytes in it | **Trusted of Linux.** Our model says only which descriptors may stay |

**Tested, and proved nowhere:** that a contract says enough, that a pure function gives the same result for the same input, H1 to H8 and the handover, that a job's failure stays its own, what a client sees across an update, and that the simulated system is like the real one. A job has the user's rights, so it's no wall against an attacker.

**These add to what we trust, each with its own review:** the table from names to calls, and a case for starting threads (Phase 13). Raising the limit for open files, and a job's limit on memory: our model of x86-64 has both. For ARM64 Linux, the rows for `prlimit64` and for `epoll`, and the routine for `start_process`, which `rattle/targets/os/linux/calls/src/Table.antt` lacks (Phase 15). `execve` as an end of a process, and ARM64's rows for `memfd_create` and `fcntl_setfd` (Phase 16).

## What stays impossible, and what is left out on purpose

- **A process that dies takes its connections with it.**
- **A new version that is wrong in a way that nothing says** goes live.
- **On macOS** there is no verdict for an update or for a service with jobs.
- **Contracts that the compiler makes from prose** would be guesses. **New code loaded into a running program** gives up the theorem. **Light processes as in Erlang** need a scheduler with a proof of its own.
- **Who asks, reviews and accepts, and a guide for reviewers:** that is the process around the compiler, outside this repository. Whoever tries to refute a spec has `--accepts`, `--promises` and `--against`.
- **An old process beside the new one,** and **anything that runs services:** systemd and Docker do.
- **Monads, handlers and effects that users define:** traits do that. **A forced contract for each function** would say nothing.

## Where the numbers come from

**Guessed:** every limit in the conditions and exit tests. Each is fixed before its test, and a later change is published with its reason.
