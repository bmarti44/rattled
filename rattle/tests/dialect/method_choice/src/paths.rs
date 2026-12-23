// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Paths that start with a reference or a `Box` to what has no size, or with that itself.

use std::any::Any;
use std::path::Path;
use std::rc::Rc;
use std::sync::Arc;

trait Size {
    fn len(self) -> &'static str;
}

impl Size for &str {
    fn len(self) -> &'static str {
        "of the reference"
    }
}

impl Size for &[u8] {
    fn len(self) -> &'static str {
        "of the reference to a slice"
    }
}

trait Rooted {
    fn has_root(self) -> &'static str;
}

impl Rooted for &Path {
    fn has_root(self) -> &'static str {
        "of the reference to a path"
    }
}

trait Animal {}

struct Cat;

impl Animal for Cat {}

impl dyn Animal {
    fn name(&self) -> &'static str {
        "of the dyn"
    }
}

trait Named {
    fn name(self) -> &'static str;
}

impl Named for &dyn Animal {
    fn name(self) -> &'static str {
        "of the reference to a dyn"
    }
}

type AnyAnimal<'a> = &'a dyn Animal;

trait Turn: Sized {
    fn into_vec(self) -> &'static str {
        "of the box"
    }

    fn into_boxed_bytes(self) -> &'static str {
        "of the box"
    }

    fn into_path_buf(self) -> &'static str {
        "of the box"
    }

    fn len(&self) -> &'static str {
        "of the box"
    }
}

impl Turn for Box<[u8]> {}
impl Turn for Box<str> {}
impl Turn for Box<Path> {}

fn show_boxes() {
    let bytes: Box<[u8]> = Box::new([1, 2]);
    println!("{} {}", <Box<[u8]>>::len(&bytes), <Box<[u8]>>::into_vec(bytes.clone()));
    println!("{:?}", bytes.into_vec());

    let text: Box<str> = "ab".into();
    println!("{} {}", <Box<str>>::len(&text), <Box<str>>::into_boxed_bytes(text.clone()));
    println!("{:?}", text.into_boxed_bytes());

    let path: Box<Path> = Path::new("a").into();
    println!("{}", <Box<Path>>::into_path_buf(path.clone()));
    println!("{:?}", path.into_path_buf());
}

trait Down: Sized {
    fn downcast<T: Any>(self) -> &'static str {
        "yours"
    }
}

impl Down for Box<dyn Any> {}
impl Down for Rc<dyn Any> {}
impl Down for Arc<dyn Any + Send + Sync> {}

/// These are the pointer's own, so they come first.
fn show_downcasts() {
    let boxed = || -> Box<dyn Any> { Box::new(5u8) };
    println!("{:?}", <Box<dyn Any>>::downcast::<u8>(boxed()).ok());
    println!("{:?}", Box::<dyn Any>::downcast::<u8>(boxed()).ok());

    let counted: Rc<dyn Any> = Rc::new(6u8);
    println!("{:?}", <Rc<dyn Any>>::downcast::<u8>(counted.clone()).ok());
    println!("{:?}", Rc::downcast::<u8>(counted).ok());

    let shared: Arc<dyn Any + Send + Sync> = Arc::new(7u8);
    println!("{:?}", <Arc<dyn Any + Send + Sync>>::downcast::<u8>(shared.clone()).ok());
    println!("{:?}", Arc::downcast::<u8>(shared).ok());

    println!("{}", Down::downcast::<u8>(boxed()));
}

pub fn show() {
    println!("{}, {}", <&str>::len("abc"), <&[u8]>::len(b"abc"));
    println!("{} {} {}", <str>::len("abc"), <[u8]>::len(b"abc"), str::len("abc"));

    let path = Path::new("/a");
    println!("{} {} {}", <&Path>::has_root(path), Path::has_root(path), path.has_root());

    let mut names = ["b", "a"];
    names.sort_by(<&str>::cmp);
    println!("{names:?}");

    let cat: &dyn Animal = &Cat;
    println!("{}, {}", <&dyn Animal>::name(cat), AnyAnimal::name(cat));
    println!("{}, {}", <dyn Animal>::name(cat), cat.name());

    show_boxes();
    show_downcasts();
}
