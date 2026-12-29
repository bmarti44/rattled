// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! One condition has to hold. Neither Windows nor Haiku is a target of this compiler.

const HOST: u8 = cfg_select! { windows => 1, target_os = "haiku" => { 2 } };
