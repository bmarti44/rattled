// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! The library's own methods, which Rust's library lacks, hide none of yours.

use std::fs::File;

trait LimitedPush {
    fn try_push(&mut self, value: u8) -> Result<(), u8>;
}

impl LimitedPush for Vec<u8> {
    fn try_push(&mut self, value: u8) -> Result<(), u8> {
        Err(value)
    }
}

trait Shut {
    fn close(self) -> u8;
}

impl Shut for File {
    fn close(self) -> u8 {
        1
    }
}

trait Shrink {
    fn try_resize(&self) -> u8;
}

/// The library's is found on the `Vec`, and this one behind it.
impl Shrink for [u8] {
    fn try_resize(&self) -> u8 {
        2
    }
}

trait Nearest {
    fn hypot_nearest(self, other: f32) -> u8;
}

impl Nearest for f32 {
    fn hypot_nearest(self, _: f32) -> u8 {
        3
    }
}

fn hidden(mut list: Vec<u8>, file: File) {
    list.try_push(2);
    list.try_resize();
    file.close();
    3f32.hypot_nearest(4.0);
}

fn told_apart(mut list: Vec<u8>, file: File) {
    LimitedPush::try_push(&mut list, 2);
    <Vec<u8>>::try_push(&mut list, 2);
    list.as_slice().try_resize();
    <File as Shut>::close(file);
}

mod elsewhere {
    fn not_in_scope(mut list: Vec<u8>) {
        list.try_push(2);
    }
}

/// The library's traits have methods too that Rust's lack.
mod of_traits {
    use std::any::Any;
    use std::error::Error;
    use std::fmt::{self, Debug, Display, Formatter};
    use std::pin::Pin;
    use std::task::{Context, Poll};

    struct Item;

    impl Item {
        fn as_unknown(&self) {}
        fn as_unknown_mut(&mut self) {}
        fn fmt_to(&self) {}
        fn error_outline(&self) {}
        fn finish(&self) {}
    }

    impl Debug for Item {
        fn fmt(&self, f: &mut Formatter<'_>) -> fmt::Result {
            f.write_str("item")
        }
    }

    impl Display for Item {
        fn fmt(&self, f: &mut Formatter<'_>) -> fmt::Result {
            f.write_str("item")
        }
    }

    impl Error for Item {}

    impl Future for Item {
        type Output = ();

        fn poll(self: Pin<&mut Self>, _: &mut Context<'_>) -> Poll<()> {
            Poll::Ready(())
        }
    }

    fn hidden(mut item: Box<Item>) {
        item.as_unknown();
        item.as_unknown_mut();
        item.fmt_to();
        item.error_outline();
        item.finish();
    }

    fn hidden_behind_a_reference(item: &mut Item) {
        item.finish();
    }

    fn told_apart(mut item: Box<Item>) {
        Item::as_unknown(&item);
        Item::finish(&item);
        (*item).as_unknown_mut();
        (*item).finish();
    }
}

/// A macro of the library's writes this one for four types.
mod of_a_macro {
    use std::fmt::Arguments;
    use std::io::StdoutLock;

    trait Count {
        fn write_fmt(&mut self, text: Arguments<'_>) -> u8;
    }

    impl Count for StdoutLock<'_> {
        fn write_fmt(&mut self, _: Arguments<'_>) -> u8 {
            4
        }
    }

    fn hidden(mut lock: StdoutLock<'_>) {
        lock.write_fmt(format_args!("a"));
    }
}

/// Rust has no wait with a time limit, so programs bring their own.
mod of_a_child {
    use std::process::Child;
    use std::time::Duration;

    trait WaitAtMost {
        fn wait_timeout(&mut self, limit: Duration) -> u8;
    }

    impl WaitAtMost for Child {
        fn wait_timeout(&mut self, _: Duration) -> u8 {
            5
        }
    }

    fn hidden(mut child: Child) {
        child.wait_timeout(Duration::ZERO);
    }
}

/// Rust has `ChildExt` only in unstable Rust, so on a stable one nothing hides this.
mod of_an_unstable_trait {
    use std::os::unix::process::*;
    use std::process::Child;

    trait Stop {
        fn send_signal(&mut self, signal: i32) -> u8;
    }

    impl Stop for Child {
        fn send_signal(&mut self, _: i32) -> u8 {
            6
        }
    }

    fn hidden(mut child: Child) {
        child.send_signal(15);
    }

    /// `<Child>::send_signal` could mean either trait's.
    fn told_apart(mut child: Child) {
        Stop::send_signal(&mut child, 15);
        ChildExt::send_signal(&child, 15);
    }
}

/// Rust's `std::fs` has no `AsBytes`, and a glob brings the library's.
mod of_a_glob {
    use std::fs::*;

    trait Drain {
        fn as_bytes(&mut self) -> u8;
    }

    impl Drain for Vec<u8> {
        fn as_bytes(&mut self) -> u8 {
            7
        }
    }

    fn hidden(mut list: Vec<u8>) {
        list.as_bytes();
    }

    fn told_apart(mut list: Vec<u8>) {
        Drain::as_bytes(&mut list);
        AsBytes::as_bytes(&list);
    }
}
