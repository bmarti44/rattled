// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! `dyn A + Send` is `dyn A` if `A: Send`, so an impl for the one would be for both.

trait Moves: Send {}

trait Moved: Moves {}

trait Stays {}

impl dyn Moves + Send {}

impl dyn Send + Sync + Moved {}

impl dyn Moves + Sync {}

impl dyn Stays + Send + Sync {}

fn a_use_may_repeat_it(it: Box<dyn Moves + Send>) -> Box<dyn Moves> {
    it
}
