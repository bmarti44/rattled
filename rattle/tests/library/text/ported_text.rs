// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Conversions, joins and older names that libraries for Rust use on characters and text.

use std::borrow::Cow;
use std::convert::Infallible;

fn letter<T>(byte: T) -> Option<char>
where
    char: TryFrom<T>,
{
    char::try_from(byte).ok()
}

fn half<T: TryInto<f64>>(number: T) -> Option<f64> {
    Some(number.try_into().ok()? / 2.0)
}

fn main() {
    let converted: Result<char, Infallible> = char::try_from(0xe9u8);
    assert_eq!(converted, Ok('é'));
    assert_eq!((letter(97u8), letter(97u32), letter(0xd800u32)), (Some('a'), Some('a'), None));
    assert_eq!((half(3u8), half(-3i32), half(1.0f32)), (Some(1.5), Some(-1.5), Some(0.5)));
    assert_eq!(u8::try_from(true), Ok(1));
    assert_eq!((half(true), f32::try_from(false)), (Some(0.5), Ok(0.0)));

    let parts: [Cow<[u8]>; 3] = [Cow::Borrowed(b"a"), Cow::Owned(vec![b'b', b'c']), Cow::Borrowed(b"")];
    assert_eq!(parts.join(&b' '), b"a bc ");
    assert_eq!(parts.join(&b", "[..]), b"a, bc, ");
    assert_eq!(parts.concat(), b"abc");
    assert!(parts[..0].join(&b' ').is_empty());

    assert_eq!((" a ".trim_left(), " a ".trim_right()), ("a ", " a"));
    assert_eq!("xxaxx".trim_left_matches('x'), "axx");
    assert_eq!("xxaxx".trim_right_matches("x"), "xxa");
    assert_eq!("12a12".trim_left_matches(|it: char| it.is_ascii_digit()), "a12");
}
