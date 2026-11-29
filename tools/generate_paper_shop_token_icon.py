#!/usr/bin/env python3
"""Build the Paper Shop Token badge icon assets.

The source PNG is `port/icons/paper_shop_token.png`. Replace that file with a
square Paper Mario-style badge (RGB or RGBA PNG) and rerun this script to
regenerate the two OTR texture resources the game loads:

    port/icons/paper_shop_token       (32x32 CI4 raster)
    port/icons/paper_shop_token.pal   (16-colour RGBA16 palette)

Any square source size is accepted and area-downsampled to 32x32. The bundled
PNG is temporary placeholder art until the final badge texture is supplied.
"""

from __future__ import annotations

import os
import struct
import sys
import zlib
from collections import Counter
from pathlib import Path

SIZE = 32
ROOT = Path(__file__).resolve().parents[1]
ICON_DIR = ROOT / "port" / "icons"
PNG_PATH = ICON_DIR / "paper_shop_token.png"
RASTER_PATH = ICON_DIR / "paper_shop_token"
PALETTE_PATH = ICON_DIR / "paper_shop_token.pal"

# Placeholder palette: transparent, ink, paper, gold, and a red sale stamp.
PLACEHOLDER_PALETTE = [
    (0, 0, 0, 0),      # 0  transparent
    (43, 30, 24, 255), # 1  ink outline
    (255, 238, 190, 255), # 2 paper highlight
    (226, 196, 137, 255), # 3 paper
    (169, 126, 80, 255),  # 4 paper shadow
    (255, 229, 104, 255), # 5 coin highlight
    (239, 176, 46, 255),  # 6 coin
    (184, 108, 25, 255),  # 7 coin shade
    (255, 252, 232, 255), # 8 white
    (201, 64, 48, 255),   # 9 stamp red
    (133, 35, 31, 255),   # 10 stamp dark
    (92, 58, 38, 255),    # 11 brown line
    (112, 112, 112, 255), # 12 spare
    (180, 180, 180, 255), # 13 spare
    (90, 132, 74, 255),   # 14 spare
    (0, 0, 0, 255),       # 15 black
]


def placeholder_pixels() -> list[list[int]]:
    idx = [[0] * SIZE for _ in range(SIZE)]

    def put(x: int, y: int, color: int) -> None:
        if 0 <= x < SIZE and 0 <= y < SIZE:
            idx[y][x] = color

    # Paper tag with clipped corners and a dark border.
    for y in range(4, 28):
        for x in range(3, 29):
            corner = min(x - 3, 28 - x, y - 4, 27 - y)
            if corner < 0:
                continue
            if corner == 0 or (corner == 1 and (x in (3, 28) or y in (4, 27))):
                put(x, y, 1)
            else:
                color = 2 if (x + y) < 18 else 4 if (x + y) > 38 else 3
                put(x, y, color)

    # Gold coin: dark rim, bright top-left, shaded bottom-right.
    cx, cy = 16, 15
    for y in range(6, 25):
        for x in range(7, 26):
            dx, dy = x - cx, y - cy
            dist = (dx * dx + dy * dy) ** 0.5
            if dist > 8.5:
                continue
            if dist > 7.1:
                put(x, y, 1)
            elif dist > 6.1:
                put(x, y, 7)
            else:
                put(x, y, 5 if (dx + dy) < -2 else 7 if (dx + dy) > 3 else 6)

    # A chunky zero in the middle of the coin.
    for y in range(11, 20):
        for x in range(12, 21):
            dx, dy = (x - 16) / 3.6, (y - 15) / 4.3
            ring = (dx * dx + dy * dy) ** 0.5
            if 0.62 < ring < 1.13:
                put(x, y, 1)

    # Tiny red "sale" notch in the bottom-right of the tag.
    for y in range(22, 26):
        for x in range(20, 26):
            if 0 <= x + y - 44 <= 4:
                put(x, y, 9 if x + y < 47 else 10)

    return idx


