# -*- coding: utf-8 -*-
"""A QR code for an address (the phone opens it with its camera): the
"Favourites from the phone" and "Remote in the browser" screens.

Pure Python, no Enigma2 imports and no library (a box has no Pillow,
no qrcode): byte mode, error correction level M, versions 1 to 10 (an
address up to 213 bytes), the mask chosen by the standard's penalty
rules. matrix(text) gives the modules (True = dark); png(text, path)
writes the picture with vavoo_store's PNG writer, a quiet zone of 4
modules round it.
"""
from __future__ import absolute_import, division, print_function

import sys

PY2 = sys.version_info[0] == 2

# Version -> (total codewords, EC codewords per block, blocks in group 1,
# data codewords each, blocks in group 2, data codewords each) - level M.
_M_BLOCKS = {
    1: (26, 10, 1, 16, 0, 0),
    2: (44, 16, 1, 28, 0, 0),
    3: (70, 26, 1, 44, 0, 0),
    4: (100, 18, 2, 32, 0, 0),
    5: (134, 24, 2, 43, 0, 0),
    6: (172, 16, 4, 27, 0, 0),
    7: (196, 18, 4, 31, 0, 0),
    8: (242, 22, 2, 38, 2, 39),
    9: (292, 22, 3, 36, 2, 37),
    10: (346, 26, 4, 43, 1, 44),
}
_ALIGNMENT = {
    1: (), 2: (6, 18), 3: (6, 22), 4: (6, 26), 5: (6, 30), 6: (6, 34),
    7: (6, 22, 38), 8: (6, 24, 42), 9: (6, 26, 46), 10: (6, 28, 50),
}
MAX_VERSION = 10
_EC_M = 0            # level M's two bits in the format information

# ------------------------------------------------------------ Galois field

_EXP = [0] * 512
_LOG = [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _mul(a, b):
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]


def _generator(degree):
    poly = [1]
    for i in range(degree):
        out = [0] * (len(poly) + 1)
        for j, coef in enumerate(poly):
            out[j] ^= coef
            out[j + 1] ^= _mul(coef, _EXP[i])
        poly = out
    return poly


def _ec_codewords(data, degree):
    gen = _generator(degree)
    rest = list(data) + [0] * degree
    for i in range(len(data)):
        coef = rest[i]
        if coef:
            for j in range(1, len(gen)):
                rest[i + j] ^= _mul(gen[j], coef)
    return rest[len(data):]


# --------------------------------------------------------------- the data

def _as_bytes(text):
    if isinstance(text, bytes):
        return bytearray(text)
    return bytearray(text.encode("utf-8"))


def _data_capacity(version):
    _total, _ec, b1, d1, b2, d2 = _M_BLOCKS[version]
    return b1 * d1 + b2 * d2


def choose_version(data_len):
    """The smallest version that holds `data_len` bytes, or None."""
    for version in range(1, MAX_VERSION + 1):
        count_bits = 8 if version < 10 else 16
        if 4 + count_bits + 8 * data_len <= 8 * _data_capacity(version):
            return version
    return None


def _codewords(data, version):
    bits = []

    def put(value, length):
        for i in range(length - 1, -1, -1):
            bits.append((value >> i) & 1)
    put(0b0100, 4)                                   # byte mode
    put(len(data), 8 if version < 10 else 16)
    for byte in data:
        put(byte, 8)
    capacity = 8 * _data_capacity(version)
    put(0, min(4, capacity - len(bits)))             # terminator
    while len(bits) % 8:
        bits.append(0)
    words = [int("".join(str(b) for b in bits[i:i + 8]), 2)
             for i in range(0, len(bits), 8)]
    pad = (0xEC, 0x11)
    i = 0
    while len(words) < capacity // 8:
        words.append(pad[i % 2])
        i += 1
    # blocks, their error correction, interleaved
    _total, ec_len, b1, d1, b2, d2 = _M_BLOCKS[version]
    blocks = []
    pos = 0
    for count, size in ((b1, d1), (b2, d2)):
        for _n in range(count):
            blocks.append(words[pos:pos + size])
            pos += size
    ecs = [_ec_codewords(block, ec_len) for block in blocks]
    out = []
    for i in range(max(len(b) for b in blocks)):
        for block in blocks:
            if i < len(block):
                out.append(block[i])
    for i in range(ec_len):
        for ec in ecs:
            out.append(ec[i])
    return out


