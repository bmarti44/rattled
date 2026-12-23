// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// A writer gets an empty text too, so it can refuse that one.

use std::fmt::{self, Display, Formatter, Write};

#[derive(Default)]
struct Log {
    texts: Vec<String>,
    refuses_empty: bool,
}

impl Write for Log {
    fn write_str(&mut self, text: &str) -> fmt::Result {
        self.texts.push(text.to_string());
        if self.refuses_empty && text.is_empty() { Err(fmt::Error) } else { Ok(()) }
    }
}

struct Name(&'static str);

impl Display for Name {
    fn fmt(&self, f: &mut Formatter<'_>) -> fmt::Result {
        f.write_str(self.0)
    }
}

struct Pair(Name, Name);

impl Display for Pair {
    fn fmt(&self, f: &mut Formatter<'_>) -> fmt::Result {
        self.0.fmt(f)
    }
}

fn pass_on(log: &mut Log, text: fmt::Arguments<'_>) -> fmt::Result {
    log.write_fmt(text)
}

fn main() {
    let mut log = Log::default();
    println!("{:?}", write!(log, "{}", Name("")));
    println!("{:?}", write!(log, "{}", Pair(Name(""), Name("b"))));
    println!("{:?}", write!(log, "<{}>", Name("a")));
    println!("{:?}", pass_on(&mut log, format_args!("{}", Name(""))));
    println!("{:?}", log.texts);

    let mut strict = Log { refuses_empty: true, ..Log::default() };
    println!("{:?}", write!(strict, "a{}b", Name("")));
    println!("{:?}", write!(strict, "a{}b", String::new()));
    println!("{:?}", pass_on(&mut strict, format_args!("{}", Name(""))));
    println!("{:?}", write!(strict, "a{}b", Name("c")));
    println!("{:?}", strict.texts);
    println!("[{}] [{:>2}]", Name(""), Name(""));
}
