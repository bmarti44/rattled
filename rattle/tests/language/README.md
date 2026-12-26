# Tests of the language

<!-- Changed by the Rattled project: closures in a constant, what a constant may read, and which borrowed constants are kept. -->

Most of these programs have `proved = False`, so they get no verdict. [The proof generator's README](../../compiler/proving/proof-terms/README.md) lists what proofs don't support yet.

Outside the Rust dialect, a range's bounds are preconditions. So in a crate with no proofs a bad range is undefined, and doesn't panic.

## A `dyn`'s hidden type

If a method is `final`, names `Self` again, takes it by value, or names an associated type that the `dyn` leaves open, the call gives the hidden type a name that can't be written:

```
let copy = shape.clone();                       // on the stack, at its real size
let kept: Box<dyn Shape + 'a> = Box::new(copy); // a `dyn` again
```

That type meets the `dyn`'s bounds. It exists from the call to the end of that branch or body, so it leaves only as a `dyn`.

Each call has its own, except that one body's calls by `&self` on its own immutable `&dyn` or `Box<dyn>` variable share one. So `a.eq(&a.clone())` is fine, and `a.eq(&b.clone())` is a type error. That type can also exist earlier, from any point after the variable gets its value. So `let copy = if wanted { Some(a.clone()) } else { None };` is fine too, and the stack has room for `copy` in both arms. If `a` is a `&&dyn` or a `&Box<dyn>`, `*a` is then read on the arm without the call too, so unsafe code has to keep it alive.

An `async` body has no stack to keep the type on. There a call that gives a future boxes it, as a `Pin<Box<dyn Future>>`, so an `async` method can be awaited through a `dyn`. The future has to be `Drop`, so outside the dialect its trait declares `-> impl Future<Output = T> + Drop`. Any other value of the type is an error. A constant can't make such a call. The `dyn`'s arguments have to be known by then, and hold no closure. A function with such a call is left to the baseline generator in every build, so keep hot loops out of it.

## Const parameters

A const parameter is a `bool`, a `char` or an integer of up to 64 bits. Past type checking its argument is only a `usize` that holds the value's bits. A clause sees an `ℤ` for a signed one and a `Bool` for a `bool`, and can't name an `isize` one yet. No proof is generated for reading a `char`, or for an argument of more than 32 bits, such as a negative `i64`, in a field, an impl's header, a closure or a static.

## Constants

The compiler computes a constant by running its MIR in the interpreter, for x86-64. A fault or an abort is a compile error. So is writing to a static, reading a pointer as a number, or keeping a pointer to a temporary. A `const` block whose value isn't `Copy` may keep one to a temporary with no bytes. Only a static may read a static whose type can hold a cell, even a plain field of it, and not in a `const` block, a length or a const argument. A field of an associated type counts as a cell there, and another crate's private static counts as holding one unless it is plain data. That misses `thread_local!`'s `const`, which runs at first use, and so can see a later write. Taking a static's address doesn't need its value, so statics can point to each other.

A computed constant owes no goals, so in it a call of a function that has a `requires` needs `unsafe`, even in a proved crate. Proofs learn nothing from that function's `ensures` either. In a static, a private constant, or one in a trait or its impl, building or changing a value of a type with a ghost field or an `impl Owns` needs it too.

It can drop a value, unless that runs a `drop` with a body.

If computing it runs another crate's `const fn` or `drop`, or needs the layout of another crate's type, the crate's rule needs `const_eval = True`. All of its steps then wait for its dependencies' codegen interfaces, and rerun when one changes. Without it, a constant that needs only a layout still works, unless it is a scalar, follows a raw pointer or calls a `drop`.

A borrowed constant moves to a static if its function needs that to pass borrow checking. In a function with a raw pointer or a `NonNull` in its body, so does each one whose value is sure. Arithmetic is sure if its result fits and each operand is a literal or a named number, as in `&(N + 1)` or `&-N`, but not in `&(1 + 2 + 3)`, `&(PAIR.0 + 1)` or `&-(N as i32)`. There, give the value a name, as in `const SUM: u32 = 1 + 2 + 3;`, and borrow that. Also sure is a call that Rust keeps, if its arguments are: `1..=N`, `size_of`, `align_of`, `ptr::null`, `ptr::null_mut`, an integer's `min_value` and `max_value`, and `new` of `RawWaker` and `RawWakerVTable`. But a call of the library's that borrows its receiver by itself, as in `(1..=5).contains(&x)`, leaves that a temporary, if it gives nothing with a reference, a lifetime or a raw pointer, and runs no closure and no impl of yours. So do `println!("{}", size_of::<u8>())` and `assert_eq!(size_of::<u8>(), 1)`. A method of yours may keep a pointer, so its receiver is kept. A shift, any other call, what an `Index` impl of yours gives, 128-bit or float arithmetic, and a cast but to an integer type that fits aren't sure. Any other borrow may be a temporary, which needs no `const_eval` and is easier to prove.

A raw pointer to a temporary dangles once that is gone, also if another function made the pointer. So in a function that names no raw pointer itself, `(5..=6).keep()` leaves a temporary, though `keep` may give a struct of yours with a pointer to it. Write the borrow's type as `&'static T`, which gives a static or an error. In a `const` block, a borrow that is the block's value is kept too, even one of a call's result.

A raw pointer alone never keeps these:

- What a `ref` binding borrows, or a value with a cell, a destructor or a computed divisor, as in `&(10 / (1 + 1))`. Nor does it in Rust.
- A value with a generic parameter, or behind a `Deref`, as in `M.as_ptr()` for a `ManuallyDrop<[u8; 4]>`, what an `Index` impl of yours gives, arithmetic on anything but literals and named numbers, a block, or a constant `None` whose type has a cell or a destructor. Rust keeps those.

When a borrow is written directly in a constant's or a static's value, as in `&[Vec::new()]`, what it borrows gets a read-only static and is never dropped. That value's type can't hold a cell, a returned `impl Trait` or an `extern "Rattle"` type, nor an associated type in a struct whose private fields are another crate's. Under a field access or in a repetition, it can't have a destructor or another crate's private fields either, unless it is `Copy`. In a branch or a call's argument, after a statement or under an index, a borrow lasts only if it would in a function, and has no operator or cast. Otherwise give it a constant of its own.

In a function, a borrow of literals and constants can be `'static`. Each constant has to be `Copy`, or else have no cell, no destructor and no private field of another crate. Nor can its function pointer name a lifetime that it doesn't bind, as `fn() -> &'static str` does; write `const { &C }` there. The value can't name a generic parameter, as `&[N, 1]` and `&None::<T>` do. In a function with generic parameters, the type of a closure, an `async` block or a function's name counts as one too, even if it uses none. A constant that depends on such a type is refused, also in a `const` block. A value that holds a slice or `dyn` constant, or a borrow of a constant's part, needs a `const` block, as in `const { &[A, B] }` or `const { &[&K.0] }`. Moving `S::<I::Item>::K` to a static, as `as_ptr()` does, is refused with an error about a type that is too large. So is moving one whose impl needs a supertrait of a parameter's bound.
