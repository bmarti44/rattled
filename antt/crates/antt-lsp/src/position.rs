// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: a carriage return ends a line too, a position is as large as the editor says, and one on a long line is found fast.

//! Byte offsets ↔ the protocol's positions (zero-based line, UTF-16 code-unit column).

use serde_json::{Value, json};

/// Places of one text, for converting both ways: `antt_bytes::span::LineMap` in the protocol's units.
pub struct LineIndex<'a> {
    text: &'a str,
    /// The start of each line, and a character about every [`MARK_EVERY`] bytes of a longer one:
    /// byte offset, line and UTF-16 column, ascending. Counted from the line's start, n positions
    /// on one line of n bytes would take time by n².
    marks: Vec<(usize, usize, u64)>,
}

const MARK_EVERY: usize = 256;

impl<'a> LineIndex<'a> {
    pub fn new(text: &'a str) -> LineIndex<'a> {
        let mut marks = vec![(0, 0, 0)];
        let (mut last, mut line, mut column) = (0, 0, 0);
        for (i, c) in text.char_indices() {
            // LSP counts LF, CRLF and a lone CR as one line break each.
            if c == '\n' || (c == '\r' && text.as_bytes().get(i + 1) != Some(&b'\n')) {
                (last, line, column) = (i + 1, line + 1, 0);
                marks.push((last, line, column));
                continue;
            }
            if i - last >= MARK_EVERY {
                last = i;
                marks.push((last, line, column));
            }
            column += c.len_utf16() as u64;
        }
        LineIndex { text, marks }
    }

    /// The last mark that is not `past` the place sought. (The first mark is past none.)
    fn mark(&self, past: impl Fn(&(usize, usize, u64)) -> bool) -> (usize, usize, u64) {
        self.marks[self.marks.partition_point(|it| !past(it)) - 1]
    }

    /// The line a byte offset is on (clamped into the text).
    pub fn line_of(&self, offset: usize) -> usize {
        self.mark(|it| it.0 > offset).1
    }

    /// (line, UTF-16 column) of a byte offset (clamped into the text; an offset inside a
    /// multi-byte character or a CRLF counts as its start).
    pub fn position(&self, offset: usize) -> (u32, u32) {
        let mut offset = offset.min(self.line_span(self.line_of(offset)).1);
        while !self.text.is_char_boundary(offset) {
            offset -= 1;
        }
        let (from, line, column) = self.mark(|it| it.0 > offset);
        let units: usize = self.text[from..offset].chars().map(char::len_utf16).sum();
        (line as u32, column as u32 + units as u32)
    }

    pub fn position_json(&self, offset: usize) -> Value {
        let (line, character) = self.position(offset);
        json!({"line": line, "character": character})
    }

    pub fn range_json(&self, start: usize, end: usize) -> Value {
        // A diagnostic on the CR alone would otherwise shrink to an empty range.
        let end = if start < end && self.text.as_bytes().get(end - 1..=end) == Some(b"\r\n") {
            end + 1
        } else {
            end
        };
        json!({"start": self.position_json(start), "end": self.position_json(end)})
    }

    /// The byte offset of a protocol position (clamped to the line's end).
    pub fn offset(&self, line: u64, character: u64) -> usize {
        let line = usize::try_from(line).unwrap_or(usize::MAX);
        let (from, last, mut units) = self.mark(|it| (it.1, it.2) > (line, character));
        if last < line {
            return self.text.len();
        }
        let end = self.line_span(line).1;
        for (i, c) in self.text[from..end].char_indices() {
            if units >= character {
                return from + i;
            }
            units += c.len_utf16() as u64;
        }
        end
    }

    /// The byte range of line `line`, without its newline.
    pub fn line_span(&self, line: usize) -> (usize, usize) {
        let at = |mark: usize| self.marks.get(mark).map_or(self.text.len(), |it| it.0);
        let start = at(self.marks.partition_point(|it| it.1 < line));
        let mut end = at(self.marks.partition_point(|it| it.1 <= line));
        let b = self.text.as_bytes();
        if end > start && b[end - 1] == b'\n' {
            end -= 1;
        }
        if end > start && b[end - 1] == b'\r' {
            end -= 1;
        }
        (start, end)
    }
}
