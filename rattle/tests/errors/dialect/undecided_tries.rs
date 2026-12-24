// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// What nothing decides is `!`, which has none of these.

fn made<T: Default>() -> Option<T> {
    Some(T::default())
}

fn by_a_bound() -> Option<()> {
    made()?;
    None
}

fn collected() -> Result<(), u8> {
    vec![Err::<(), u8>(1)].into_iter().collect::<Result<_, _>>()?;
    Ok(())
}

// These are fine.

fn written() -> Result<(), u8> {
    made::<()>().ok_or(1)?;
    vec![Err::<(), u8>(1)].into_iter().collect::<Result<(), _>>()?;
    let () = made().ok_or(1)?;
    Ok(())
}

fn main() {}
