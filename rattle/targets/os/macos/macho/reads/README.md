# What macOS makes of our executable

`targets/os/macos/macho` writes the file, and `targets/os/macos/process` is what we trust macOS to do with one. This crate has
no code, only the proof that joins the two. Its statements are in `specs/Reads.antt`:

- `ReadsAsMeant`: the loader reads the file as the executable that the writer was asked for.

## What is still open

Whoever proves the theorem about a whole program has to show two things that nothing here promises:

- **The model knows each imported function.** macOS starts a program only if it finds every function by its name, and the model of
  a process has a list of those that it knows. The writer takes any names. With a name that isn't on the list, no process satisfies
  `Starts`, and a theorem about a started program says nothing. The runtime chooses the imports, so that is the place to show it.
- **The entry is in the code.** The writer leaves that to its caller, who has it from the linker.

A file with functions of another library is outside all of this, since the model takes only libSystem's. That macOS accepts the
signature is assumed.
