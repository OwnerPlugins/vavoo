# -*- coding: utf-8 -*-
"""vavoo_qr.py (2.00): the QR codes the phone screens show, with no
library - read back the way a phone reads them: the finder and timing
patterns, the format information (BCH, level M, both copies), the
version information (7+), the codewords in placement order and their
Reed-Solomon check, and known answers (fingerprints of codes that
zxing-cpp and OpenCV decoded when this was written, also identical
module by module to the segno library's at full capacity)."""
from __future__ import print_function
import hashlib
import os
import struct
import sys
import tempfile
import zlib

PLUGIN_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "usr", "lib", "enigma2", "python", "Plugins", "Extensions")
sys.path.insert(0, PLUGIN_DIR)
import e2env  # noqa: E402,F401  (Enigma2 faked: the package imports)
import vavoo.vavoo_qr as q  # noqa: E402

FAILS = []
COUNT = [0]


def check(cond, label):
    COUNT[0] += 1
    print(("  ok:   " if cond else "  FAIL: ") + label)
    if not cond:
        FAILS.append(label)


def fingerprint(m):
    return hashlib.md5("".join(
        "1" if x else "0" for row in m for x in row).encode()).hexdigest()


def read_format(m):
    size = len(m)
    first = 0
    second = 0
    for i in range(15):
        if i < 6:
            a = m[i][8]
        elif i < 8:
            a = m[i + 1][8]
        elif i == 8:
            a = m[8][7]
        else:
            a = m[8][14 - i]
        b = m[8][size - 1 - i] if i < 8 else m[size - 15 + i][8]
        first |= int(a) << i
        second |= int(b) << i
    return first, second


def bch_ok(value, poly, data_bits, total_bits):
    """value (data_bits of data, then the check bits) divides by poly."""
    rest = value
    for i in range(total_bits - 1, total_bits - data_bits - 1, -1):
        if rest & (1 << i):
            rest ^= poly << (i - (total_bits - data_bits))
    return rest == 0


def finder_ok(m, row, col):
    for r in range(7):
        for c in range(7):
            ring = max(abs(r - 3), abs(c - 3))
            if m[row + r][col + c] != (ring in (0, 1, 3)):
                return False
    return True


def read_codewords(m, version, mask):
    g = q._Grid(version)
    g.functions()
    size = g.size
    test = q._MASKS[mask]
    bits = []
    upward = True
    col = size - 1
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for row in rows:
            for c in (col, col - 1):
                if g.fixed[row][c]:
                    continue
                v = m[row][c]
                if test(row, c):
                    v = not v
                bits.append(1 if v else 0)
        upward = not upward
        col -= 2
    total = q._M_BLOCKS[version][0]
    return [int("".join(str(b) for b in bits[i * 8:i * 8 + 8]), 2)
            for i in range(total)]


def rs_ok(block, ec_len):
    """Every syndrome zero: the block is a Reed-Solomon codeword."""
    for i in range(ec_len):
        x = q._EXP[i]
        value = 0
        for coef in block:
            value = q._mul(value, x) ^ coef
        if value:
            return False
    return True


def deinterleave(words, version):
    _t, ec_len, b1, d1, b2, d2 = q._M_BLOCKS[version]
    sizes = [d1] * b1 + [d2] * b2
    data = [[] for _s in sizes]
    pos = 0
    for i in range(max(sizes)):
        for n, size in enumerate(sizes):
            if i < size:
                data[n].append(words[pos])
                pos += 1
    ecs = [[] for _s in sizes]
    for _i in range(ec_len):
        for n in range(len(sizes)):
            ecs[n].append(words[pos])
            pos += 1
    return [d + e for d, e in zip(data, ecs)], ec_len


def decode_bytes(blocks, version):
    _t, ec_len, b1, d1, b2, d2 = q._M_BLOCKS[version]
    data = []
    for block in blocks:
        data += block[:len(block) - ec_len]
    bits = "".join("{0:08b}".format(w) for w in data)
    mode = int(bits[:4], 2)
    count_len = 8 if version < 10 else 16
    count = int(bits[4:4 + count_len], 2)
    body = bits[4 + count_len:4 + count_len + 8 * count]
    return mode, bytearray(int(body[i:i + 8], 2)
                           for i in range(0, len(body), 8))


print("1. Read back as a phone reads them")
texts = [b"x", b"HELLO WORLD", b"http://192.168.1.23:4323/0123456789abcdef",
         b"http://10.0.0.5:4323/remote/" + b"0123456789abcdef" * 2,
         u"Vavoo ★ Favoritos é".encode("utf-8")]
