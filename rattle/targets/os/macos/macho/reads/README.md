# What macOS makes of our executable

`targets/os/macos/macho` writes the file, and `targets/os/macos/process` is what we trust macOS to do with one. This crate has
no code, only the proof that joins the two. Its statements are in `specs/Reads.antt`, `specs/Image.antt`, `specs/Table.antt` and
`specs/Program.antt`:

- `ReadsAsMeant`: the loader reads the file as the executable that the writer was asked for.
- `StartsAsMeant`: once macOS has started it, the image, the table of macOS's functions and the entry are where they belong.
- `LinkedAsMeant`: if the writer's file was made of the linker's, the process has the linker's whole image, as `HasImage` says it for
  each system, and the table is right after it.
- `KnowsImports`: the model knows each function that the runtime imports. If the runtime gets an import that the model lacks, this
  fails. Without it no process would satisfy `Starts`, and a theorem about a started program would say nothing.
- `ProgramAsMeant`: a program of ours starts at the first instruction of `Runtime::Start`, and its code finds each of the runtime's
  functions in the table. This is what a theorem about a whole program takes from here.

## What it leaves out

- All of this is of the process as it starts. That the table stays as it is while the program runs is for the proof about a whole
  program. Its page can only be read.
- The linker accepts a program whose start has no code. The runtime's has some, which that proof has to say.
- A file with functions of another library is outside all of this, since the model takes only libSystem's.
- That macOS accepts the signature is assumed.
