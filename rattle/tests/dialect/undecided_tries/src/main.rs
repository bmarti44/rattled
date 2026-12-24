// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// If nothing decides what `f()?` gives, that is `!`, as in Rust. The sizes tell: an `Option<!>` takes no space.

#![allow(unused, unreachable_code)]

use std::ops::ControlFlow;

fn nothing<T>() -> Option<T> {
    print!(" {}", size_of::<Option<T>>());
    None
}

fn failed<T>() -> Result<T, u8> {
    print!(" {}", size_of::<Result<T, u8>>());
    Err(1)
}

fn broken<T>() -> ControlFlow<u8, T> {
    print!(" {}", size_of::<ControlFlow<u8, T>>());
    ControlFlow::Break(1)
}

fn in_option() -> Option<()> {
    nothing()?;
    None
}

fn in_result() -> Result<(), u8> {
    failed()?;
    Ok(())
}

fn in_control_flow() -> ControlFlow<u8> {
    broken()?;
    ControlFlow::Continue(())
}

fn in_let() -> Option<u8> {
    let _value = nothing()?;
    None
}

fn in_wildcard() -> Option<u8> {
    let _ = nothing()?;
    None
}

fn in_match() -> Option<()> {
    match nothing()? {
        _ => {}
    }
    None
}

fn in_block() -> Option<()> {
    { nothing()? };
    None
}

fn of_error() -> Result<u8, u8> {
    Err(7)?;
    Ok(1)
}

// Here something decides.

fn at_the_end() -> Option<()> {
    nothing()?
}

fn by_pattern() -> Option<()> {
    let () = nothing()?;
    None
}

fn by_annotation() -> Option<()> {
    let _value: u32 = nothing()?;
    None
}

fn by_later_use() -> Option<()> {
    let value = nothing()?;
    let _: &u16 = &value;
    None
}

fn number() -> Option<()> {
    Some(5)?;
    print!(" went on");
    None
}

fn main() {
    print!("undecided:");
    in_option();
    in_result();
    in_control_flow();
    in_let();
    in_wildcard();
    in_match();
    in_block();
    (|| -> Option<()> {
        nothing()?;
        Some(())
    })();
    println!();
    println!("{:?}", of_error());

    print!("decided:");
    at_the_end();
    by_pattern();
    by_annotation();
    by_later_use();
    number();
    println!();
}
