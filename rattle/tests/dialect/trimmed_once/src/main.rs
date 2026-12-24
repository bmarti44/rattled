// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// `trim_matches` asks a function about each character at most once.

fn trim(text: &str, trimmed: &str) {
    let rest = text.trim_matches(|c: char| {
        print!("{c} ");
        trimmed.contains(c)
    });
    println!("{rest:?}");
}

fn main() {
    trim("a", "-");
    trim("--é", "-");
    trim("é--", "-");
    trim("-a-b--", "-");
    trim("aa", "-");
    trim("a-a", "-");
    trim("---", "-");
    trim("", "-");

    let mut left = 2;
    println!("{:?}", String::from("aaa").trim_matches(|_: char| { left -= 1; left >= 0 }));
    println!("{:?}", "--a".trim_end_matches(|c: char| { print!("{c} "); c != '-' }));
    println!("{:?} {:?}", "aba".trim_matches('a'), "aba".trim_matches(['a', 'b']));
}