def png_chunk(kind: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + kind
        + data
        + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    )


def write_png(path: Path, palette: list[tuple[int, int, int, int]], pixels: list[list[int]]) -> None:
    raw = bytearray()
    for y in range(SIZE):
        raw.append(0)  # filter: none
        for x in range(SIZE):
            raw.extend(palette[pixels[y][x]])
    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + png_chunk(b"IHDR", ihdr)
        + png_chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + png_chunk(b"IEND", b"")
    )
    path.write_bytes(png)


def read_png(path: Path) -> list[list[tuple[int, int, int, int]]]:
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG file")

    pos = 8
    width = height = bit_depth = colour_type = interlace = None
    idat = bytearray()
    while pos + 8 <= len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        kind = data[pos + 4 : pos + 8]
        chunk = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if kind == b"IHDR":
            width, height, bit_depth, colour_type, _, _, interlace = struct.unpack(">IIBBBBB", chunk)
        elif kind == b"IDAT":
            idat.extend(chunk)
        elif kind == b"IEND":
            break

    if width != height:
        raise ValueError(f"expected a square image, got {width}x{height}")
    if bit_depth != 8 or interlace != 0 or colour_type not in (2, 6):
        raise ValueError("expected an 8-bit non-interlaced RGB or RGBA PNG")

    bpp = 4 if colour_type == 6 else 3
    raw = zlib.decompress(bytes(idat))
    stride = width * bpp
    rows: list[list[tuple[int, int, int, int]]] = []
    prev = bytearray(stride)
    pos = 0

    for _ in range(height):
        filt = raw[pos]
        pos += 1
        scan = bytearray(raw[pos : pos + stride])
        pos += stride
        for i in range(stride):
            a = scan[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            if filt == 1:
                value = a
            elif filt == 2:
                value = b
            elif filt == 3:
                value = (a + b) // 2
            elif filt == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                value = a if pa <= pb and pa <= pc else b if pb <= pc else c
            elif filt == 0:
                value = 0
            else:
                raise ValueError(f"unsupported PNG filter {filt}")
            scan[i] = (scan[i] + value) & 0xFF

        row: list[tuple[int, int, int, int]] = []
        for x in range(width):
            r, g, b = scan[x * bpp : x * bpp + 3]
            a = scan[x * bpp + 3] if bpp == 4 else 255
            row.append((r, g, b, a))
        rows.append(row)
        prev = scan

    return rows


def resize_rgba(rgba: list[list[tuple[int, int, int, int]]], size: int) -> list[list[tuple[int, int, int, int]]]:
    source_size = len(rgba)
    if source_size == size:
        return rgba

    scale = source_size / size
    out: list[list[tuple[int, int, int, int]]] = []
    for y in range(size):
        y0 = int(y * scale)
        y1 = min(source_size, max(y0 + 1, int((y + 1) * scale)))
        row: list[tuple[int, int, int, int]] = []
        for x in range(size):
            x0 = int(x * scale)
            x1 = min(source_size, max(x0 + 1, int((x + 1) * scale)))
            total_r = total_g = total_b = total_a = 0
            for sy in range(y0, y1):
                for sx in range(x0, x1):
                    r, g, b, a = rgba[sy][sx]
                    total_r += r * a
                    total_g += g * a
                    total_b += b * a
                    total_a += a
            if total_a == 0:
                row.append((0, 0, 0, 0))
                continue
            area = (x1 - x0) * (y1 - y0)
            row.append((
                round(total_r / total_a),
                round(total_g / total_a),
                round(total_b / total_a),
                round(total_a / area),
            ))
        out.append(row)
    return out


def dist2(a: tuple[int, int, int], b: tuple[int, int, int]) -> int:
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2


def quantize(rgba: list[list[tuple[int, int, int, int]]]) -> tuple[list[tuple[int, int, int, int]], list[list[int]]]:
    points: list[tuple[int, int, int]] = []
    for row in rgba:
        for r, g, b, a in row:
            if a >= 128:
                points.append((r, g, b))

    if not points:
        palette = [(0, 0, 0, 0)] + [(0, 0, 0, 255)] * 15
        return palette, [[0] * SIZE for _ in range(SIZE)]

    common = [colour for colour, _ in Counter(points).most_common()]
    centroids = common[:15]
    remaining = [colour for colour in common if colour not in centroids]
    while len(centroids) < 15 and remaining:
        best = max(remaining, key=lambda colour: min(dist2(colour, other) for other in centroids))
        centroids.append(best)
        remaining.remove(best)
    while len(centroids) < 15:
        centroids.append((0, 0, 0))

    for _ in range(12):
        sums = [[0, 0, 0, 0] for _ in centroids]
        counts = [0] * len(centroids)
        for colour in points:
            index = min(range(len(centroids)), key=lambda i: dist2(colour, centroids[i]))
            counts[index] += 1
            sums[index][0] += colour[0]
            sums[index][1] += colour[1]
            sums[index][2] += colour[2]
        for i, count in enumerate(counts):
            if count:
                centroids[i] = (
                    round(sums[i][0] / count),
                    round(sums[i][1] / count),
                    round(sums[i][2] / count),
                )

    pixels: list[list[int]] = []
    for row in rgba:
        out_row: list[int] = []
        for r, g, b, a in row:
            if a < 128:
                out_row.append(0)
                continue
            colour = (r, g, b)
            best = 1 + min(range(15), key=lambda i: dist2(colour, centroids[i]))
            out_row.append(best)
        pixels.append(out_row)

    palette: list[tuple[int, int, int, int]] = [(0, 0, 0, 0)]
    palette.extend((r, g, b, 255) for r, g, b in centroids[:15])
    while len(palette) < 16:
        palette.append((0, 0, 0, 255))
    return palette, pixels


def rgba16(rgba: tuple[int, int, int, int]) -> int:
    r, g, b, a = rgba
    return ((r >> 3) << 11) | ((g >> 3) << 6) | ((b >> 3) << 1) | (1 if a >= 128 else 0)


def write_otr(path: Path, texture_type: int, width: int, height: int, payload: bytes) -> None:
    # OTR v0 header: little endian, custom asset, type/version/id.
    header = struct.pack("<BBBBIIQ", 0, 1, 0, 0, texture_type, 0, 0)
    header += b"\x00" * (64 - len(header))
    body = struct.pack("<IIII", texture_type, width, height, len(payload)) + payload
    path.write_bytes(header + body)


def main() -> int:
    ICON_DIR.mkdir(parents=True, exist_ok=True)

    if PNG_PATH.exists():
        rgba = read_png(PNG_PATH)
        rgba = resize_rgba(rgba, SIZE)
        palette, pixels = quantize(rgba)
    else:
        palette = PLACEHOLDER_PALETTE
        pixels = placeholder_pixels()
        write_png(PNG_PATH, palette, pixels)

    raster = bytearray()
    for y in range(SIZE):
        for x in range(0, SIZE, 2):
            hi = pixels[y][x] & 0xF
            lo = pixels[y][x + 1] & 0xF
            raster.append((hi << 4) | lo)

    pal = bytearray()
    for colour in palette:
        pal.extend(struct.pack(">H", rgba16(colour)))

    write_otr(RASTER_PATH, 3, SIZE, SIZE, bytes(raster))
    write_otr(PALETTE_PATH, 2, 16, 1, bytes(pal))

    print(f"wrote {RASTER_PATH.relative_to(ROOT)}, {PALETTE_PATH.relative_to(ROOT)}")
    if not PNG_PATH.exists():
        print(f"wrote placeholder {PNG_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001 - generator should print a clear error
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
