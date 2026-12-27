# What the join for ARM64 Linux takes, and from whom

*By the Rattled project.*

**`ProgramsRun` takes only what is given for a file:** `IsGiven`, which the backend, the linker and the runtime's start have to give. `given-there` in `program/lemmas/Given.antt` has all of it for each start of a file that the plain build made. `HasProgram` is the part that names no kernel, and `has-program` in `program/lemmas/Started.antt` gives it with threads too.

Every name in the first column is in [specs](specs). What stands under "By" is from reading, but for the rows that name a run. **This crate's own proofs are green** in run 52136121720: `SoundPermits`, `MachineDoes`, `RequestsHaveRows`, `MatchesStands`, `OwesInstructions`, `OwesPieces`, `FollowersRun` and `StartsMatching`, over the five of `Machine.antt`. `ProgramsRun` itself (`Whole.antt`) is green in run 52138138119 at `ba9fbd1585`, and all of it in 52139610046 at `abe0b39167`. Those runs have the room of `Stack.antt` before it ended at SP. They also took `IsLow`, a bound of 2^47 that was false. Without it, all of it is green in 52156524967 at `7997401686`, with `linux_start_test` and `linux_serving_test`. "macOS" says whether macOS's `join` has the same statement, so that the two could share it later.

Under "By", a name is a crate: `kernel`, `routines`, `serving`, `start`, `backed`, `program` and `join` are in `targets/aarch64-linux`, `arm64_backed` is `targets/cpu/arm64/backed`, and `loads`, `loaded` and `process` are in `targets/os/linux`. `linux_routines` and `runtime_routines` are shared with x86-64. "The bound" is the change of each `2 ^ 47` to the end of Linux's own addresses.

## The parts that came last

| Premise | What is missing | State |
|---|---|---|
| `stubs` for ARM64 Linux | Nothing: `stubs-there` in `program/lemmas/Stubbed.antt` gives them for a file that Linux started, from `IsBacked` and `has-stubs`. Proved by run 52145305402 at `21dfc33fd5` | `program` |
| `IsBacked` for ARM64 Linux | Written for any system in `targets/cpu/arm64/backed`, and for Linux in `targets/aarch64-linux/backed`. Both proved by run 52143172183 at `e07ef4449f`, by their author's report | `arm64_backed`, `backed` |
| `IsCompiledFrom` for a file, from `ProgramsRun` | Nothing: `is-compiled` in `program/lemmas/Theorem.antt`. `linux_program_test` proves it, with every crate below it, in each run of all tests | `program` |

## The theorem: `IsGiven` and `ProgramsRun`

