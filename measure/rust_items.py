"""Finds the items, bodies and statements of a Rust file, so that a part that a compiler refuses can be cut out."""
import re

LEX = re.compile(r'''
  (?P<ws>\s+|//[^\n]*) | (?P<open>/\*)
 |(?P<str>(?:b|c|br|cr|r)?(?P<h>\#*)"(?:(?<=\#")|(?<=r"))|(?:b|c)?")
 |(?P<char>b?'(?:\\(?:x[0-9a-fA-F]{2}|u\{[0-9a-fA-F_]+\}|.)|[^\\'\n])')
 |(?P<life>'[^\W\d]\w*)
 |(?P<id>(?:r\#)?[^\W\d]\w*) |(?P<num>\d\w*(?:\.\d\w*)?) |(?P<p>.)
''', re.X | re.S)
RAW = re.compile(r'(?:br|cr|r)(#*)"')
PLAIN = re.compile(r'(?:b|c)?"(?:\\.|[^"\\])*"', re.S)
PAIRS = {"(": ")", "[": "]", "{": "}"}


class Item:
    def __init__(self, kind, name, start, head, end, body=None, children=(), sig=0):
        # start: with attributes; head: after them; body: token indices of the braces
        self.kind, self.name, self.start, self.head, self.end = kind, name, start, head, end
        self.body, self.children, self.sig = body, list(children), sig


