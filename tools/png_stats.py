"""Minimal PNG decoder: report brightness stats and sample pixels."""

import struct
import sys
import zlib


def load_png(path):
    data = open(path, "rb").read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos = 8
    w = h = bitdepth = colortype = None
    idat = b""
    while pos < len(data):
        length, ctype = struct.unpack(">I4s", data[pos:pos + 8])
        chunk = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            w, h, bitdepth, colortype = struct.unpack(">IIBB", chunk[:10])
        elif ctype == b"IDAT":
            idat += chunk
        elif ctype == b"IEND":
            break
    raw = zlib.decompress(idat)
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[colortype]
    bpp = channels * (bitdepth // 8)
    stride = w * bpp
    out = bytearray(h * stride)
    prev = bytearray(stride)
    p = 0
    for y in range(h):
        f = raw[p]
        p += 1
        line = bytearray(raw[p:p + stride])
        p += stride
        if f == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 0xFF
        elif f == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif f == 3:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((a + prev[i]) >> 1)) & 0xFF
        elif f == 4:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                pp = a + b - c
                pa, pb, pc = abs(pp - a), abs(pp - b), abs(pp - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pr) & 0xFF
        out[y * stride:(y + 1) * stride] = line
        prev = line
    return w, h, bpp, bytes(out)


def main():
    path = sys.argv[1]
    w, h, bpp, px = load_png(path)
    print(f"{path}: {w}x{h} bpp={bpp}")

    def pixel(x, y):
        i = (y * w + x) * bpp
        return tuple(px[i:i + 3])

    samples = {
        "top-left": (int(w * .1), int(h * .1)),
        "centre": (w // 2, h // 2),
        "centre-right": (int(w * .7), int(h * .55)),
        "bottom-right": (int(w * .9), int(h * .9)),
    }
    for name, (x, y) in samples.items():
        print(f"  {name:14s} {pixel(x, y)}")

    total = 0
    count = 0
    bright = 0
    for y in range(0, h, 4):
        for x in range(0, w, 4):
            r, g, b = pixel(x, y)
            v = (r + g + b) / 3
            total += v
            count += 1
            if v > 28:
                bright += 1
    print(f"  mean brightness {total / count:.1f}, pixels >28: {100 * bright / count:.2f}%")


if __name__ == "__main__":
    main()
