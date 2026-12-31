# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""What lldb prints of a process that has just crashed: each thread's registers and stacks, the code there, and its memory's map.
`crash FILE` also writes the memory to FILE."""
import lldb


def crash(debugger, command, result, internal):
    def say(line):
        found = lldb.SBCommandReturnObject()
        debugger.GetCommandInterpreter().HandleCommand(line, found)
        print(f"(lldb) {line}\n{found.GetOutput() or ''}{found.GetError() or ''}", flush=True)

    process = debugger.GetSelectedTarget().GetProcess()
    print("CRASH", process.GetSelectedThread().GetStopDescription(400), flush=True)
    chosen = process.GetSelectedThread()
    frame = chosen.GetFrameAtIndex(0)
    at = {name: frame.FindRegister(name).GetValueAsUnsigned() for name in ("pc", "lr", "sp", "x4", "x15", "x16", "x17")}
    say("thread info")
    say("register read --all")
    say(f"disassemble --start-address {at['pc'] - 400:#x} --count 140")
    say(f"disassemble --start-address {at['lr'] - 80:#x} --count 40")
    for name in ("sp", "x4"):
        say(f"memory read --size 8 --format x --count 400 --force {at[name]:#x}")
    for name in ("pc", "sp", "x4", "x15", "x16", "x17"):
        say(f"memory region {at[name]:#x}")
    for thread in process:
        process.SetSelectedThread(thread)
        say("thread backtrace --count 60")
        say("register read")
    process.SetSelectedThread(chosen)
    say("memory region --all")
    say("image list")
    say(f"process save-core --style modified-memory {command.strip()}")


def __lldb_init_module(debugger, _):
    debugger.HandleCommand("command script add --function crash.crash crash")
