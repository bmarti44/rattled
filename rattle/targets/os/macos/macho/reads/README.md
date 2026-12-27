# What macOS makes of our executable

`targets/os/macos/macho` writes the file, and `targets/os/macos/process` is what we trust macOS to do with one. This crate has
no code, only the proof that joins the two. Its statements are in `specs/Reads.antt` and `specs/Image.antt`:

- `ReadsAsMeant`: the loader reads the file as the executable that the writer was asked for.
- `StartsAsMeant`: once macOS has started it, the image, the table of macOS's functions and the entry are where they belong.
- `LinkedAsMeant`: if the writer's file was made of the linker's, the process has the linker's whole image, as `HasImage` says it for
  each system, and the table is right after it.

## What is still open

Whoever proves the theorem about a whole program has to show three things that nothing here promises:

- **The model knows each imported function.** macOS starts a program only if it finds every function by its name, and the model of
  a process has a list of those that it knows. The writer takes any names. With a name that isn't on the list, no process satisfies
  `Starts`, and a theorem about a started program says nothing. The runtime chooses the imports, so that is the place to show it.
- **The entry is in the code, and at a multiple of 4.** The writer leaves that to its caller. Of a linked program, `HasImage` says
  which item starts there, and `CanLink`, which `link` promises, that there is one and that it is code.
- **The code looks for the table where it is.** That is where the image ends (`LocalsEnd`), and the program's code has to look there,
  for each function at its number in `imports`.

A file with functions of another library is outside all of this, since the model takes only libSystem's. That macOS accepts the
signature is assumed.