# --------------------------------------------------------------- the grid

def _bch_format(mask):
    data = (_EC_M << 3) | mask
    value = data << 10
    for i in range(14, 9, -1):
        if value & (1 << i):
            value ^= 0x537 << (i - 10)
    return ((data << 10) | value) ^ 0x5412


def _bch_version(version):
    value = version << 12
    for i in range(17, 11, -1):
        if value & (1 << i):
            value ^= 0x1F25 << (i - 12)
    return (version << 12) | value


class _Grid(object):
    def __init__(self, version):
        self.size = 17 + 4 * version
        self.dark = [[False] * self.size for _r in range(self.size)]
        self.fixed = [[False] * self.size for _r in range(self.size)]
        self.version = version

    def set(self, row, col, dark, fixed=True):
        self.dark[row][col] = dark
        if fixed:
            self.fixed[row][col] = True

    def functions(self):
        size = self.size
        for row, col in ((0, 0), (0, size - 7), (size - 7, 0)):
            for r in range(-1, 8):
                for c in range(-1, 8):
                    rr, cc = row + r, col + c
                    if not (0 <= rr < size and 0 <= cc < size):
                        continue
                    # (the 3x3 centre and the outer ring dark; the
                    # separator round it light)
                    ring = max(abs(r - 3), abs(c - 3))
                    self.set(rr, cc, ring in (0, 1, 3))
        for i in range(8, size - 8):
            self.set(6, i, i % 2 == 0)
            self.set(i, 6, i % 2 == 0)
        centres = _ALIGNMENT[self.version]
        last = len(centres) - 1
        for i, r in enumerate(centres):
            for j, c in enumerate(centres):
                if (i, j) in ((0, 0), (0, last), (last, 0)):
                    continue                         # (over a finder)
                for dr in range(-2, 3):
                    for dc in range(-2, 3):
                        self.set(r + dr, c + dc,
                                 max(abs(dr), abs(dc)) != 1)
        # the format areas (written later) and the dark module
        for i in range(9):
            self.fixed[8][i] = self.fixed[i][8] = True
        for i in range(8):
            self.fixed[8][size - 1 - i] = True
            self.fixed[size - 1 - i][8] = True
        self.set(size - 8, 8, True)
        if self.version >= 7:
            bits = _bch_version(self.version)
            for i in range(18):
                bit = bool((bits >> i) & 1)
                a, b = i // 3, size - 11 + i % 3
                self.set(a, b, bit)
                self.set(b, a, bit)

    def place(self, codewords):
        bits = []
        for word in codewords:
            for i in range(7, -1, -1):
                bits.append((word >> i) & 1)
        size = self.size
        index = 0
        upward = True
        col = size - 1
        while col > 0:
            if col == 6:
                col -= 1
            rows = range(size - 1, -1, -1) if upward else range(size)
            for row in rows:
                for c in (col, col - 1):
                    if self.fixed[row][c]:
                        continue
                    bit = bits[index] if index < len(bits) else 0
                    index += 1
                    self.dark[row][c] = bool(bit)
            upward = not upward
            col -= 2

    def masked(self, mask):
        test = _MASKS[mask]
        size = self.size
        out = [list(row) for row in self.dark]
        for r in range(size):
            for c in range(size):
                if not self.fixed[r][c] and test(r, c):
                    out[r][c] = not out[r][c]
        bits = _bch_format(mask)
        for i in range(15):
            bit = bool((bits >> i) & 1)
            # beside the top left finder (bit 0 at the top)...
            if i < 6:
                out[i][8] = bit
            elif i < 8:
                out[i + 1][8] = bit
            elif i == 8:
                out[8][7] = bit
            else:
                out[8][14 - i] = bit
            # ...and the copy: under the top right finder, then beside
            # the bottom left one
            if i < 8:
                out[8][size - 1 - i] = bit
            else:
                out[size - 15 + i][8] = bit
        out[size - 8][8] = True
        return out


