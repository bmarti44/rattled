# What the join for ARM64 Linux takes, and from whom

*By the Rattled project.*

**`ProgramsRun` says nothing about a program yet, though it is proved.** It takes two premises that nothing gives:

- `IsLow` is false for every program. It says `user_end + 4096 ≤ 2 ^ 47`, and `user_end` is 2^48. It goes with piece 6.
- `IsGiven` is what the backend, the linker and the runtime's start have to give. Nothing gives all of it for a file yet.

Every name in the first column is in [specs](specs). What stands under "By" is from reading, but for the rows that name a run. **F's own proofs are green** in run 52136121720: `SoundPermits`, `MachineDoes`, `RequestsHaveRows`, `MatchesStands`, `OwesInstructions`, `OwesPieces`, `FollowersRun` and `StartsMatching`, over the five of `Machine.antt`. They take the premises below, and `IsLow` is false. "macOS" says whether macOS's `join` has the same statement, so that the two could share it later.

Authors: **7, 3, 4, `stubs`** aaf6b9dee27e97acf · **D, D2, `IsBacked`** aab02014b19f830fd · **E, `Machine.antt`** ad83673ced4806532 · **H, 8, 9, `prepares`, F** a64533a10e1555fc8 · **K** a4e43e9077dd539e4 · **G** (inputs, regions, refusals, `mapped_of`) a341fd639e6de4fde · **6** the change of every `2 ^ 47` · **shared** `runtime_routines`, and what macOS's `join` proves without naming macOS

## Premises with no proof in sight

| Premise | What is missing | State |
|---|---|---|
| `IsLow`, in `ProgramsRun`, `OwesPieces`, `MachineDoes` | It is false: `user_end` is 2^48 | Piece 6 removes it. `KernelStep.grants_pages`, `moves_pages` and `MayRemap.stays_low` have to say `user_end` |
| `stubs` for ARM64 Linux, as macOS's `program/lemmas/Stubbed.antt` | Written as one lemma, `has-stubs` in `targets/aarch64-linux/routines/lemmas/Stubbed.antt`. From reading, `IsBacked`, the host, `same-kernel` and G's `has_regions` give all that it takes but three things about the build: no foreign code, and the two `CallOnly`. Each call that a program may name has a routine that asks Linux, since the runtime's contract refuses only what its list lacks | aaf6b9dee27e97acf; `IsBacked` aab02014b19f830fd |
| `IsBacked` for ARM64 Linux | `HasCodeOf` is every ARM64 target's (`cpu/arm64/loading`). macOS's `loaded/{OfArm64,Backend}` and `join/Backed` make `IsBacked` of it, and name macOS in few places | aab02014b19f830fd, with D2. It waits for macOS's `join` on `main` |
| `IsCompiledFrom` for a file, from `ProgramsRun` | macOS's `program/lemmas/{Theorem,Verified}.antt` | a4e43e9077dd539e4, after macOS's recheck |

## The theorem: `IsGiven` and `ProgramsRun`

| Premise | By | Lemma | macOS |
|---|---|---|---|
| `starts` | trusted | `Starts` | its own |
| `is_linux.kernel` | 7 | For the first host by `linux_host`. For each build by `same-kernel` (proved, run 52129169972 at `e277b01a5`) from `HasSameCode.bytes` | no: there a list of routines says where the pieces are |
| `is_linux.calls` | F | `linux_host`, by `refl` | same, with `macos_calls` |
| `has_limit` | F | `Starts.has_limit`, by the host's definition | same |
| `most`, `is_most` | 8 | `max_stack` is below `largest_stack` | no |
| `has_room` | H, 8 | The host is defined so. 8 has to show that the runtime's lowest probe isn't below `lowest_probe` | no |
| `holds` | D, D2 | D's `cannot_change` gives the rights. D2 has the bytes from `IsLoaded.image` and `text_is_held`. D2 is in work | `first-holds` |
| `image_is_loaded` | D2 | By the definition of `loaded_first` | same |
| `is_readable`, `is_writable` | D, F | The file: `HasSegments`, and `Starts.fits` for the end. The stack: `Starts.is_stack`, `has_stack` | same but for the bound |
| `is_elsewhere` | F | `Starts.stack_is_above`, `is_whole` | no: there nothing is loaded on the stack's free part |
| `layouts` | shared | macOS's `Backed.layouts`, over `mapped_of` of G | same |
| `are_linked` | see below | | same |
| `is_start` | see below | | same |
| `StandsFor new old` | shared | macOS's `program/lemmas/Theorem.antt`: `stands`, for a pruned program | same |
| `ORDERS_LOADS ≡ false` | the build | `refl` in a plain build. A build with `--define=loads=ordered` gets no theorem | no |

`are_linked`, for each place of the stack:

