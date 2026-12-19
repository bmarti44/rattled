// Modified by Anthropic, 2026-12-15
// Changed by the Rattled project: a header line has a greatest length, and Content-Length stands once.

//! The base protocol's framing: `Content-Length: N\r\n\r\n` then N bytes of UTF-8 JSON.

use std::io::{self, BufRead, Read, Write};

/// Larger than any document an editor sends whole (sync is full-text); a header claiming more
/// is an error, not an allocation.
const MAX_MESSAGE: usize = 256 << 20;
/// The longest header line, with its newline.
const MAX_HEADER_LINE: usize = 8 << 10;

/// The next message's body, or `None` at end of input. Header fields other than
/// `Content-Length` are skipped (`Content-Type` is the only other one the specification defines).
pub fn read_message(input: &mut impl BufRead) -> io::Result<Option<Vec<u8>>> {
    let mut length: Option<usize> = None;
    let mut line = String::new();
    loop {
        line.clear();
        let most = MAX_HEADER_LINE as u64 + 1;
        match input.by_ref().take(most).read_line(&mut line)? {
            0 => return Ok(None),
            1..=MAX_HEADER_LINE => {}
            _ => {
                return Err(invalid(format!(
                    "header line exceeds {MAX_HEADER_LINE} bytes"
                )));
            }
        }
        let l = line.trim_end_matches(['\r', '\n']);
        if l.is_empty() {
            break; // end of headers
        }
        let (name, value) = l
            .split_once(':')
            .ok_or_else(|| invalid(format!("malformed header line {l:?}")))?;
        if name.trim().eq_ignore_ascii_case("content-length") {
            let its = (value.trim().parse())
                .map_err(|_| invalid(format!("bad Content-Length {value:?}")))?;
            if length.replace(its).is_some() {
                return Err(invalid("two Content-Length headers".into()));
            }
        }
    }
    let n = length.ok_or_else(|| invalid("message without Content-Length".into()))?;
    if n > MAX_MESSAGE {
        return Err(invalid(format!("Content-Length {n} exceeds {MAX_MESSAGE}")));
    }
    let mut body = vec![0u8; n];
    input.read_exact(&mut body)?;
    Ok(Some(body))
}

pub fn write_message(output: &mut impl Write, body: &serde_json::Value) -> io::Result<()> {
    let bytes = serde_json::to_vec(body).map_err(io::Error::other)?;
    write!(output, "Content-Length: {}\r\n\r\n", bytes.len())?;
    output.write_all(&bytes)?;
    output.flush()
}

fn invalid(msg: String) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, msg)
}
