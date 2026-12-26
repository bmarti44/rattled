// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! One condition has to hold.

const HOST: u8 = cfg_select! { windows => 1, target_os = "macos" => { 2 } };