| Field of `IsLinked` | By | Lemma | macOS |
|---|---|---|---|
| `implements` | the backend, 6 | `IsBacked.implements`, from `arm64_implements`. It speaks only of memory below 2^47 until piece 6 | same |
| `stubs` | 3, 4, shared | The shared `does_map`, `does_unmap`, `does_remap` and `does_report` over 3's `linux_has_kernel`. Wait and wake: 3's `Futexes`. Calls and exit: 4. The whole: aaf6b9dee27e97acf | same frame |
| `is_laid_out`, `region_fits` | shared | `is_laid_out`, `regions-fit`, with `Fits` | same |
| `is_x86`, `same_calls` | the backend | `IsBacked.is_for_target`, `has_calls` | same |
| `ignores_refusals` | G | `rows_ignore_trace`, in `linux_routines` | same but for the table |

`is_start`:

| Field of `IsStart` | By | Lemma | macOS |
|---|---|---|---|
| `is_new`, `is_ready`, `no_stores`, `has_no_stack`, `none_leaving` | F | By the definition of `first_with` | same |
| `has_bytes` | trusted | `Starts.holds_bytes` | same |
| `has_code`, `code_is_fixed`, `writable_is_loaded` | F | From `holds`, `image_is_loaded`, `is_writable` | same |
| `requests_are_not_run` | 7 | `requests-are-not-run`, with `is-map` | same frame |
| `placement`, `statics`, `is_initial` | G, shared | `has_first_memory` over the process's own `mapped_of`, as x86-64 has it. macOS invents an image, and needs a bound on the strings for it. Here the strings stay where Linux put them | no |
| `prepares` | 9, 8, G, `prepares` | The strings: `keeps_first_stack` and `finds_strings`, with G's `has_strings`. The claim: 8. The pointers and tables: x86-64's and macOS's `Prepared` | same frame |

Two things `prepares` has to show besides: that a claim that succeeded leaves 16 bytes between the file and SP (`Mapped.also_written` has size 0 otherwise), and that the machine runs the two first words, which `keeps_first_stack` says of `arm64_program`.

### `prepares`, field by field

`Prepare.antt` of x86-64's `runtime_theory` proved `Prepares` for any chip, but for how a call looks. Its shared part is written as `Preparing.antt` of `linux_routines`, with that as a parameter. **No run has proved it.** Of ARM64's part, `../start` has the two first words and what the start's calls ask for. The real case is always the first program that the tests start: "hello" on ARM64 Linux, with an 8 MB limit.

What the shared proof takes (`CanStart`):

| Field | By | From what | A real case that meets it |
|---|---|---|---|
| `follows` | theory | `arm64_follows` | any program |
| what a call asks for: 99, 97, 14, 13 | 3, `prepares` | `linux_has_kernel` for the record. The four services aren't in its `Wants`, so `MeansHere` of each is still to prove | the start makes all four |
| `overflows` | 3 | `linux_has_kernel.overflows` | a limit of 16 KB, where the start gives up |
| `has_code`, `holds_image`, `image_is_fixed` | D2 | `IsBacked`, `IsGiven.holds`, `image_is_loaded` | the text and constants that Linux mapped |
| `start` | 3 | The runtime's contract, as `arm64_linux_routines` takes the routines from it. Its two first words by `keeps_first_stack` | `_start` in our file |
| `is_at` | 9, D | `Starts.pc` is the file's entry, and `keeps_first_stack` leaves the processor 8 bytes on | the same |
| `action`, `text_is_loaded` | 3, D | the runtime's contract; `IsLoaded.image` | the action for SIGPIPE, which the kernel reads |
| `has_settings`, `has_bounds` | D | `HasSegments`: both lie in the writable segment | the 112 and 48 bytes there |
| `has_sizes` | shared | `can_link` | |
| `end`, `has_strings` | G | `path_end`, `has_strings`, green in run 52135101191 at `f4ef5d522c`, over `finds_strings`, which that run proves too | `./hello` with one argument |
| `has_room` | H | `tops`, with `most` = `max_stack`: the runtime's lowest probe is `lowest_probe` itself. The bound on SP is 2^47 until piece 6 | 8 MB below the seen top |
| `can_look_up`, `if_no_clock` | none | ARM64 Linux reads its clock by a call, so `has_clock` is false. They are x86-64's, and become a parameter | |

What it asks back once the claim has succeeded (`CanFinish`, `IsFinal`), and what `Then` = `IsPreparedIn host layouts` needs:

| Field | By | From what | A real case that meets it |
|---|---|---|---|
| the place, `IsClaimed` | `prepares` | As macOS's `is-claimed`. The size is at most what the source's configuration says | 8 MB asked and granted |
| the 16 bytes: `gap_below end sp ≡ 16` | `prepares` | The claimed pages are free up to SP and hold at least 16 bytes, and the file's last byte is loaded. So the file ends 16 bytes below SP or further | a file far below the stack. The other case is a file right under SP, where the claim fails |
| `entries`, `listed` | shared | `all_entries`, `has_entries_for` | |
| `fills` | shared | `makes_tables`, as macOS's `fills-tables` | a program with a static |
| `holds_image` after the tables | shared | `makes_tables` keeps it | |
| `placement`, `statics`, `is_initial`, `is_first` | shared | `has_first_memory`, `statics_are_held` | |
| `loaded` | shared | `is_loaded` | |
| `begins` | shared, 3 | `main_begins`, `calls_main` over `linux_has_kernel` | `main` starts with its stack |

