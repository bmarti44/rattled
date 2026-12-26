// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A program hears the same of its target in each way that it can ask.

use std::env::consts;

#[cfg(target_arch = "x86_64")]
const KEPT: &str = "x86_64";
#[cfg(target_arch = "aarch64")]
const KEPT: &str = "aarch64";

fn main() {
    let selected = cfg_select! {
        target_arch = "x86_64" => "x86_64",
        target_arch = "aarch64" => "aarch64",
        _ => "neither",
    };
    println!("processor: {} {} {}", KEPT, selected, consts::ARCH);
    println!("x86_64: {}, aarch64: {}", cfg!(target_arch = "x86_64"), cfg!(target_arch = "aarch64"));

    println!("system: {} {}", consts::OS, consts::FAMILY);
    println!("linux: {}, macos: {}", cfg!(target_os = "linux"), cfg!(target_os = "macos"));
    println!("vendor unknown: {}, apple: {}", cfg!(target_vendor = "unknown"), cfg!(target_vendor = "apple"));
    println!("no env: {}, no abi: {}", cfg!(target_env = ""), cfg!(target_abi = ""));
}