class File:
    def __init__(self, text):
        self.text, self.toks, i = text, [], 0
        if text.startswith("#!") and not re.match(r"#!\s*\[", text):
            i = text.find("\n")
        if text.startswith("\ufeff"):
            i = 1
        while i < len(text):
            m = RAW.match(text, i)
            if m:
                j = text.find('"' + m[1], m.end())
                j = len(text) if j < 0 else j + 1 + len(m[1])
                self.toks.append(("lit", i, j)); i = j; continue
            m = PLAIN.match(text, i)
            if m:
                self.toks.append(("lit", i, m.end())); i = m.end(); continue
            m = LEX.match(text, i)
            k = m.lastgroup
            if k == "open":
                depth, j = 1, i + 2
                while depth and j < len(text):
                    if text.startswith("/*", j): depth += 1; j += 2
                    elif text.startswith("*/", j): depth -= 1; j += 2
                    else: j += 1
                i = j; continue
            if k != "ws":
                self.toks.append((k, m.start(), m.end()))
            i = m.end()
        self.match, stack = {}, []
        for n, (k, a, b) in enumerate(self.toks):
            c = text[a:b]
            if k == "p" and c in PAIRS: stack.append(n)
            elif k == "p" and c in ")]}" and stack:
                o = stack.pop(); self.match[o] = n; self.match[n] = o
        self.lines = [0] + [m.end() for m in re.finditer("\n", text)]

    def t(self, n):
        return self.text[self.toks[n][1]:self.toks[n][2]] if 0 <= n < len(self.toks) else ""

    def offset(self, line, column):
        return self.lines[line - 1] + column - 1 if line <= len(self.lines) else len(self.text)

    def token_at(self, pos):
        lo, hi = 0, len(self.toks)
        while lo < hi:
            mid = (lo + hi) // 2
            if self.toks[mid][2] <= pos: lo = mid + 1
            else: hi = mid
        return min(lo, len(self.toks) - 1)

    def items(self, lo=None, hi=None):
        """The items of the tokens lo..hi, or None if they aren't all items."""
        lo, hi = 0 if lo is None else lo, len(self.toks) if hi is None else hi
        out, i = [], lo
        while i < hi:
            if self.t(i) == "#" and self.t(i + 1) == "!" and self.t(i + 2) == "[":
                i = self.match.get(i + 2, hi) + 1; continue
            if self.t(i) == ";": i += 1; continue
            it = self.item(i, hi)
            if it is None: return None
            out.append(it); i = it.end + 1
        return out

    def item(self, start, hi):
        i = start
        while self.t(i) == "#" and self.t(i + 1) == "[": i = self.match.get(i + 1, hi) + 1
        head = i
        if self.t(i) == "pub":
            i += 1
            if self.t(i) == "(" and self.t(i + 1) in ("crate", "super", "self", "in"): i = self.match[i] + 1
        while True:
            w, x = self.t(i), self.t(i + 1)
            if w in ("default", "safe") and self.toks[min(i + 1, len(self.toks) - 1)][0] == "id": i += 1
            elif w == "unsafe" and x not in ("{",): i += 1
            elif w == "async" and x in ("fn", "unsafe"): i += 1
            elif w == "const" and x in ("fn", "unsafe", "async", "extern"): i += 1
            elif w == "extern" and self.toks[i + 1][0] == "lit" and self.t(i + 2) in ("fn", "unsafe"): i += 2
            elif w == "extern" and x == "fn": i += 1
            else: break
        if i >= hi: return None
        w, kind = self.t(i), None
        if w in ("fn", "struct", "enum", "trait", "mod", "impl"): kind = w
        elif w == "union" and self.toks[i + 1][0] == "id" and self.t(i + 2) in ("{", "<", "where"): kind = "union"
        elif w == "extern" and self.t(i + 1) == "crate": kind = "extern crate"
        elif w == "extern": kind = "extern"
        elif w == "macro_rules" and self.t(i + 1) == "!": kind = "macro_rules"
        elif w in ("type", "const", "static", "use"): kind = w
        else:
            j = i
            while self.t(j) in (":", "$") or self.toks[min(j, hi - 1)][0] == "id":
                j += 1
                if j >= hi: return None
            if self.t(j) != "!" or j == i: return None
            kind = "call"
        name = self.t(i + 1)
        if kind in ("static",) and name == "mut": name = self.t(i + 2)
        if kind == "macro_rules": name = self.t(i + 2)
        if kind == "extern crate": name = self.t(i + 2)
        if kind == "call": name = self.t(i)
        j, body, where = i + 1, None, False
        braces = kind in ("fn", "struct", "enum", "union", "trait", "mod", "impl", "extern", "macro_rules", "call")
        while j < hi:
            c = self.t(j)
            where = where or c == "where"
            if c in PAIRS and self.toks[j][0] == "p":
                close = self.match.get(j)
                if close is None or close >= hi: return None
                if c == "{" and braces and (self.t(j - 1) not in ("<", ",", "=") or where and self.t(j - 1) == ","):
                    body = (j, close); j = close; break
                j = close
            elif c == ";" : break
            j += 1
        if j >= hi: return None
        if kind == "impl": name = re.sub(r"\s+", " ", self.text[self.toks[i][1]:self.toks[body[0]][1]]).strip() if body else "impl"
        if kind in ("use", "call"): name = re.sub(r"\s+", " ", self.text[self.toks[i][1]:self.toks[min(j, i + 12)][2]])
        kids = []
        if body and kind in ("mod", "impl", "trait", "extern"): kids = self.items(body[0] + 1, body[1]) or []
        return Item(kind, name, start, head, j, body, kids, i)

    def path_to(self, n):
        """The items around token n, outermost first. It also looks into a macro call's braces, if they hold items."""
        out, level = [], self.items() or self.loose(0, len(self.toks))
        while True:
            it = next((x for x in level if x.start <= n <= x.end), None)
            if it is None: return out
            out.append(it)
            if it.children: level = it.children; continue
            if it.kind == "call":
                best, o = None, n
                for o in range(n, it.head, -1):
                    if self.t(o) == "{" and self.match.get(o, 0) >= n:
                        got = self.items(o + 1, self.match[o])
                        if got: best = got
                        elif best: break
                if best: level = best; continue
            return out

    def loose(self, lo, hi):
        """Items, skipping what isn't one."""
        out, i = [], lo
        while i < hi:
            it = self.item(i, hi)
            if it: out.append(it); i = it.end + 1
            else: i = self.match.get(i, i) + 1 if self.t(i) in PAIRS else i + 1
        return out

    def statement(self, n, body):
        """The innermost statement around token n in a body, as (first token, last token, has a semicolon)."""
        o, depth = n, 0
        if self.t(o) in PAIRS: o -= 1
        while o > body[0]:
            c = self.t(o)
            if c in ")]}" and self.toks[o][0] == "p": o = self.match.get(o, o) - 1; continue
            if c == "{" : break
            o -= 1
        while True:
            # o is an opening brace: is it a block? A struct literal has `name:` or `name,` after it.
            if o <= body[0]: o = body[0]; break
            a, b = self.t(o + 1), self.t(o + 2)
            literal = self.toks[o + 1][0] == "id" and (b == "," or b == ":" and self.t(o + 3) != ":" or b == "}" and self.toks[o - 1][0] == "id" and self.t(o - 1)[0].isupper())
            head = o - 1
            while head > body[0] and self.t(head) not in (";", "{", "}"):
                head = self.match[head] - 1 if self.t(head) in (")", "]") and head in self.match else head - 1
            if not literal and self.t(head + 1) != "match" and "match" not in [self.t(x) for x in range(head + 1, o)]: break
            o -= 1
            while o > body[0] and self.t(o) != "{":
                o = self.match.get(o, o) - 1 if self.t(o) in (")", "]", "}") else o - 1
        first, i = o + 1, o + 1
        while i < self.match[o]:
            c = self.t(i)
            if c == ";":
                if i >= n: return first, i, True
                first = i + 1
            elif c in PAIRS:
                close = self.match[i]
                nxt = self.t(close + 1)
                ends = c == "{" and nxt not in (".", "?", ";", ",", ")", "else", "as") and self.t(first) in ("if", "match", "for", "while", "loop", "unsafe", "{", "'")
                if ends and nxt != "}":
                    if close >= n: return first, close, False
                    first = close + 1
                i = close
            i += 1
        return first, self.match[o] - 1, False