Two of these can't be written before others are done: everything from `IsBacked` (D2), and the bound on SP (piece 6). The shared proof needs neither.

## The relation: `Matches` and `Agrees`

At the start: `StartsMatching`. Then an instruction of the program's keeps it, or a piece.

| Field | At the start | Kept by a piece | macOS |
|---|---|---|---|
| `ready`, `is_running`, `alone`, `drained`, `goes_on`, `is_alive`, `trace`, `ledger` | `first_with`, `Starts.is_new` | `MachineDoes`: E's records name each field that changes | same |
| `bytes` | the same memory | `Does`, and `kernel_fills` for a reply | same |
| `readable`, `writable`, `low` | `is_readable`, `is_writable` | The third field of `Does.maps_pages` and `moves_pages`; H's `claimed_is_stack` | same but for the bound |
| `writable_loaded` | `is_writable` | It never changes | same |
| `loaded_stays` | nothing is mapped | `AreFree`, since a loaded address has a page; H's `claimed_is_free` | same but for `leaving` |
| `can_unmap` | nothing is mapped | E's records | same but for `leaving` |
| `leaving` | nothing is leaving | `Does.discards_bytes` changes no page | no: macOS discards nothing |
| `holds` | `IsGiven.holds` | E: `Served.returns`, `GoesOn` and `IsReplied` have it | no |
| `image_is_loaded` | `IsGiven` | It never changes | same |
| `unclaimed` | H's `claims_from`, `has_room`, `is_elsewhere` | Only bytes and registers change before the claim | no: Linux grows its stack |
| `ignores_pipes` | `is_set_up` is false | `Does.sets_signals`. No service sets it back | same |
| `limit` | `has_limit` | It never changes | same |

Left out of macOS's relation, since no piece of Linux's needs it: `binds`, `apart`, `off_room`, `room`, `deep`, `sp_aligned`, `errno_word`, `takes_traps`.

## Inside a piece

| Statement | What it stands on | macOS |
|---|---|---|
| `SoundPermits` | `IsSound`, field by field as the phase's plan lists them; H's `probe_is_between` for the claim | one proof for each service |
| `MachineDoes` | One case of `KernelStep` for each of `Does`. Two facts of `Does` come from E at `8571225826`: that an unmapped part starts at a page, by `answers-unmap` from `AreItsPages`, and that a move doesn't shrink, by `answers-remap` from `AsksToGrow`. Both are green in E's run 52133818645, on the tree of `8571225826`. For the claim H's `claimed_has_bytes`, `claimed_is_free`, `claimed_holds_bytes` | one proof for each service |
| `Sleeps`, `Ends`, `Requests`, `IsReplied`, `Copies` in `Machine.antt` | **E's author.** `KernelStep` alone. They name no system, processor or process | could use the same |
| `RequestsHaveRows` | It asks that the row accepts what the request shows, `(request_for it …).sent`, since `MayReply` looks at that. Until `673bdb2f5f` it said `sent_from` instead, which has a report's list of buffers too. `transfer_asked` and `linux_calls` look a name up in the same list, and `allows` has asked for `accepts`. **F** proves it, as macOS's `Asks.row-is-named` | same frame |
| `IsReplied.result_fits`, `moves_pages`' first premise | E, green in run 52130155504 at `efae95fc80`. F found both missing | |
| `does-its-service`, `goes-on`, `takes-the-reply` | E, green in run 52133818645, on the tree of `8571225826`, the claim of the stack too. `does-its-service` has the claim of the stack too, with `probe_goes_on` and `probe_claims` of H. `words-run` takes `IsUserAddress` up to `user_end`, which is false until piece 6 | |

## Which real case applies each lemma that is green

| Lemma | Run | Applied |
|---|---|---|
| H's `claims_from` | 52128642253 | `Agrees.unclaimed` at the start |
| `probe_is_between` | same | `SoundPermits`, with `claims_once` |
| `probe_claims`, `probe_has_no_row` | same | E's case for the claim, `answers-claim` |
| `claimed_is_stack` | same | `readable` and `writable` after the claim |
| `claimed_has_bytes` | same | `bytes` after the claim |
| `claimed_is_free` | same | `KernelStep.grants_stack`, by `Unclaimed.is_elsewhere`. **It was true and useless before:** it asked that the strings weren't on the stack |
| `claimed_holds_bytes` | same | `KernelStep.grants_stack` |

## What both systems could share

- **Word for word, but for the model of a process:** `Beside.antt`, and `Stands`. Of macOS's `Runs.antt` all but the phase before the machine starts, which Linux doesn't need.
- **Naming no system at all:** `StandsFor`, `nothing`, `first_with`, `IsWithin`'s fields, and all of `Machine.antt`.
- **Over the host's image and `mapped_of`:** `IsBacked`, `Fits`, `IsClaimed`, `layouts`, `are-linked`, without macOS's page of functions.
