<!-- Changed by the Rattled project: an impl with a name is used only where the name is written, and where it is refused. -->
# Named impls

A type has at most one default impl of a trait, next to the type or the trait. Any module may add impls that have names, for a type or a trait of its crate, or beside a default impl.

```rattle
pub impl PartialOrd for Point as ByX { .. }
pub impl Ord for Point as ByX { .. }
pub impl<T: Key> Key for T as Reversed { .. }
```

`app` proves a program with three orders from three crates. `errors` shows what is refused, and [named_impls](../../language/named_impls/src/main.rt) has the other forms.

## Declaring

- Impls in one module may share a name, if they have the same parameters, type and visibility. An impl takes its supertraits from its own name where it can.
- In a named impl, `Self` stands for the name wherever it can. So `Self::cmp` is its own, and `Point::cmp` is the default. `self.cmp(..)` could mean either, so it is an error.
- A name may change what a method does, but never what a type or a constant is, since `unsafe` code may count on those. So a trait takes names only if it has just methods, and none of them returns an `impl Trait` or is `async`. `Iterator`, `BuildHasher` and operators such as `Add` have a type, so they take none.
- A named impl counts as if it had no name where two other impls of its crate might overlap. So `impl<T: Key> Show for T` and `impl Show for Point` are refused beside a name of `Key` for `Point`. A type's own impls of the same trait don't count.
- A named impl can stand where one without a name could, or beside one that is there. So any crate may write `impl Ord for String as ByLength`, but only `std` could give `f64` an `Ord`, even by name. A crate may rely on what its types and traits lack, as when that keeps two private impls apart. A name for any type, as in `impl<T> Key for T as Same`, is seen by the crates that use the trait, even if it is private.
- A trait's impl can't name another impl, neither in its header nor in a bound or an associated type, as in `impl Count for Set<Ten>`. It could give `Set<Ten>` another constant or type than `Set<u8>`. Wrap the type in a struct with an impl of its own. An inherent `impl Set<Ten>` is fine, since code reaches its members only where that type is written out.
- A bound whose impl a type holds doesn't keep apart the impls of a trait that takes no names, unless its own trait takes none.
- A trait with a private supertrait takes names only in its own crate.
- Unsafe traits take no names. Nor do those that the compiler uses by itself, such as `Drop`, `Clone`, `Deref`, `Index` and `Fn`. Nor does a trait whose contract asks another crate for an `unsafe impl`, unless it has ghost members, as `Ord` has.
- Where a trait takes none, wrap the type in a struct with an impl of its own, as in `struct ByX(Point);`.

## Using

A named impl is used only where its name is written. A `use orders::ByX;` just brings the name into scope.

| Form | Meaning |
|---|---|
| `ByX::cmp`, `<ByX as Ord>::cmp` | One of its functions. |
| `max::<ByX>(a, b)`, `Set<Reversed<ByX>>` | The parameter is `Point`, and the name meets each of its bounds that it can. It has to meet one, so `Vec<ByX>` is an error. |

A name reaches a function only through its bounds. A function or an impl can't be used where these would mix a name with a default, as when `T: Ord + PartialOrd` infers `Ord` from a `Set<ByX>`. Writing `f::<ByX>` meets both. That goes for an impl that no call shows, such as one behind `[]`, a derive or a supertrait. The bounds that count are those that mention `T`, as `bool: Run<T>` does, with those that their traits declare and those of the method that is called.

These are refused too, as they would run another impl than the one that was chosen:

- A `dyn`, a returned `impl Trait` or an `into_iter`, if its impl rests on another impl than a search would find.
- A name for `T` in a function that has a `dyn Run<T>` in its header, since a `dyn` hides which impls it was made with.
- A name that also has an impl of a trait that the callee doesn't ask for, but could get from a blanket impl.
- A name for a bound on anything but a parameter or an associated type, as in `where Point: Ord`.
- A name for a bound that the callee may also get from a blanket impl.
- A name for a bound whose operation is built in, such as `u8: PartialEq` or `E: From<E>`.
- A name behind an associated type that a bound fixes, as in `T: IntoIterator<IntoIter = Counter>`.

**A limit:** what the header doesn't show runs what was chosen for it, which may be the default, such as the impl of another type parameter, a function that is passed in, a returned `impl Trait`, or a `dyn` in a struct's field.

## Types

```rattle
#[keyed_by(Ord)]
pub struct Set<T: Ord> { .. }
```

The attribute says that a type's contents depend on an impl. With the bound as well, the type holds that impl. So `Set<ByX>` and `Set<Point>` are different types, and a set's methods run the order in its type. `Set<_>` and `Set::new()` infer it from the rest of the body. They take the default as soon as code needs a type that only the impl tells. A cast, a comparison with a scalar, a literal in a pattern and an argument of a generic call wait. So such a literal doesn't look behind a reference, and a borrow of what such a call returns isn't dereferenced to fit. The dialect's comparisons can't be held.

The attribute takes a trait that may have named impls or has a ghost member, except for some of the library's own, such as `Clone`.

A type with just the attribute or just the bound can't be used with a named impl of the trait, and nor can a generic type that contains it. With neither, each call picks its own impl, as a sort should.

The dialect's maps and sets don't hold their impl. So a name for a comparison is refused if the callee's header has such a map. **A limit:** a function that gets such a map from a trait's method isn't refused, and can leave its keys out of order or repeated.

Holding an impl has costs, which is why a type has to ask:

- Generic code that names the type needs the bound, and a struct that contains it needs the attribute.
- Two routes to the impl make two types, as `Ord` has two to `PartialEq`. So declare the strongest bound that the type's methods need.
- A struct that contains it may be invariant, and a `dyn` can't hide the impl.

## Not supported

- Leaving out, after a name, an argument whose default holds an impl, as in `struct Pair<T: Key, S = Set<T>>`. Write the argument.
- An operator or a `for` loop that uses a name. Call the function, or write the loop in a function that is generic in the type.
- Looking up a key in a `BTreeMap<ByX, V>`, since the lookup's own bounds get the default. Look it up in a function that is generic in the key.
- Naming a keyed type's impl only after a cast, a `match` or an `==` has needed it. That use takes the default, so write the type where the value is made.
- Naming a bound. A function over two orders takes two type parameters.
