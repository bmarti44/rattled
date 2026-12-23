<!-- Changed by the Rattled project: an impl with a name is used only where the name is written, and where it is refused. -->
# Named impls

A type has at most one default impl of a trait, next to the type or the trait. Any module of any crate may add impls that have names.

```rattle
pub impl PartialOrd for Point as ByX { .. }
pub impl Ord for Point as ByX { .. }
pub impl<T: Key> Key for T as Reversed { .. }
```

`app` proves a program with three orders from three crates. `errors` shows what is refused, and [named_impls](../../language/named_impls/src/main.rt) has the other forms.

## Declaring

- Impls in one module may share a name, if they have the same parameters, type and visibility. An impl takes its supertraits from its own name where it can.
- In a named impl, `Self` stands for the name wherever it can. So `Self::cmp` is its own, and `Point::cmp` is the default. `self.cmp(..)` could mean either, so it is an error.
- A bound may keep two default impls apart, as in `impl<T: Key> Show for T` and `impl Show for Point`. If a name meets that bound, generic code uses the first for `Point` too.
- So may a bound whose impl a type holds, unless the crate knows a name that could meet it. If a later crate's name does, a use that both impls fit is refused, unless one has no bounds and so wins. A use that gives a function both is refused if they are for a struct or an enum. Generic code uses the one that its types choose. Such a bound doesn't keep apart the impls of a trait that takes no names, unless its own trait takes none.
- A trait with a private supertrait takes names only in its own crate.
- Unsafe traits take no names. Nor do those that the compiler uses by itself, such as `Drop`, `Clone`, `Deref`, `Index` and `Fn`.

## Using

A named impl is used only where its name is written. A `use orders::ByX;` just brings the name into scope.

| Form | Meaning |
|---|---|
| `ByX::cmp`, `<ByX as Ord>::cmp` | One of its functions, constants or associated types. |
| `max::<ByX>(a, b)`, `Set<Reversed<ByX>>` | The parameter is `Point`, and the name meets each of its bounds that it can. It has to meet one, so `Vec<ByX>` is an error. |

A function or an impl can't be used where these would mix a name with a default, as when `T: Ord + PartialOrd` infers `Ord` from a `Set<ByX>`. Writing `f::<ByX>` meets both. That goes for an impl that no call shows, such as one behind `[]`, a derive or a supertrait. The bounds that count are those on `T` or on a type that contains it, with those that their traits declare. So `bool: Run<T>` doesn't count, and a trait method's bounds aren't compared with its impl's.

These are refused too, as they would run another impl than the one that was chosen:

- A `dyn`, a returned `impl Trait` or an `into_iter`, if its impl rests on another impl than a search would find.
- A name for a bound on anything but a parameter or an associated type, as in `where Point: Ord`.
- A name for a bound that the callee may also get from a blanket impl.
- A name for a bound whose operation is built in, such as `u8: PartialEq` or `E: From<E>`.
- A name behind an associated type that a bound fixes, as in `T: IntoIterator<IntoIter = Counter>`.

A name reaches a function only through its bounds. So another parameter's impl, a function that is passed in, and a blanket impl of a trait that no bound asks for all run what was chosen for them, which may be the default.

A `dyn` hides the impls that its trait's arguments were given. A method's own bound on such an argument, or generic code that is given the `dyn`, gets the caller's impl, which may be another, so that both run. Such a program can get a verdict, which is about the code that runs.

## Types

```rattle
#[keyed_by(Ord)]
pub struct Set<T: Ord> { .. }
```

The attribute says that a type's contents depend on an impl. With the bound as well, the type holds that impl. So `Set<ByX>` and `Set<Point>` are different types, and a set's methods run the order in its type. `Set<_>` and `Set::new()` infer it from the rest of the body. They take the default as soon as code needs a type that only the impl tells. A cast, a comparison with a scalar, a literal in a pattern and an argument of a generic call wait. So such a literal doesn't look behind a reference, and a borrow of what such a call returns isn't dereferenced to fit. A trait with an associated type needs only the bound.

A type with just the attribute or just the bound can't be used with a named impl of the trait, and nor can a generic type that contains it. With neither, each call picks its own impl, as a sort should.

**A named impl can still reach the dialect's maps and sets.** Plain Rattle's hold their impl, but these don't, and the check that keeps names out reads only a callee's header. So it misses a map that comes from a trait's method or a wrapper's `DerefMut`. Such a map stays memory safe, and the program can get a verdict, but its keys may be out of order or repeated.

Holding an impl has costs, which is why a type has to ask:

- Generic code that names the type needs the bound, and a struct that contains it needs the attribute.
- Two routes to the impl make two types, as `Ord` has two to `PartialEq`. So declare the strongest bound that the type's methods need.
- A struct that contains it may be invariant, and a `dyn` can't hide the impl.

## Not supported

- An operator or a `for` loop that uses a name. Call the function, or write the loop in a function that is generic in the type.
- Looking up a key in a `BTreeMap<ByX, V>`, since the lookup's own bounds get the default. Look it up in a function that is generic in the key.
- Naming a keyed type's impl only after a cast, a `match` or an `==` has needed it. That use takes the default, so write the type where the value is made.
- Naming a bound. A function over two orders takes two type parameters.
