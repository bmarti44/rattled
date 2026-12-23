# Breaking changes

What works in upstream's Rattle and works differently here, or not at all. Each entry says why, and how to adapt. Before 1.0, any release may have some. After it, they need a new major version.

| Since | What changed | Why | How to adapt |
|---|---|---|---|
| 0.1 | The folder `antt/mathlib` is gone: the translation of Lean's Mathlib and its translator | No build uses it, and it was more than half of the repository | Take the folder from [Anthropic's repository](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/antt/mathlib), and mount it beside AnTT's own libraries as before |
| 0.1 | A contract in a macro can't bind the macro's `$name` in a tuple or record pattern of a `let`, `λ` or `do`, as it already couldn't in a case | It made a new variable of that name, so the contract silently said nothing about the macro's argument | Give the parts new names, and compare them with `$name` |
| 0.1 | An impl of `DerefMove` is refused for every type outside of the library, also for a `&dyn A` of your own trait | The compiler may leave out calls of `deref` for such a type, so the program could do something else than it says | Implement `Deref`, and give the type a method of its own that moves the value out |
| 0.1 | In a `macro_rules!`, only the path of a module that starts with `$crate` or `crate` can follow `builtin # NAME`, or nothing | The compiler copies those tokens as if the caller had written them, so a macro could change the variables of its caller | Call one of the library's macros instead of `builtin #` |
| 0.1 | A tuple of 13 or more fields has no `Default` | It has none in Rust, so a call could run another method here than there, with no error | Write the values out, or use a struct with `#[derive(Default)]` |
| 0.1 | A malformed `#[ignore]` or `#[should_panic]` is refused, such as `#[ignore = 1]`, and so is an empty `()` after an attribute that takes nothing, as in `#[test()]` | Rust refuses them too. They could silently leave a test out | Write `#[ignore = "why"]`, `#[should_panic(expected = "text")]`, or the name alone |
| 0.1 | `#[inline]` stands once on a function, and takes `always`, `never` or nothing | Of two, the last one silently won, and `#[inline(always::junk)]` was read as `always` | Keep the one that you mean |
| 0.1 | The value of an attribute without effect, such as `#[doc = ..]`, is one literal or one macro call | `#[doc = !1]` and `#[doc = path::"text"]` were skipped unread, though they are no Rust | Write the literal alone |
| 0.1 | A tab or a line break in a `char` or byte literal has to be escaped | As in Rust | Write `\t`, `\n` or `\r` |
| 0.1 | Right after a `:` or a `+`, the words `spec`, `always`, `canceled`, `panics_only_if` and `total_if` are the name of a trait. So a clause can't follow a `+` that ends the bounds, as in `T: Copy + spec { .. }` | As in Rust, where a trait may have such a name | Leave out the last `+` |
| 0.1 | In a contract, the names of `λ a. λ x. t` count as those of `λ a x. t`, also through a `let`. So `x` is refused there if a parameter `x` has another position | They are one term. Such a name could stand where another parameter does, so the contract said something else than it seemed to | Give a helper's own names other names than the function's parameters |
