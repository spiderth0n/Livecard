"""Generate the PWA PNG icons (stdlib only). Run: python scripts/make_icons.py"""

import struct
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "src/livecard/web/icons"
BLUE, WHITE, SOFT = (9, 105, 218), (255, 255, 255), (158, 193, 240)
GREEN, YELLOW = (63, 185, 80), (241, 224, 90)


def png(size: int) -> bytes:
    s = size / 512
    rects = [  # x, y, w, h, colour (512-unit design, mirrors icon.svg)
        (96, 128, 320, 256, WHITE), (132, 168, 140, 22, BLUE), (132, 214, 248, 14, SOFT),
        (132, 244, 200, 14, SOFT), (132, 290, 104, 60, GREEN), (252, 290, 128, 60, YELLOW),
    ]
    rows = []
    for y in range(size):
        row = bytearray(b"\x00")
        for x in range(size):
            colour = BLUE
            for rx, ry, rw, rh, c in rects:
                if rx * s <= x < (rx + rw) * s and ry * s <= y < (ry + rh) * s:
                    colour = c
            row += bytes(colour)
        rows.append(bytes(row))

    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    head = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head)
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b""))


for n in (192, 512):
    (OUT / f"icon-{n}.png").write_bytes(png(n))
    print("wrote", n)
