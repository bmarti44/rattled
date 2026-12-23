// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: projections that a bound fixes.

//! A derive asks its trait of each type parameter and each `T::Name`, and of nothing else.
//!
//! Where the impl doesn't apply, `(&value).clone()` copies the reference, and the count stays at 1.

use std::cell::Cell;
use std::default::Default as Fresh;
use std::marker::PhantomData;
use std::rc::Rc;

trait Outer {
    type Inner: Inner;
    type Plain;
    type Shared<X>;
}

trait Inner {
    type Leaf;
}

#[derive(Clone)]
struct Cloned;

struct Unique;

impl Outer for Cloned {
    type Inner = Unique;
    type Plain = u8;
    type Shared<X> = Rc<X>;
}

impl Inner for Unique {
    type Leaf = u8;
}

type InnerOf<T> = <T as Outer>::Inner;

#[derive(Clone)]
struct InQualifier<T: Outer>(Rc<<T::Inner as Inner>::Leaf>);

#[derive(Clone)]
struct InArgument<T: Outer>(T::Shared<T::Inner>);

#[derive(Clone)]
struct Qualified<T: Outer>(Rc<<T as Outer>::Inner>, T::Plain, Option<T::Plain>);

#[derive(Clone)]
struct Aliased<T: Outer>(Rc<InnerOf<T>>, T::Plain);

#[derive(Clone)]
struct Linked<T: Outer>(Option<T::Shared<Self>>);

#[derive(Clone)]
struct Fixed<'a, T: Iterator<Item = &'static str>>(T, Option<T::Item>, &'a str);

trait Lends {
    type Lent<'a>;
}

#[derive(Clone, Debug)]
struct UnderBinder<T: Lends>(Rc<PhantomData<for<'a> fn(T::Lent<'a>)>>);

impl Lends for Cloned {
    type Lent<'a> = Unique;
}

impl Lends for u8 {
    type Lent<'a> = &'a u8;
}

trait Fits<Whole> {}

impl<Whole> Fits<Whole> for u8 {}

#[derive(Clone)]
struct NamesItself<T: Copy + Fits<Self>>(Cell<T>);

#[derive(Debug, Fresh)]
enum Renamed {
    First,
    #[default]
    Second,
}

// Asking `&'static str: PartialEq` would also ask `'a: 'static`.
#[derive(Clone, PartialEq, PartialOrd)]
struct FixedToText<'a, T: Iterator<Item = &'static str>>(Option<T::Item>, &'a str, PhantomData<T>);

#[derive(Clone, PartialEq, PartialOrd)]
struct Texts;

impl Iterator for Texts {
    type Item = &'static str;

    fn next(&mut self) -> Option<&'static str> {
        None
    }
}

#[derive(PartialEq)]
struct Lists;

impl Iterator for Lists {
    type Item = &'static [u8];

    fn next(&mut self) -> Option<&'static [u8]> {
        None
    }
}

#[derive(PartialEq)]
struct FixedToList<'a, T: Iterator<Item = &'static [u8]>>(T::Item, &'a [u8], PhantomData<T>);

#[derive(PartialEq)]
struct FixedToNumber<'a, T: Iterator<Item = &'static u8>>(T::Item, &'a u8, PhantomData<T>);

#[derive(Clone)]
struct FixedToUnique<T: Iterator<Item = Unique>>(Rc<T::Item>, PhantomData<T>);

#[derive(Clone)]
struct FixedToShared<T: Iterator<Item = Rc<Unique>>>(Rc<T::Item>, PhantomData<T>);

macro_rules! count_after_clone {
    ($value:expr) => {{
        let value = $value;
        let _other = (&value).clone();
        Rc::strong_count(&value.0)
    }};
}

fn main() {
    println!("{}", count_after_clone!(InQualifier::<Cloned>(Rc::new(1))));
    println!("{}", count_after_clone!(InArgument::<Cloned>(Rc::new(Unique))));
    println!("{}", count_after_clone!(Qualified::<Cloned>(Rc::new(Unique), 1, None)));
    println!("{}", count_after_clone!(Aliased::<Cloned>(Rc::new(Unique), 1)));
    println!("{}", count_after_clone!(UnderBinder::<Cloned>(Rc::new(PhantomData))));
    println!("{}", count_after_clone!(UnderBinder::<u8>(Rc::new(PhantomData))));

    let fixed = FixedToUnique::<std::iter::Empty<Unique>>(Rc::new(Unique), PhantomData);
    println!("{}", count_after_clone!(fixed));
    let shared = Rc::new(Rc::new(Unique));
    let fixed = FixedToShared::<std::iter::Empty<Rc<Unique>>>(shared, PhantomData);
    println!("{}", count_after_clone!(fixed));

    let text = String::from("b");
    let fixed = FixedToText::<Texts>(Some("a"), &text, PhantomData);
    println!("{}", fixed.clone() == fixed);
    let bytes = vec![2];
    let list = FixedToList::<Lists>(&[1], &bytes, PhantomData);
    println!("{}", list == FixedToList::<Lists>(&[1], &[2], PhantomData));

    let last = Rc::new(Linked::<Cloned>(None));
    let _both = vec![Linked::<Cloned>(Some(last.clone())); 2];
    println!("{}", Rc::strong_count(&last));
    println!("{}", NamesItself(Cell::new(4u8)).clone().0.get());
    println!("{:?}", Renamed::default());
}
