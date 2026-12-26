# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""How compile.py builds what a program has of C and Rust, as ../../../bazel/foreign.bzl does on x86-64.

Each job is a command, by the path of what it writes. Its paths are below the workspace. A command of the Rattle
compiler begins with a step, and any other with one of `TOOLS`.
"""

from pathlib import PurePath

PROCESSOR = "aarch64-linux-gnu-"
GCC = PROCESSOR + "gcc"
AR = PROCESSOR + "ar"
TOOLS = (GCC, AR, "rustc")

PROBES = "-fstack-clash-protection"
# ARM64's small model reaches as far as this does on x86-64.
WITHOUT = ("-mcmodel=medium",)


def file_of(label):
    """The path of a target below its workspace."""
    return label.removeprefix("//").replace(":", "/").lstrip("/")


def ours(labels):
    """Without the libraries that Bazel's own rules add."""
    return [label for label in labels or [] if not label.startswith("@")]


class Foreign:
    def __init__(self, rules, scripts, built, write, jobs, objects_of):
        """`write(path, text)` makes a file. `objects_of(crate)` has the words that name a crate and all its objects."""
        self.rules = rules
        self.scripts = scripts
        self.built = built
        self.write = write
        self.jobs = jobs
        self.objects_of = objects_of
        self.rust = {}
        self.waits = {}  # the files that a job needs and doesn't name, by what it writes

    def path(self, label, suffix=""):
        return self.built + file_of(label) + suffix

    def _all(self, visit, labels):
        files, options = [], []
        for label in ours(labels):
            more_files, more_options = visit(label)
            files += [it for it in more_files if it not in files]
            options += [it for it in more_options if it not in options]
        return files, options

    def objects(self, rule, name, probes):
        """Compiles the C files of a rule. Another rule may have made the object."""
        made = []
        for source in rule.get("srcs") or []:
            if source in self.rules:
                made.append(self.imports(source))
            elif source.endswith(".c"):
                output = self.path(name, "." + PurePath(file_of(source)).stem + ".c.o")
                options = [it for it in rule.get("copts") or [] if it not in WITHOUT] + ([PROBES] if probes else [])
                self.jobs[output] = [GCC, "-c", "-fPIC", *options, "-I.", "-o", output, file_of(source)]
                made.append(output)
        return made

    def c(self, label):
        """The files that a C target adds to a link, and the options."""
        rule = self.rules[label]
        if rule["kind"] == "rust_static_library":
            library, files, options = self.rust_file(label, "staticlib", ".a")
            return [library, *files], options
        files, options = [], list(rule.get("linkopts") or [])
        if rule["kind"] == "cc_library":
            files = self.objects(rule, label, probes=True)
            if files and not rule.get("alwayslink"):
                archive = self.path(label, ".a")
                self.jobs[archive] = [AR, "rcs", archive, *files]
                files = [archive]
        more_files, more_options = self._all(self.c, rule.get("deps"))
        return files + more_files, options + more_options

    def imports(self, label):
        """The object with a program's import table."""
        output = self.path(label, ".o")
        names, objects = self.objects_of(self.rules[label]["crate"])
        self.jobs[output] = ["imports", *names, "--output", output, *objects]
        return output

    def shims_below(self, crate, found):
        rule = self.rules[crate]
        for below in rule.get("deps") or []:
            self.shims_below(below, found)
        if rule.get("shims"):
            found.setdefault(self.rules[rule["shims"]]["deps"][0])
        return found

    def rust_library(self, label):
        """Its file, the folders of what it needs, and the C code that it brings."""
        if label not in self.rust:
            rule = self.rules[label]
            externs, folders, files, options = self.externs(rule.get("deps"))
            more_files, more_options = self._all(self.c, rule.get("link_deps"))
            source = rule["srcs"][0]
            root = self.path(source, ".rs") if source in self.rules else file_of(source)
            name = PurePath(file_of(label)).name
            folder = self.path(label, ".rust")
            output = f"{folder}/lib{name}.rlib"
            self.jobs[output] = self.rustc(rule, "rlib", root, output, ["--crate-name", name, *externs])
            self.rust[label] = output, [folder, *folders], files + more_files, options + more_options
        return self.rust[label]

    def externs(self, labels):
        words, folders, files, options = [], [], [], []
        for label in ours(labels):
            output, below, more_files, more_options = self.rust_library(label)
            words += ["--extern", f"{PurePath(file_of(label)).name}={output}"]
            folders += [it for it in below if it not in folders]
            files += [it for it in more_files if it not in files]
            options += [it for it in more_options if it not in options]
        return words + ["-Ldependency=" + it for it in folders], folders, files, options

    def rustc(self, rule, kind, root, output, words):
        edition = rule.get("edition") or "2024"
        target = ["--target", "aarch64-unknown-linux-gnu", f"-Clinker={GCC}"]
        return ["rustc", *target, "--crate-type", kind, "--edition", edition, "-Awarnings", "-o", output, root, *words]

    def rust_file(self, label, kind, suffix):
        """An executable or a C library, and what a link of the library needs too."""
        rule = self.rules[label]
        output = self.path(label, suffix)
        source = rule["srcs"][0]
        libraries, words = list(rule.get("deps") or []), []
        root = file_of(source)
        if self.rules.get(source, {}).get("kind") == "_image_root":
            # It names the import table, and the crates with the shims.
            made = self.rules[source]
            root = self.path(source, ".rs")
            self.write(root, self.scripts[file_of(source) + ".rs"])
            libraries = list(self.shims_below(made["crate"], {}))
            if made.get("imports"):
                table = self.imports(made["imports"])
                words = [f"-Lnative={PurePath(table).parent}"]
                self.waits[output] = [table]
        externs, _, files, options = self.externs(libraries)
        more_files, more_options = self._all(self.c, rule.get("link_deps"))
        files, options = files + more_files, options + more_options
        # These come after rustc's own libraries, which the linker searches only for what is missing by then. GCC's code
        # may call libgcc for an atomic operation, and its stack guard is in the loader's library, which `-lc` brings.
        linked = [f"-Clink-arg={it}" for it in [*files, *options, "-lgcc", "-lc"]] if kind == "bin" else []
        self.jobs[output] = self.rustc(rule, kind, root, output, ["--crate-name", "image", *externs, *words, *linked])
        return output, files, options

    def image(self, label):
        rule = self.rules[label]
        if rule["kind"] == "rust_binary":
            return self.rust_file(label, "bin", ".image")[0]
        output = self.path(label, ".image")
        files, options = self._all(self.c, rule.get("deps"))
        shared = ["-shared"] if rule.get("linkshared") else []
        own = self.objects(rule, label, probes=False)
        self.jobs[output] = [GCC, *shared, "-o", output, *own, *files, *(rule.get("linkopts") or []), *options]
        return output