for version in range(1, q.MAX_VERSION + 1):
    cap = q._data_capacity(version) - (3 if version >= 10 else 2)
    texts.append(b"v" * cap)
problems = []
for text in texts:
    version = q.choose_version(len(text))
    for mask in range(8):
        m = q.matrix(text, mask)
        size = len(m)
        where = "v%d mask %d len %d" % (version, mask, len(text))
        if size != 17 + 4 * version:
            problems.append(where + ": size")
            continue
        if not (finder_ok(m, 0, 0) and finder_ok(m, 0, size - 7) and
                finder_ok(m, size - 7, 0)):
            problems.append(where + ": finders")
        if any(m[6][i] != (i % 2 == 0) or m[i][6] != (i % 2 == 0)
               for i in range(8, size - 8)):
            problems.append(where + ": timing")
        if not m[size - 8][8]:
            problems.append(where + ": the dark module")
        first, second = read_format(m)
        raw = first ^ 0x5412
        if first != second or not bch_ok(raw, 0x537, 5, 15) or \
                raw >> 13 != 0 or (raw >> 10) & 7 != mask:
            problems.append(where + ": format %x %x" % (first, second))
        if version >= 7:
            bits = 0
            bits2 = 0
            for i in range(18):
                bits |= int(m[i // 3][size - 11 + i % 3]) << i
                bits2 |= int(m[size - 11 + i % 3][i // 3]) << i
            if bits != bits2 or bits >> 12 != version or \
                    not bch_ok(bits, 0x1F25, 6, 18):
                problems.append(where + ": version information")
        blocks, ec_len = deinterleave(read_codewords(m, version, mask),
                                      version)
        if not all(rs_ok(b, ec_len) for b in blocks):
            problems.append(where + ": Reed-Solomon")
        mode, data = decode_bytes(blocks, version)
        if mode != 4 or bytes(data) != text:
            problems.append(where + ": the text read back")
check(not problems, "%d codes, every version and mask: finders, timing, "
      "format (BCH, M), version info, Reed-Solomon, the text %r"
      % (len(texts) * 8, problems[:5]))

print("2. Known answers (decoded by zxing-cpp and OpenCV)")
KNOWN = [
    ("http://192.168.1.23:4323/0123456789abcdef", 29,
     "ec48746105d36a23df4c94d47e920911"),
    ("http://10.0.0.5:4323/remote/" + "0123456789abcdef" * 2, 33,
     "19d3e5a140e6be8e0bc8dda0150b3223"),
    ("HELLO WORLD", 21, "65952cb8f44aea5fe3eefe1df18ee181"),
    (u"Vavoo ★ Favoritos é", 25, "b83f4c08df70eb3bfe57cc278902af3b"),
    ("x" * 200, 57, "cca0e60888c5be7f9dd340e335752a43"),
]
for text, size, md5 in KNOWN:
    m = q.matrix(text)
    check(len(m) == size and fingerprint(m) == md5,
          "%r...: %d modules, the same code" % (text[:24], size))

print("3. Limits and the picture")
try:
    q.matrix("x" * 214)
    check(False, "214 bytes: too long")
except ValueError:
    check(True, "214 bytes: ValueError (version 10 holds 213)")
check(q.choose_version(213) == 10 and q.choose_version(14) == 1 and
      q.choose_version(15) == 2, "the smallest version that holds it")
path = os.path.join(tempfile.mkdtemp(), "qr.png")
side = q.png("http://192.168.1.23:4323/0123456789abcdef", path, scale=4)
with open(path, "rb") as f:
    data = f.read()
w, h = struct.unpack(">II", data[16:24])
check(data[:8] == b"\x89PNG\r\n\x1a\n" and w == h == side == (29 + 8) * 4,
      "png(): a square PNG, 4 modules of quiet zone round it (%d px)" % side)
idat = b""
pos = 8
while pos < len(data):
    length = struct.unpack(">I", data[pos:pos + 4])[0]
    kind = data[pos + 4:pos + 8]
    if kind == b"IDAT":
        idat += data[pos + 8:pos + 8 + length]
    pos += 12 + length
raw = zlib.decompress(idat)
stride = 1 + w * 4
corner = raw[1 + (4 * 4 * stride) + 4 * 4 * 4:][:4]
quiet = raw[1:5]
check(bytearray(quiet)[:3] == bytearray(b"\xff\xff\xff") and
      bytearray(corner)[:3] == bytearray(b"\x00\x00\x00"),
      "light quiet zone, the finder's corner dark")

print("%d checks, %d failed" % (COUNT[0], len(FAILS)))
e2env.exit_now(1 if FAILS else 0)