_MASKS = (
    lambda r, c: (r + c) % 2 == 0,
    lambda r, c: r % 2 == 0,
    lambda r, c: c % 3 == 0,
    lambda r, c: (r + c) % 3 == 0,
    lambda r, c: (r // 2 + c // 3) % 2 == 0,
    lambda r, c: (r * c) % 2 + (r * c) % 3 == 0,
    lambda r, c: ((r * c) % 2 + (r * c) % 3) % 2 == 0,
    lambda r, c: ((r + c) % 2 + (r * c) % 3) % 2 == 0,
)


def _penalty(grid):
    size = len(grid)
    score = 0
    lines = grid + [[grid[r][c] for r in range(size)] for c in range(size)]
    for line in lines:
        run = 1
        for i in range(1, size):
            if line[i] == line[i - 1]:
                run += 1
            else:
                if run >= 5:
                    score += run - 2
                run = 1
        if run >= 5:
            score += run - 2
        text = u"".join(u"1" if x else u"0" for x in line)
        score += 40 * (text.count(u"10111010000") +
                       text.count(u"00001011101"))
    for r in range(size - 1):
        for c in range(size - 1):
            v = grid[r][c]
            if v == grid[r][c + 1] == grid[r + 1][c] == grid[r + 1][c + 1]:
                score += 3
    dark = sum(sum(1 for x in row if x) for row in grid)
    percent = dark * 100 // (size * size)
    score += 10 * (abs(percent - 50) // 5)
    return score


def matrix(text, mask=None):
    """The QR code of `text` (UTF-8): a square list of rows of booleans
    (True = dark), no quiet zone. ValueError when it is too long for
    version 10 (213 bytes)."""
    data = _as_bytes(text)
    version = choose_version(len(data))
    if version is None:
        raise ValueError("Too long for a QR code: %d bytes" % len(data))
    grid = _Grid(version)
    grid.functions()
    grid.place(_codewords(data, version))
    if mask is not None:
        return grid.masked(mask)
    best = None
    for each in range(8):
        candidate = grid.masked(each)
        score = _penalty(candidate)
        if best is None or score < best[0]:
            best = (score, candidate)
    return best[1]


def modules_for(text):
    """How many modules across the QR code of `text` is (None: too
    long) - to choose the picture's scale before drawing it."""
    version = choose_version(len(_as_bytes(text)))
    return None if version is None else 17 + 4 * version


def png(text, path, scale=8, quiet=4, dark=(0, 0, 0), light=(255, 255, 255)):
    """Writes the QR code of `text` as a PNG (each module `scale` pixels,
    `quiet` light modules round it). Returns its side in pixels."""
    from . import vavoo_store
    modules = matrix(text)
    side = (len(modules) + 2 * quiet) * scale
    light_px = bytearray(light) + b"\xff"
    dark_px = bytearray(dark) + b"\xff"
    rows = []
    blank = bytes(light_px * side)
    for _q in range(quiet * scale):
        rows.append(blank)
    for line in modules:
        row = bytearray()
        row += light_px * (quiet * scale)
        for on in line:
            row += (dark_px if on else light_px) * scale
        row += light_px * (quiet * scale)
        row = bytes(row)
        for _s in range(scale):
            rows.append(row)
    for _q in range(quiet * scale):
        rows.append(blank)
    data = vavoo_store._png(side, side, rows)
    with open(path, "wb") as f:
        f.write(data)
    return side
