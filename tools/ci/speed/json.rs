// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Writes a JSON text of some megabytes, parses it into a tree, and adds up what is in it.

// plain: #[derive(Drop)]
enum Json {
    Null,
    Bool(bool),
    Number(i64),
    Text(String),
    List(Vec<Json>),
    Object(Vec<(String, Json)>),
}

fn space(text: &[u8], at: &mut usize) {
    while *at < text.len() && (text[*at] == b' ' || text[*at] == b'\n') {
        *at += 1;
    }
}

fn expect(text: &[u8], at: &mut usize, byte: u8) -> Option<()> {
    space(text, at);
    if *at < text.len() && text[*at] == byte {
        *at += 1;
        return Some(());
    }
    None
}

fn word(text: &[u8], at: &mut usize, word: &[u8], value: Json) -> Option<Json> {
    if text.len() - *at < word.len() || &text[*at..*at + word.len()] != word {
        return None;
    }
    *at += word.len();
    Some(value)
}

fn number(text: &[u8], at: &mut usize) -> Option<Json> {
    let is_negative = text[*at] == b'-';
    if is_negative {
        *at += 1;
    }
    let (start, mut value) = (*at, 0i64);
    while *at < text.len() && text[*at].is_ascii_digit() {
        value = value.checked_mul(10)?.checked_add((text[*at] - b'0') as i64)?;
        *at += 1;
    }
    if *at == start { None } else { Some(Json::Number(if is_negative { -value } else { value })) }
}

fn string(text: &[u8], at: &mut usize) -> Option<String> {
    expect(text, at, b'"')?;
    let mut bytes: Vec<u8> = Vec::new();
    while *at < text.len() {
        let byte = text[*at];
        *at += 1;
        if byte == b'"' {
            return String::from_utf8(bytes).ok();
        }
        if byte == b'\\' {
            if *at == text.len() {
                return None;
            }
            bytes.push(if text[*at] == b'n' { b'\n' } else { text[*at] });
            *at += 1;
        } else {
            bytes.push(byte);
        }
    }
    None
}

fn value(text: &[u8], at: &mut usize) -> Option<Json> {
    space(text, at);
    if *at == text.len() {
        return None;
    }
    match text[*at] {
        b'n' => word(text, at, b"null", Json::Null),
        b't' => word(text, at, b"true", Json::Bool(true)),
        b'f' => word(text, at, b"false", Json::Bool(false)),
        b'"' => Some(Json::Text(string(text, at)?)),
        b'[' => {
            *at += 1;
            let mut items: Vec<Json> = Vec::new();
            loop {
                items.push(value(text, at)?);
                if expect(text, at, b',').is_none() {
                    expect(text, at, b']')?;
                    return Some(Json::List(items));
                }
            }
        }
        b'{' => {
            *at += 1;
            let mut fields: Vec<(String, Json)> = Vec::new();
            loop {
                let name = string(text, at)?;
                expect(text, at, b':')?;
                fields.push((name, value(text, at)?));
                if expect(text, at, b',').is_none() {
                    expect(text, at, b'}')?;
                    return Some(Json::Object(fields));
                }
            }
        }
        _ => number(text, at),
    }
}

fn total(json: &Json) -> i64 {
    match json {
        Json::Null => 1,
        Json::Bool(is_true) => if *is_true { 2 } else { 3 },
        Json::Number(number) => *number,
        Json::Text(text) => text.len() as i64,
        Json::List(items) => {
            let mut sum = 0;
            for item in items {
                sum += total(item);
            }
            sum
        }
        Json::Object(fields) => {
            let mut sum = 0;
            for field in fields {
                sum += field.0.len() as i64 + total(&field.1);
            }
            sum
        }
    }
}

// plain: #[unconfined]
pub fn main() {
    let count = std::env::args().count() * 200_000;
    let mut text = String::from("[0");
    for i in 0..count {
        text.push_str(",\n {\"id\": ");
        text.push_str(&i.to_string());
        text.push_str(", \"name\": \"the \\\"item\\\"\", \"tags\": [true, false, null, -17, [\"a\", \"bc\"]], \"at\": {\"x\": 3, \"y\": -4}}");
    }
    text.push(']');
    for _ in 0..4 {
        let mut at = 0;
        match value(text.as_bytes(), &mut at) {
            Some(json) => println!("{} bytes, {}", at, total(&json)),
            None => println!("wrong at {at}"),
        }
    }
}