| Premise | By | Lemma | macOS |
|---|---|---|---|
| `starts` | trusted | `Starts` | its own |
| `is_linux.kernel` | `kernel` | For the first host by `linux_host`. For each build by `same-kernel` (proved, run 52129169972 at `e277b01a5`) from `HasSameCode.bytes` | no: there a list of routines says where the pieces are |
| `is_linux.calls` | `kernel` | `linux_host`, by `refl` | same, with `macos_calls` |
| `has_limit` | `process` | `Starts.has_limit`, by the host's definition | same |
| `most`, `is_most` | `start` | `max_stack` is `largest_stack` | no |
| `has_room` | `process`, `start` | The host is defined so. The room ends at SP whatever the limit is, also where the lowest probe lies above SP | no |
| `holds` | `loads`, `backed` | `cannot_change` of `loads` gives the rights. `backed` has the bytes from `IsLoaded.image` and `text_is_held` | `first-holds` |
| `image_is_loaded` | `backed` | By the definition of `loaded_first` | same |
| `is_readable`, `is_writable` | `backed` | The file: `HasSegments`, and `Starts.fits` for the end. The stack: `Starts.is_stack`, `has_stack` | same but for the bound |
| `is_elsewhere` | `backed` | `Starts.stack_is_above`, `is_whole` | no: there nothing is loaded on the stack's free part |
| `layouts` | shared | macOS's `Backed.layouts`, over `mapped_of` of `loaded` | same |
| `are_linked` | see below | | same |
| `is_start` | see below | | same |
| `StandsFor new old` | shared | macOS's `program/lemmas/Theorem.antt`: `stands`, for a pruned program | same |
| `ORDERS_LOADS ≡ false` | the build | `refl` in a plain build, and a premise of `verified_meets_claim`. A build with `--define=loads=ordered` gets the theorem for threads, `verified_with_threads_meets_claim`, which takes `ORDERS_LOADS ≡ true` and covers programs with one thread too. No verdict cites that one yet. Both are only about the plain build. So `HAS_VERDICT` in [the runtime's file for the target](../runtime/src/kernel.rt) is `!ORDERS_LOADS`, and where it is true, every build with a verdict takes the plain build and refuses `-O3` and `--fuel`, by the same `check_level` as for macOS | no |

`are_linked`, for each place of the stack:

| Field of `IsLinked` | By | Lemma | macOS |
|---|---|---|---|
| `implements` | the backend | `IsBacked.implements`, from `arm64_implements` | same |
| `stubs` | `routines`, `linux_routines` | The shared `does_map`, `does_unmap`, `does_remap` and `does_report` over `kernel_by` of `routines`. Wait and wake: `Futexes` of `linux_routines`. Calls and exit: `routines`. The whole: `has-stubs` | same frame |
| `is_laid_out`, `region_fits` | shared | `is_laid_out`, and the system's `regions_fit`, with `Fits`. On Linux it is of every size that a spawn may name | the same, but its rule ignores named sizes until `bytes_for` has the limit for 16 KiB pages |
| `is_x86`, `same_calls` | the backend | `IsBacked.is_for_target`, `has_calls` | same |
| `ignores_refusals` | `linux_routines` | `rows_ignore_trace` | same but for the table |

`is_start`:

| Field of `IsStart` | By | Lemma | macOS |
|---|---|---|---|
| `is_new`, `is_ready`, `no_stores`, `has_no_stack`, `none_leaving` | `program` | By the definition of `first_with` | same |
| `has_bytes` | trusted | `Starts.holds_bytes` | same |
| `has_code`, `code_is_fixed`, `writable_is_loaded` | `program` | From `holds`, `image_is_loaded`, `is_writable` | same |
| `requests_are_not_run` | `kernel` | `no-piece-runs`, with `is-map` | same frame |
| `placement`, `statics`, `is_initial` | `loaded`, `runtime_routines` | `has_first_memory` over the process's own `mapped_of`, as x86-64 has it. macOS invents an image, and needs a bound on the strings for it. Here the strings stay where Linux put them | no |
| `prepares` | `start` | The strings: `keeps_first_stack` and `finds_strings`, with `has_strings` of `loaded`. The claim: `linux_routines`. The pointers and tables: `Prepared.antt` of `arm64_backed` | same frame |

### `prepares`, field by field

It is proved by run 52151184336 at `b0a5b0ccf3`: `linux_start_test`, and `arm64_backed_test` for the part that any system shares. That part passed for macOS too, in 52151189470. x86-64's `Prepare.antt` proved `Prepares` for any chip, but for how a call looks: that is now `Preparing.antt` of `linux_routines`, with the calls as a parameter. From the claimed stack to `main` it is `Prepared.antt` of `targets/cpu/arm64/backed`, for any system. `../start` has ARM64 Linux's own part: the two first words, what the start's calls ask for, and `prepares` in `Prepared.antt`.

It takes the build's contract (`HasCodeOf`), `Starts` and `IsLoaded`, and that the source is safe. The real case is always the first program that the tests start: "hello" on ARM64 Linux, with an 8 MB limit.

What the shared proof takes (`CanPrepare`):

| Field | By | From what | A real case that meets it |
|---|---|---|---|
| `follows` | theory | `arm64_follows` | any program |
| `answers`: 99, 97, 14, 13 | `answers-start` | `kernel_by` gives the record, and `MeansHere` of each of the four is proved beside it | the start makes all four |
| `has_code`, `holds_image`, `image_is_fixed` | `backed` | `IsBacked`, `IsGiven.holds`, `image_is_loaded` | the text and constants that Linux mapped |
| `start` | `routines` | The runtime's contract, as `arm64_linux_routines` takes the routines from it. Its two first words by `keeps_first_stack` | `_start` in our file |
| `is_at` | `start`, `process` | `Starts.pc` is the file's entry, and `keeps_first_stack` leaves the processor 8 bytes on | the same |
| `action`, `text_is_loaded` | `routines`, `loads` | the runtime's contract; `IsLoaded.image` | the action for SIGPIPE, which the kernel reads |
| `has_settings`, `has_bounds` | `loads` | `HasSegments`: both lie in the writable segment | the 112 and 48 bytes there |
| `has_sizes` | shared | `can_link` | |
| `end`, `has_strings` | `loaded` | `path_end`, `has_strings`, green in run 52135101191 at `f4ef5d522c`, over `finds_strings`, which that run proves too | `./hello` with one argument |
| `has_room` | `process` | `tops` and `claims_from`, with `most` = `max_stack`, which is `largest_stack`, the most that the model of Linux allows. The room ends at SP, which `Starts.has_stack` puts below `user_end` | 8 MB below the seen top |
| `has_clock`, `looks_up` | `looks-for-none` | `has_clock` is `wants_clock wanted`. ARM64 Linux reads a clock by a call, so `RecordsClock` is no code there, and the start does nothing either way | a program that reads the clock, and one that doesn't |

What it asks back once the claim has succeeded (`CanFinish`, `IsFinal`), and what `Then` = `IsPreparedIn host layouts` needs:

| Field | By | From what | A real case that meets it |
|---|---|---|---|
| the place, `IsClaimed` | `arm64_backed` | `is-claimed`. The size is at most what the source's configuration says, by `usual-fits` | 8 MB asked and granted |
| the byte above the stack | `loaded`, `arm64_backed` | `main`'s stack ends at SP, since Linux's start never moves it. `also_written` is the byte at SP, the first of `argc`, which is loaded from the start. So nothing comes with the claim but the stack (`System.above` is 0) | every program |
| `entries`, `listed` | shared | `all_entries`, `has_entries_for` | |
| `fills` | shared | `makes_tables`, as macOS's `fills-tables` | a program with a static |
| `holds_image` after the tables | shared | `makes_tables` keeps it | |
| `placement`, `statics`, `is_initial`, `is_first` | shared | `has_first_memory`, `statics_are_held` | |
| `loaded` | shared | `is_loaded` | |
| `begins` | shared, `routines` | `main_begins`, `calls_main` over `kernel_by` | `main` starts with its stack |

## The relation: `Matches` and `Agrees`

At the start: `StartsMatching`. Then an instruction of the program's keeps it, or a piece.

| Field | At the start | Kept by a piece | macOS |
|---|---|---|---|
| `ready`, `is_running`, `alone`, `drained`, `goes_on`, `is_alive`, `trace`, `ledger` | `first_with`, `Starts.is_new` | `MachineDoes`: the records of `serving` name each field that changes | same |
| `bytes` | the same memory | `Does`, and `kernel_fills` for a reply | same |
| `readable`, `writable`, `low` | `is_readable`, `is_writable` | The third field of `Does.maps_pages` and `moves_pages`; `claimed_is_stack` of `process` | same but for the bound |
| `writable_loaded` | `is_writable` | It never changes | same |
| `loaded_stays` | nothing is mapped | `AreFree`, since a loaded address has a page; `claimed_is_free` of `process` | same but for `leaving` |
| `can_unmap` | nothing is mapped | the records of `serving` | same but for `leaving` |
| `leaving` | nothing is leaving | `Does.discards_bytes` changes no page | no: macOS discards nothing |
| `holds` | `IsGiven.holds` | `serving`: `Served.returns`, `GoesOn` and `IsReplied` have it | no |
| `image_is_loaded` | `IsGiven` | It never changes | same |
| `unclaimed` | `claims_from` of `process`, `has_room`, `is_elsewhere` | Only bytes and registers change before the claim | no: Linux grows its stack |
| `ignores_pipes` | `is_set_up` is false | `Does.sets_signals`. No service sets it back | same |
| `limit` | `has_limit` | It never changes | same |

Left out of macOS's relation, since no piece of Linux's needs it: `binds`, `apart`, `off_room`, `room`, `deep`, `sp_aligned`, `errno_word`, `takes_traps`.

## Inside a piece

| Statement | What it stands on | macOS |
|---|---|---|
| `SoundPermits` | `IsSound`, field by field in order; `probe_is_between` of `process` for the claim | one proof for each service |
| `MachineDoes` | One case of `KernelStep` for each of `Does`. Two facts of `Does` come from `serving` at `8571225826`: that an unmapped part starts at a page, by `answers-unmap` from `AreItsPages`, and that a move doesn't shrink, by `answers-remap` from `AsksToGrow`. Both are green in run 52133818645, on the tree of `8571225826`. For the claim `claimed_has_bytes`, `claimed_is_free`, `claimed_holds_bytes` | one proof for each service |
| `Sleeps`, `Ends`, `Requests`, `IsReplied`, `Copies` in `Machine.antt` | `KernelStep` alone. They name no system, processor or process | could use the same |
| `RequestsHaveRows` | It asks that the row accepts what the request shows, `(request_for it …).sent`, since `MayReply` looks at that. Until `673bdb2f5f` it said `sent_from` instead, which has a report's list of buffers too. `transfer_asked` and `linux_calls` look a name up in the same list, and `allows` has asked for `accepts`. This crate proves it, as macOS's `Asks.row-is-named` | same frame |
| `IsReplied.result_fits`, `moves_pages`' first premise | `serving`, green in run 52130155504 at `efae95fc80` | |
| `does-its-service`, `goes-on`, `takes-the-reply` | `serving`, green in run 52133818645, on the tree of `8571225826`. `does-its-service` has the claim of the stack too, with `probe_goes_on` and `probe_claims` of `process`. | |

## Which real case applies each lemma that is green

| Lemma | Run | Applied |
|---|---|---|
| `claims_from` | 52128642253 | `Agrees.unclaimed` at the start |
| `probe_is_between` | same | `SoundPermits`, with `claims_once` |
| `probe_claims`, `probe_has_no_row` | same | `serving`'s case for the claim, `answers-claim` |
| `claimed_is_stack` | same | `readable` and `writable` after the claim |
| `claimed_has_bytes` | same | `bytes` after the claim |
| `claimed_is_free` | same | `KernelStep.grants_stack`, by `Unclaimed.is_elsewhere`. **It was true and useless before:** it asked that the strings weren't on the stack |
| `claimed_holds_bytes` | same | `KernelStep.grants_stack` |

## What both systems could share

- **Word for word, but for the model of a process:** `Beside.antt`, and `Stands`. Of macOS's `Runs.antt` all but the phase before the machine starts, which Linux doesn't need.
- **Naming no system at all:** `StandsFor`, `nothing`, `first_with`, `IsWithin`'s fields, and all of `Machine.antt`.
- **A new thread's region and the descriptors** (`starts-are`, `has-descriptors` in `cpu/arm64/backed`): of any system, so macOS takes them as they are once its region rule is the code's.
