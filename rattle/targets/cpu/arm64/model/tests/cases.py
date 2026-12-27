# By the Rattled project, with the kinds of instructions and the choice of values of roscopeco's port to ARM64.
# SPDX-License-Identifier: Apache-2.0
"""Random cases for each instruction of the model: a word of code, and the state that it starts in.

To the port's kinds this adds every offset, SP as a base, X18 and X30, accesses that may trap, and words with changed bits.
"""

import random

EDGES = [
    0,
    1,
    2,
    3,
    31,
    32,
    33,
    63,
    64,
    65,
    127,
    128,
    255,
    2**15,
    2**16 - 1,
    2**31 - 1,
    2**31,
    2**32 - 1,
    2**32,
    2**32 + 1,
    2**63 - 1,
    2**63,
    2**63 + 1,
    2**64 - 1,
    2**64 - 2,
    0xFFFFFFFF00000000,
    0xFFFFFFFF80000000,
]
WINDOW, BLOCK = 256, 512  # the bytes of data and the words of code, as in cpu.c
MASK = 2**64 - 1

# How many words of each kind stand beside each other says how often it is drawn.
SIMPLE = """logic sum shift madd csel movz movk ubfm sbfm memory memory memory literal adr branch if if br cfinv adc ror div
    msub umulh csinc extr clz rbit bfm hint q q atomic atomic atomic nonzero subi ccmp cnt addv cmeq dup umov fmov f2 f2 f2 f1
    fma fma fcmp scvtf fcvtzs fcvtzs fcvt nzcv fromsp movesp acquire acquire""".split()  # noqa: SIM905
RICHER = """bitwise bitwise constant constant sums sums half sumi sumi carry movw field field field extract shifts divs madds long
    high turn turn select ccmpi rmif adrp call jump cbz move move move move move move order order prfm fccmp i2f f2i fmovw lanes
    lanes lanes lanes lanes shl shl mix mix addp tbl ext whole whole alone alone pairs cut cut longs grow shifti shifti dup1 ins
    movi flanes flanes fmla flane1 f2ilane i2flane fcvtl fcvtn""".split()  # noqa: SIM905
MISALIGNED = ["sp", "order", "acquire", "atomic"]


def bits(count):
    return random.getrandbits(count) if count else 0


def value():
    return random.choice([random.choice(EDGES), bits(64), bits(random.randrange(1, 65))])


def small(width):
    return random.choice([0, 1, width - 1, random.randrange(width)])


def float_bits(double):
    e, m = (11, 52) if double else (8, 23)
    ones, sign = (1 << e) - 1, bits(1) << (e + m)
    kind = random.randrange(10)
    if kind == 0:
        return sign  # zero
    if kind == 1:
        return sign | ones << m  # infinity
    if kind == 2:
        return sign | ones << m | 1 << (m - 1) | bits(m - 1)  # a quiet NaN
    if kind == 3:
        return sign | ones << m | (bits(m - 1) or 1)  # one that signals
    if kind == 4:
        return sign | bits(m) >> random.randrange(m)  # subnormal
    if kind == 5:
        return sign | random.choice([ones - 1, 1]) << m | random.choice([0, (1 << m) - 1, 1])
    if kind == 6:
        return sign | random.randrange(1, ones) << m | bits(m)
    near = (ones >> 1) + random.randrange(-3, 70 if bits(1) else 4)  # close to one, or to a whole number
    cut = random.randrange(m)
    return sign | near << m | bits(m) >> cut << cut


class Case:
    """The state is in numbers, or in ("D", offset into the data) and ("C", offset from the instruction)."""

    def __init__(self, kind, usable):
        self.kind, self.usable = kind, usable
        self.flags, self.sp = bits(4), ("D", 16 * random.randrange(16))
        self.x = [value() for _ in range(31)]
        self.v = [value() << 64 | value() for _ in range(32)]
        if bits(2) == 0:
            self.x[self.some()] = self.x[self.some()]
        self.word = getattr(self, "make_" + kind)()

    # Registers

    def some(self, *but):
        return random.choice([r for r in self.usable if r not in but])

    def reg(self):
        return random.choice([*self.usable, 31])

    def three(self, word, d=None, n=None, m=None):
        d, n, m = (self.reg() if r is None else r for r in (d, n, m))
        return word | m << 16 | n << 5 | d

    def aim(self, at, *but):
        """A base that points there."""
        if random.randrange(6) == 0 and 31 not in but:
            self.sp = ("D", at)
            if at % 16 == 0:
                return 31
        n = self.some(*but)
        self.x[n] = ("D", at)
        return n

    def lanes(self, size):
        ends = [0, 1, 2 ** (8 * size - 1), 2 ** (8 * size - 1) - 1, 2 ** (8 * size) - 1]
        return sum((random.choice(ends) if bits(1) else bits(8 * size)) << 8 * size * i for i in range(16 // size))

    def floats(self, double, *registers):
        size = 64 if double else 32
        for r in registers:
            self.v[r] = sum(float_bits(double) << size * i for i in range(128 // size))

    @staticmethod
    def jump():
        return random.choice([i for i in range(-200, 200) if i])

    # What the simple generator uses

    def make_logic(self):
        return self.three(random.choice([0b10001010000, 0b10101010000, 0b11001010000, 0b11101010000]) << 21)

    def make_sum(self):
        return self.three(random.choice([0b10001011000, 0b10101011000, 0b11001011000, 0b11101011000]) << 21)

    def make_shift(self):
        return self.three(0b10011010110 << 21 | random.choice([8, 9, 10]) << 10)

    def make_madd(self):
        return self.three(0b10011011000 << 21 | self.reg() << 10)

    def make_msub(self):
        return self.three(0b10011011000 << 21 | (32 | self.reg()) << 10)

    def make_csel(self):
        return self.three(0b10011010100 << 21 | bits(4) << 12)

    def make_csinc(self):
        return self.three(0b10011010100 << 21 | bits(4) << 12 | 1 << 10)

    def make_movz(self):
        return 0b110100101 << 23 | bits(2) << 21 | bits(16) << 5 | self.reg()

    def make_movk(self):
        return 0b111100101 << 23 | bits(2) << 21 | bits(16) << 5 | self.reg()

    def make_ubfm(self):
        return 0xD3400000 | small(64) << 10 | self.reg() << 5 | self.reg()

    def make_sbfm(self):
        return 0x93400000 | small(64) << 10 | self.reg() << 5 | self.reg()

    def make_bfm(self):
        return 0xB3400000 | small(64) << 10 | self.reg() << 5 | self.reg()

    def make_memory(self):
        mode, offset, t = random.choice([0, 0, 1, 3]), random.choice([-256, 255, -1, 0, 1, bits(9) - 256]), self.reg()
        at = random.randrange(WINDOW - 8)
        n = self.aim(at if mode == 1 else at - offset, *([t] if mode and t != 31 else []))
        return bits(2) << 30 | 0b1110000 << 23 | bits(1) << 22 | offset % 512 << 12 | mode << 10 | n << 5 | t

    def acquiring(self, size, at):
        """An `LDAPUR` from there."""
        offset = random.choice([-256, 255, -1, 0, 1, bits(9) - 256])
        return 0x19400000 | size << 30 | offset % 512 << 12 | self.aim(at - offset) << 5 | self.reg()

    def make_acquire(self):
        size = bits(2)
        return self.acquiring(size, random.randrange(WINDOW >> size) << size)

    def make_literal(self):
        return 0x98 << 24 | random.randrange(-200, 200) % 2**19 << 5 | self.reg()

    def make_adr(self):
        i = random.choice([bits(21), 2**20, 2**20 - 1, 2**21 - 1])
        return (i & 3) << 29 | 0x10 << 24 | i >> 2 << 5 | self.reg()

    def make_branch(self):
        return 5 << 26 | self.jump() % 2**26

    def make_if(self):
        return 0x54 << 24 | self.jump() % 2**19 << 5 | bits(4)

    def to_register(self, word):
        n = self.some()
        self.x[n] = ("C", 4 * self.jump())
        return word | n << 5

    def make_br(self):
        return self.to_register(0xD61F0000)

    def make_fromsp(self):
        return 0x910003E0 | self.some()

    def make_movesp(self):
        if bits(1):
            self.sp = value()
        return random.choice([0x910003FF, 0xD10003FF]) | random.choice([16 * bits(8), bits(12), 0, 4095]) << 10

    def make_cfinv(self):
        return 0xD500401F

    def make_adc(self):
        return self.three(random.choice([0b10111010000, 0b11111010000]) << 21)

    def make_ror(self):
        return self.three(0b10011010110 << 21 | 11 << 10)

    def make_div(self):
        return self.three(0b10011010110 << 21 | random.choice([2, 3]) << 10)

    def make_umulh(self):
        return self.three(0b10011011110 << 21 | 31 << 10)

    def make_extr(self):
        return self.three(0b10010011110 << 21 | small(64) << 10)

    def make_clz(self):
        return 0xDAC01000 | self.reg() << 5 | self.reg()

    def make_rbit(self):
        return 0xDAC00000 | self.reg() << 5 | self.reg()

    def make_hint(self):
        return random.choice([0xD503201F, 0xD503203F, 0xD50339BF, 0xD5033BBF])

    def make_nonzero(self):
        t = self.reg()
        if t != 31 and bits(1):
            self.x[t] = random.choice([0, 2**32])
        return 0xB5 << 24 | self.jump() % 2**19 << 5 | t

    def make_subi(self):
        return 0xD1000000 | random.choice([bits(12), 0, 4095]) << 10 | self.some() << 5 | self.some()

    def make_ccmp(self):
        return 0xFA400000 | self.reg() << 16 | bits(4) << 12 | self.reg() << 5 | bits(4)

    def make_cnt(self):
        return 0x0E205800 | bits(5) << 5 | bits(5)

    def make_addv(self):
        return 0x0E31B800 | bits(5) << 5 | bits(5)

    def make_nzcv(self):
        return random.choice([0xD53B4200, 0xD51B4200]) | self.reg()

    def make_scvtf(self):
        return random.choice([0x9E220000, 0x9E620000]) | self.reg() << 5 | bits(5)

    def make_atomic(self):
        size, own, t = bits(2), self.reg(), self.reg()
        at = random.randrange(WINDOW - 8) >> size << size
        n = self.aim(at)
        if own not in (n, 31) and random.random() < 0.6:  # a comparison that holds
            found = int.from_bytes(bytes((i * 37 + 11) % 256 for i in range(at, at + (1 << size))), "little")
            self.x[own] = found | bits(64) >> 8 * (1 << size) << 8 * (1 << size)
        return random.choice([0x38E08000, 0x38E00000, 0x08E0FC00]) | size << 30 | own << 16 | n << 5 | t

    def make_q(self):
        offset = random.choice([-256, 255, bits(9) - 256])
        n = self.aim(random.randrange(WINDOW - 16) - offset)
        return random.choice([0x3CC00000, 0x3C800000]) | offset % 512 << 12 | n << 5 | bits(5)

    def make_cmeq(self):
        d, n, m = bits(5), bits(5), bits(5)
        half = 64 * bits(1)
        if bits(2):
            self.v[m] = self.v[m] & ~(MASK << half) | self.v[n] & MASK << half
        return 0x6EE08C00 | m << 16 | n << 5 | d

    def make_dup(self):
        return 0x4E080400 | bits(5) << 5 | bits(5)

    def make_umov(self):
        return random.choice([0x4E083C00, 0x4E183C00]) | bits(5) << 5 | self.reg()

    def make_fmov(self):
        return random.choice(
            [0x9E670000 | self.reg() << 5 | bits(5), 0x9E660000 | bits(5) << 5 | self.reg(), 0x1E260000 | bits(5) << 5 | self.reg()]
        )

    def floating(self, double, *registers):
        """Floats low in these registers, below bits that don't count."""
        size = 64 if double else 32
        for r in registers:
            self.v[r] = bits(128) >> size << size | float_bits(double)

    def make_f2(self):
        double, d, n, m = bits(1), bits(5), bits(5), bits(5)
        self.floating(double, n, m)
        if bits(3) == 0:
            self.v[m] = self.v[n]
        return random.choice([0x1E202800, 0x1E203800, 0x1E200800, 0x1E201800]) | double << 22 | m << 16 | n << 5 | d

    def make_f1(self):
        double, n = bits(1), bits(5)
        self.floating(double, n)
        op = random.choice([0x1E21C000, 0x1E244000, 0x1E24C000, 0x1E254000, 0x1E25C000])
        return op | double << 22 | n << 5 | bits(5)

    def make_fma(self):
        double, d, n, m, a = bits(1), bits(5), bits(5), bits(5), bits(5)
        self.floating(double, n, m, a)
        if random.random() < 0.2:  # an infinity times zero, beside a NaN
            one, other = random.choice([(n, m), (m, n)])
            ones, low = (0x7FF << 52, 51) if double else (0xFF << 23, 22)
            self.v[one], self.v[other], self.v[a] = ones, 0, ones | 1 << random.choice([low, 3]) | 4
        return 0x1F000000 | double << 22 | m << 16 | a << 10 | n << 5 | d

    def make_fcmp(self):
        double, n, m = bits(1), bits(5), bits(5)
        self.floating(double, n, m)
        if bits(2) == 0:
            self.v[m] = self.v[n]
        return 0x1E202000 | double << 22 | m << 16 | n << 5

    def make_fcvtzs(self):
        double, n = bits(1), bits(5)
        self.floating(double, n)
        return 0x9E380000 | double << 22 | n << 5 | self.reg()

    def make_fcvt(self):
        double, n = bits(1), bits(5)
        self.floating(double, n)
        return (0x1E624000 if double else 0x1E22C000) | n << 5 | bits(5)

    # What only optimized code uses

    def make_bitwise(self):
        wide = bits(1)
        return self.three(0x0A000000 | wide << 31 | bits(2) << 29 | bits(3) << 21 | small(64 if wide else 32) << 10)

    def make_constant(self):
        wide, op = bits(1), bits(2)
        while True:
            n, imms = bits(1) & wide, bits(6)
            size = n << 6 | ~imms & 63
            if size > 1:
                ones = (1 << size.bit_length() - 1) - 1
                if imms & ones != ones:
                    break
        return (
            0x12000000
            | wide << 31
            | op << 29
            | n << 22
            | bits(6 if wide else 5) << 16
            | imms << 10
            | self.reg() << 5
            | (self.reg() if op == 3 else self.some())
        )

    def make_sums(self):
        wide = bits(1)
        return self.three(0x0B000000 | wide << 31 | bits(2) << 29 | random.randrange(3) << 22 | small(64 if wide else 32) << 10)

    def make_half(self):
        sets = bits(1)
        return self.three(0x0B204000 | bits(2) << 30 | sets << 29 | bits(1) << 15, self.reg() if sets else self.some(), self.some())

    def make_sumi(self):
        sets = bits(1)
        return (
            0x11000000
            | bits(2) << 30
            | sets << 29
            | bits(1) << 22
            | random.choice([bits(12), 0, 4095]) << 10
            | self.some() << 5
            | (self.reg() if sets else self.some())
        )

    def make_carry(self):
        return self.three(0x1A000000 | bits(3) << 29)

    def make_movw(self):
        wide = bits(1)
        return (
            0x12800000
            | wide << 31
            | random.choice([0, 2, 3]) << 29
            | bits(2 if wide else 1) << 21
            | random.choice([bits(16), 0, 65535]) << 5
            | self.reg()
        )

    def make_field(self):
        wide = bits(1)
        size = 64 if wide else 32
        return (
            0x13000000
            | wide << 31
            | random.randrange(3) << 29
            | wide << 22
            | small(size) << 16
            | small(size) << 10
            | self.reg() << 5
            | self.reg()
        )

    def make_extract(self):
        wide = bits(1)
        return self.three(0x13800000 | wide << 31 | wide << 22 | small(64 if wide else 32) << 10)

    def make_shifts(self):
        return self.three(0x1AC02000 | bits(1) << 31 | bits(2) << 10)

    def make_divs(self):
        return self.three(0x1AC00800 | bits(1) << 31 | bits(1) << 10)

    def make_madds(self):
        return self.three(0x1B000000 | bits(1) << 31 | bits(1) << 15 | self.reg() << 10)

    def make_long(self):
        return self.three(random.choice([0x9B200000, 0x9BA00000]) | self.reg() << 10)

    def make_high(self):
        return self.three(random.choice([0x9B407C00, 0x9BC07C00]))

    def make_turn(self):
        wide = bits(1) << 31
        return random.choice([0x5AC00000 | wide, 0x5AC01000 | wide, 0xDAC00C00, 0x5AC00800]) | self.reg() << 5 | self.reg()

    def make_select(self):
        return self.three(0x1A800000 | bits(2) << 30 | bits(4) << 12 | bits(1) << 10)

    def make_ccmpi(self):
        return 0x7A400800 | bits(1) << 31 | bits(5) << 16 | bits(4) << 12 | self.reg() << 5 | bits(4)

    def make_rmif(self):
        return 0xBA000400 | bits(6) << 15 | self.reg() << 5 | bits(4)

    def make_adrp(self):
        i = random.choice([bits(21), 2**20, 2**20 - 1])
        return 0x90000000 | (i & 3) << 29 | i >> 2 << 5 | self.reg()

    def make_call(self):
        return 0x94000000 | self.jump() % 2**26

    def make_jump(self):
        return self.to_register(random.choice([0xD63F0000, 0xD65F0000]))

    def make_cbz(self):
        t = self.reg()
        if t != 31 and bits(1):
            self.x[t] = random.choice([0, 2**32])
        return 0x34000000 | bits(1) << 31 | self.jump() % 2**19 << 5 | t

    def make_move(self):
        by_vector = bits(1)
        log = random.randrange(5 if by_vector else 4)
        at, t = random.randrange(WINDOW - (1 << log)), bits(5) if by_vector else self.reg()
        if by_vector:
            word = 0x3C000000 | log % 4 << 30 | (bits(1) | (2 if log == 4 else 0)) << 22
        else:
            word = 0x38000000 | log << 30 | random.randrange([4, 4, 3, 2][log]) << 22
        how = random.randrange(5)
        if how < 2:
            offset = random.choice([bits(12), 0, 4095])
            return word | 1 << 24 | offset << 10 | self.aim(at - (offset << log)) << 5 | t
        if how == 2:
            m, shift = self.some(), bits(1)
            if isinstance(self.x[m], tuple):
                self.x[m] = value()
            n = self.aim(at - (self.x[m] << (log if shift else 0)), m)  # which may wrap around
            return word | 0x00206800 | m << 16 | shift << 12 | n << 5 | t
        mode, offset = random.choice([0, 1, 3]), random.choice([-256, 255, bits(9) - 256])
        n = self.aim(at if mode == 1 else at - offset, *([t] if mode and t != 31 and not by_vector else []))
        return word | offset % 512 << 12 | mode << 10 | n << 5 | t

    def make_order(self):
        log = bits(2)
        n = self.aim(random.randrange(WINDOW - 8) >> log << log)
        return random.choice([0x08DFFC00, 0x089FFC00]) | log << 30 | n << 5 | self.reg()

    def make_prfm(self):
        return 0xF9800000 | self.some() << 5

    def make_fccmp(self):
        double, n, m = bits(1), bits(5), bits(5)
        self.floating(double, n, m)
        return 0x1E200400 | double << 22 | m << 16 | bits(4) << 12 | n << 5 | bits(4)

    def make_i2f(self):
        return 0x1E220000 | bits(1) << 31 | bits(1) << 22 | self.reg() << 5 | bits(5)

    def make_f2i(self):
        double, n = bits(1), bits(5)
        self.floating(double, n)
        return 0x1E380000 | bits(1) << 31 | double << 22 | n << 5 | self.reg()

    def make_fmovw(self):
        return 0x1E270000 | self.reg() << 5 | bits(5)

    def on_lanes(self, log):
        """Three vector registers, two of them with telling lanes."""
        d, n, m = bits(5), bits(5), bits(5)
        self.v[n], self.v[m] = self.lanes(1 << log), self.lanes(1 << log)
        if random.randrange(5) == 0:
            self.v[m] = self.v[n]
        return m << 16 | n << 5 | d

    def make_lanes(self):
        word, has_64 = random.choice(
            [
                (0x0E208400, 1),
                (0x2E208400, 1),
                (0x0E209C00, 0),
                (0x2E208C00, 1),
                (0x0E203400, 1),
                (0x2E203400, 1),
                (0x0E206C00, 0),
                (0x0E206400, 0),
                (0x2E206C00, 0),
                (0x2E206400, 0),
                (0x0E200C00, 1),
                (0x2E200C00, 1),
                (0x0E202C00, 1),
                (0x2E202C00, 1),
                (0x2E207400, 0),
            ]
        )
        log = random.randrange(4 if has_64 else 3)
        return word | (bits(1) if log < 3 else 1) << 30 | log << 22 | self.on_lanes(log)

    def make_shl(self):
        log = bits(2)
        size, word = 8 << log, self.on_lanes(log)
        by = [
            random.choice([bits(8), bits(4), 256 - bits(4), size, 256 - size, size - 1, 64, 192]) % 256 for _ in range(128 // size)
        ]
        self.v[word >> 16 & 31] = sum((bits(size) >> 8 << 8 | b) << size * i for i, b in enumerate(by))
        return random.choice([0x4E204400, 0x6E204400]) | log << 22 | word

    def make_mix(self):
        log = bits(2)
        return (
            random.choice([0x4E003800, 0x4E007800, 0x4E001800, 0x4E005800, 0x4E002800, 0x4E006800]) | log << 22 | self.on_lanes(log)
        )

    def make_addp(self):
        return 0x4EA0BC00 | self.on_lanes(2)

    def make_tbl(self):
        word = self.on_lanes(0)
        self.v[word >> 16 & 31] = sum(random.choice([bits(4), bits(5), bits(8)]) << 8 * i for i in range(16))
        return 0x4E000000 | word

    def make_ext(self):
        return 0x6E000000 | bits(4) << 11 | self.on_lanes(0)

    def make_whole(self):
        return random.choice([0x0E201C00, 0x0E601C00, 0x0EA01C00, 0x2E201C00, 0x2E601C00]) | bits(1) << 30 | self.on_lanes(3)

    def on_one(self, log):
        return self.on_lanes(log) & 0x3FF

    def make_alone(self):
        log = bits(2)
        to_vector = random.choice([0x6E205800, 0x4E20B800 | log << 22, 0x6E20B800 | log << 22, 0x4EA00800, 0x4E71B800])
        to_register = 0x0E023C00 | self.on_one(1) & ~31 | self.reg()
        return to_register if bits(2) == 0 else to_vector | self.on_one(log)

    def make_pairs(self):
        log = random.randrange(3)
        return 0x6E202800 | log << 22 | self.on_one(log)

    def make_cut(self):
        log = random.randrange(3)
        return (
            random.choice([0x0E212800, 0x0E214800, 0x2E214800, 0x2E212800]) | bits(1) << 30 | log << 22 | self.on_one(log + bits(1))
        )

    def make_longs(self):
        log = random.randrange(3)
        return random.choice([0x0E20C000, 0x2E20C000]) | bits(1) << 30 | log << 22 | self.on_lanes(log)

    def make_grow(self):
        log = random.randrange(3)
        return random.choice([0x0F00A400, 0x2F00A400]) | bits(1) << 30 | 8 << log << 16 | self.on_one(log)

    def make_shifti(self):
        log = bits(2)
        size = 8 << log
        return random.choice([0x4F005400, 0x6F000400, 0x4F000400]) | size + small(size) << 16 | self.on_one(log)

    def make_dup1(self):
        log = bits(2)
        return random.choice(
            [0x4E000400 | (random.randrange(16 >> log) << log + 1 | 1 << log) << 16 | bits(5) << 5, 0x4E080C00 | self.reg() << 5]
        ) | bits(5)

    def make_ins(self):
        log = bits(2)
        to, source = (random.randrange(16 >> log) << log for _ in range(2))
        return 0x6E000400 | (to << 1 | 1 << log) << 16 | source << 11 | bits(5) << 5 | bits(5)

    def make_movi(self):
        return random.choice([0x0F00E400, 0x0F000400, 0x0F006400]) | bits(1) << 30 | bits(3) << 16 | bits(5) << 5 | bits(5)

    def make_flanes(self):
        double, d, n, m = bits(1), bits(5), bits(5), bits(5)
        self.floats(double, d, n, m)
        if bits(3) == 0:
            self.v[m] = self.v[n]
        op = random.choice([0x4E20D400, 0x4EA0D400, 0x6E20DC00, 0x6E20FC00, 0x4E20E400, 0x6E20E400, 0x6EA0E400])
        return op | double << 22 | m << 16 | n << 5 | d

    def make_fmla(self):
        double, d, n, m = bits(1), bits(5), bits(5), bits(5)
        self.floats(double, d, n, m)
        return 0x4E20CC00 | double << 22 | m << 16 | n << 5 | d

    def on_floats(self, double):
        n = bits(5)
        self.floats(double, n)
        return n << 5 | bits(5)

    def make_flane1(self):
        double = bits(1)
        return random.choice([0x6EA1F800, 0x4E218800, 0x4E219800, 0x4EA18800, 0x4EA19800]) | double << 22 | self.on_floats(double)

    def make_f2ilane(self):
        double = bits(1)
        return 0x4EA1B800 | double << 22 | self.on_floats(double)

    def make_i2flane(self):
        double = bits(1)
        return 0x4E21D800 | double << 22 | self.on_one(3 if double else 2)

    def make_fcvtl(self):
        return 0x0E617800 | self.on_floats(False)

    def make_fcvtn(self):
        return 0x0E616800 | self.on_floats(True)


class Misaligned(Case):
    """An access that the proofs forbid, though a processor may let it through. SP isn't a multiple of 16, or an ordered or atomic
    access isn't at a multiple of its size."""

    def make_sp(self):
        self.sp = ("D", 16 * random.randrange(4, 12) + random.randrange(1, 16))
        size = bits(2)
        return random.choice([0x38000000 | size << 30 | bits(1) << 22, 0x39000000 | size << 30 | bits(1) << 22,
                              0x3CC00000, 0x3C800000]) | 31 << 5 | self.reg()  # fmt: skip

    def between(self):
        size = 1 + random.randrange(3)
        n = self.some()
        self.x[n] = ("D", (random.randrange(1, 28) << size) + random.randrange(1, 1 << size))
        return size << 30 | n << 5 | self.reg()

    def make_order(self):
        return random.choice([0x08DFFC00, 0x089FFC00]) | self.between()

    def make_acquire(self):
        size = 1 + random.randrange(3)
        return self.acquiring(size, (random.randrange(1, 28) << size) + random.randrange(1, 1 << size))

    def make_atomic(self):
        return random.choice([0x38E08000, 0x38E00000, 0x08E0FC00]) | self.reg() << 16 | self.between()


class Changed(Case):
    """A word of some kind with a few bits changed, or any word: does the model read a word that a processor refuses?"""

    def __init__(self, usable):
        super().__init__(random.choice(SIMPLE + RICHER), usable)
        if bits(3) == 0:
            self.word = bits(32)
        for _ in range(random.choice([1, 1, 2, 3])):
            self.word ^= 1 << bits(5)

    def meets_another(self):
        """Whether it is a branch to the instruction of another case, which would run too."""
        by_26, by_19 = self.word % 2**26, self.word >> 5 & 0x7FFFF
        is_far = self.word >> 26 & 31 == 0b00101 and by_26 and by_26 % BLOCK == 0
        return is_far or (self.word >> 24 in (0x54, 0x34, 0x35, 0xB4, 0xB5) and by_19 and by_19 % BLOCK == 0)


def written(value):
    if isinstance(value, tuple):
        return f"{value[0]}{value[1] & MASK:x}"
    return f"{value:x}"


def make(seed, count, kinds, usable):
    """So many cases of these kinds, where `all`, `changed` and `misaligned` stand for several."""
    random.seed(seed)
    every, made = SIMPLE + RICHER, []
    while len(made) < count:
        kind = random.choice(kinds)
        if kind == "changed":
            it = Changed(usable)
            if len(usable) < 31 and any(it.word >> low & 31 not in [*usable, 31] for low in (0, 5, 10, 16)):
                continue  # It may name the register that the system uses.
            if it.meets_another():
                continue
        elif kind == "misaligned":
            it = Misaligned(random.choice(MISALIGNED), usable)
        else:
            it = Case(random.choice(every) if kind == "all" else kind, usable)
            kind = it.kind
        state = [it.flags, it.sp, *it.x]
        line = " ".join([f"{it.word:x}", *map(written, state), *(f"{v:032x}" for v in it.v)])
        made.append({"kind": kind, "word": it.word, "line": line})
    return made
