#!/usr/bin/env python3
"""Build the Paper Shop Token badge icon assets.

The source PNG is `port/icons/paper_shop_token.png`. It is stored as a tiny
32x32 indexed PM64-style sprite (16-colour palette, one transparent index).
Rerun this script after replacing it with final art.

The script also accepts a larger square RGB/RGBA PNG. In that case it converts
the image in place to a heavily compressed 32x32 indexed sprite: flat colours,
a bold dark outline, and 5-bit colour snapping like vanilla Paper Mario 64
badges.

Generated OTR resources:

    port/icons/paper_shop_token                 (32x32 CI4 raster)
    port/icons/paper_shop_token.pal              (16-colour RGBA16 palette)
    port/icons/paper_shop_token.disabled.pal     (grayscale disabled palette)

The OTR header matches vanilla badge assets: little endian, OTEX magic, and
the deadbeef asset GUID. Custom assets with a bare numeric type header are not
accepted by the resource loader.
"""

from __future__ import annotations

import struct
import sys
import zlib
from collections import Counter
from pathlib import Path

SIZE = 32
PALETTE_SIZE = 16
ROOT = Path(__file__).resolve().parents[1]
ICON_DIR = ROOT / "port" / "icons"
PNG_PATH = ICON_DIR / "paper_shop_token.png"
RASTER_PATH = ICON_DIR / "paper_shop_token"
PALETTE_PATH = ICON_DIR / "paper_shop_token.pal"
DISABLED_PALETTE_PATH = ICON_DIR / "paper_shop_token.disabled.pal"

# Vanilla OTR v0 header fields.
OTR_HEADER_MAGIC = 0x4F544558  # "OTEX"
OTR_HEADER_GUID = 0xDEADBEEFDEADBEEF

PLACEHOLDER_PALETTE = [
    (0, 0, 0, 0),             # 0 transparent
    (41, 41, 41, 255),        # 1 ink outline
    (255, 255, 156, 255),     # 2 paper highlight
    (213, 213, 106, 255),     # 3 paper
    (189, 189, 49, 255),      # 4 paper shade
    (131, 131, 0, 255),       # 5 deep paper shade
    (82, 82, 0, 255),         # 6 dark edge
    (238, 222, 16, 255),      # 7 coin highlight
    (238, 156, 16, 255),      # 8 coin
    (238, 90, 16, 255),       # 9 coin shade
    (189, 65, 8, 255),        # 10 coin deep shade
    (139, 41, 0, 255),        # 11 ink brown
    (0, 0, 0, 255),           # 12 black
    (0, 0, 0, 255),           # 13 spare
    (0, 0, 0, 255),           # 14 spare
    (0, 0, 0, 255),           # 15 spare
]


def snap5(rgb: tuple[int, int, int]) -> tuple[int, int, int]:
    """Snap an RGB colour to the nearest N64 5-bit palette value."""
    return tuple(min(31, round(value * 31 / 255)) * 255 // 31 for value in rgb)  # type: ignore[return-value]


def luma(rgb: tuple[int, int, int]) -> int:
    r, g, b = rgb
    return (r * 299 + g * 587 + b * 114) // 1000


def dist2(a: tuple[int, int, int], b: tuple[int, int, int]) -> int:
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2


def placeholder_pixels() -> list[list[int]]:
    """Fallback sprite used only if the source PNG is missing."""
    idx = [[0] * SIZE for _ in range(SIZE)]

    def put(x: int, y: int, color: int) -> None:
        if 0 <= x < SIZE and 0 <= y < SIZE:
            idx[y][x] = color

    for y in range(4, 28):
        for x in range(3, 29):
            corner = min(x - 3, 28 - x, y - 4, 27 - y)
            if corner < 0:
                continue
            if corner == 0 or (corner == 1 and (x in (3, 28) or y in (4, 27))):
                put(x, y, 11)
            else:
                color = 2 if (x + y) < 18 else 5 if (x + y) > 38 else 3
                put(x, y, color)

    cx, cy = 16, 15
    for y in range(6, 25):
        for x in range(7, 26):
            dx, dy = x - cx, y - cy
            dist = (dx * dx + dy * dy) ** 0.5
            if dist > 8.5:
                continue
            if dist > 7.1:
                put(x, y, 11)
            elif dist > 6.1:
                put(x, y, 10)
            else:
                put(x, y, 7 if (dx + dy) < -2 else 9 if (dx + dy) > 3 else 8)

    for y in range(11, 20):
        for x in range(12, 21):
            dx, dy = (x - 16) / 3.6, (y - 15) / 4.3
            ring = (dx * dx + dy * dy) ** 0.5
            if 0.62 < ring < 1.13:
                put(x, y, 11)

    return idx


def png_chunk(kind: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + kind
        + data
        + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    )


def unfilter_rows(raw: bytes, height: int, stride: int, bpp: int) -> list[bytearray]:
    pos = 0
    prev = bytearray(stride)
    rows: list[bytearray] = []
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
        rows.append(scan)
        prev = scan
    return rows


def unpack_indices(row: bytearray, width: int, bit_depth: int) -> list[int]:
    if bit_depth == 8:
        return list(row[:width])
    mask = (1 << bit_depth) - 1
    indices: list[int] = []
    for byte in row:
        for shift in range(8 - bit_depth, -1, -bit_depth):
            if len(indices) >= width:
                break
            indices.append((byte >> shift) & mask)
    return indices


def read_png(path: Path):
    """Return (RGBA rows, indexed palette, indexed pixels).

    `indexed_pixels` is None for RGB/RGBA sources.
    """
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG file")

    pos = 8
    chunks: dict[bytes, bytearray] = {}
    while pos + 8 <= len(data):
        length = struct.unpack_from(">I", data, pos)[0]
        kind = data[pos + 4 : pos + 8]
        chunk = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        chunks.setdefault(kind, bytearray()).extend(chunk)
        if kind == b"IEND":
            break

    if b"IHDR" not in chunks or b"IDAT" not in chunks:
        raise ValueError("PNG is missing IHDR or IDAT")
    width, height, bit_depth, colour_type, _, _, interlace = struct.unpack(
        ">IIBBBBB", chunks[b"IHDR"]
    )
    if width != height:
        raise ValueError(f"expected a square image, got {width}x{height}")
    if interlace != 0:
        raise ValueError("interlaced PNGs are not supported")

    raw = zlib.decompress(bytes(chunks[b"IDAT"]))

    if colour_type == 3:
        if bit_depth not in (1, 2, 4, 8):
            raise ValueError(f"unsupported indexed PNG bit depth {bit_depth}")
        plte = chunks.get(b"PLTE", bytearray())
        trns = chunks.get(b"tRNS", bytearray())
        palette = []
        for i in range(PALETTE_SIZE):
            offset = i * 3
            if offset + 2 < len(plte):
                r, g, b = plte[offset], plte[offset + 1], plte[offset + 2]
            else:
                r = g = b = 0
            alpha = trns[i] if i < len(trns) else 255
            palette.append((r, g, b, alpha))

        stride = (width * bit_depth + 7) // 8
        rows = unfilter_rows(raw, height, stride, 1)
        pixels = [unpack_indices(row, width, bit_depth) for row in rows]
        rgba = [[palette[index] for index in row] for row in pixels]
        return rgba, palette, pixels

    if colour_type in (2, 6) and bit_depth == 8:
        bpp = 4 if colour_type == 6 else 3
        stride = width * bpp
        rows = unfilter_rows(raw, height, stride, bpp)
        rgba = []
        for row in rows:
            out_row = []
            for x in range(width):
                r, g, b = row[x * bpp : x * bpp + 3]
                a = row[x * bpp + 3] if bpp == 4 else 255
                out_row.append((r, g, b, a))
            rgba.append(out_row)
        return rgba, None, None

    raise ValueError(f"unsupported PNG format: type {colour_type}, depth {bit_depth}")


def write_indexed_png(path: Path, palette: list[tuple[int, int, int, int]], pixels: list[list[int]]) -> None:
    """Write a 32x32, 4-bit indexed PNG with adaptive row filters."""
    plte = bytearray()
    trns = bytearray()
    for colour in palette[:PALETTE_SIZE]:
        plte.extend(colour[:3])
        trns.append(colour[3])

    raw = bytearray()
    prev = bytes(SIZE // 2)
    for row in pixels:
        packed = bytearray()
        for x in range(0, SIZE, 2):
            packed.append(((row[x] & 0xF) << 4) | (row[x + 1] & 0xF))

        best_filter = 0
        best_scan = bytes(packed)
        best_score = None
        for filt in range(5):
            scan = bytearray(len(packed))
            for i, value in enumerate(packed):
                a = packed[i - 1] if i >= 1 else 0
                b = prev[i]
                c = prev[i - 1] if i >= 1 else 0
                if filt == 0:
                    predictor = 0
                elif filt == 1:
                    predictor = a
                elif filt == 2:
                    predictor = b
                elif filt == 3:
                    predictor = (a + b) // 2
                else:
                    p = a + b - c
                    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                    predictor = a if pa <= pb and pa <= pc else b if pb <= pc else c
                scan[i] = (value - predictor) & 0xFF
            score = sum(value if value < 128 else 256 - value for value in scan)
            if best_score is None or score < best_score:
                best_score = score
                best_filter = filt
                best_scan = bytes(scan)

        raw.append(best_filter)
        raw.extend(best_scan)
        prev = bytes(packed)

    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 4, 3, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + png_chunk(b"IHDR", ihdr)
        + png_chunk(b"PLTE", bytes(plte))
        + png_chunk(b"tRNS", bytes(trns))
        + png_chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + png_chunk(b"IEND", b"")
    )
    path.write_bytes(png)


def downsample_mode(rgba: list[list[tuple[int, int, int, int]]]) -> list[list[tuple[int, int, int, int]]]:
    """Pick the dominant snapped opaque colour in each 32x32 source cell."""
    source_size = len(rgba)
    scale = source_size / SIZE
    out: list[list[tuple[int, int, int, int]]] = []
    for y in range(SIZE):
        y0 = int(y * scale)
        y1 = min(source_size, max(y0 + 1, int((y + 1) * scale)))
        row: list[tuple[int, int, int, int]] = []
        for x in range(SIZE):
            x0 = int(x * scale)
            x1 = min(source_size, max(x0 + 1, int((x + 1) * scale)))
            counts: Counter[tuple[int, int, int]] = Counter()
            for sy in range(y0, y1):
                for sx in range(x0, x1):
                    r, g, b, a = rgba[sy][sx]
                    if a >= 128:
                        counts[snap5((r, g, b))] += 1
            if counts:
                colour = counts.most_common(1)[0][0]
                row.append((colour[0], colour[1], colour[2], 255))
            else:
                row.append((0, 0, 0, 0))
        out.append(row)
    return out


def quantize(rgba: list[list[tuple[int, int, int, int]]]) -> tuple[list[tuple[int, int, int, int]], list[list[int]]]:
    points = [
        snap5((r, g, b))
        for row in rgba
        for r, g, b, a in row
        if a >= 128
    ]
    if not points:
        palette = [(0, 0, 0, 0)] + [(0, 0, 0, 255)] * 15
        return palette, [[0] * SIZE for _ in range(SIZE)]

    common = [colour for colour, _ in Counter(points).most_common()]
    centroids = list(common[: PALETTE_SIZE - 1])
    remaining = [colour for colour in common if colour not in centroids]
    while len(centroids) < PALETTE_SIZE - 1 and remaining:
        best = max(remaining, key=lambda colour: min(dist2(colour, other) for other in centroids))
        centroids.append(best)
        remaining.remove(best)
    while len(centroids) < PALETTE_SIZE - 1:
        centroids.append((0, 0, 0))

    for _ in range(12):
        sums = [[0, 0, 0, 0] for _ in centroids]
        counts = [0] * len(centroids)
        for colour in points:
            index = min(range(len(centroids)), key=lambda i: dist2(colour, centroids[i]))
            counts[index] += 1
            for channel in range(3):
                sums[index][channel] += colour[channel]
        for i, count in enumerate(counts):
            if count:
                centroids[i] = tuple(value // count for value in sums[i][:3])  # type: ignore[assignment]
        centroids = [snap5(colour) for colour in centroids]

    pixels: list[list[int]] = []
    for row in rgba:
        out_row: list[int] = []
        for r, g, b, a in row:
            if a < 128:
                out_row.append(0)
                continue
            colour = snap5((r, g, b))
            out_row.append(1 + min(range(PALETTE_SIZE - 1), key=lambda i: dist2(colour, centroids[i])))
        pixels.append(out_row)

    palette: list[tuple[int, int, int, int]] = [(0, 0, 0, 0)]
    palette.extend((r, g, b, 255) for r, g, b in centroids[: PALETTE_SIZE - 1])
    while len(palette) < PALETTE_SIZE:
        palette.append((0, 0, 0, 255))
    return palette, pixels


def add_outline(palette: list[tuple[int, int, int, int]], pixels: list[list[int]]) -> list[list[int]]:
    """Give opaque edge pixels the darkest palette colour, like PM64 badges."""
    outline = min(range(1, PALETTE_SIZE), key=lambda i: luma(palette[i][:3]))
    for y in range(SIZE):
        for x in range(SIZE):
            if pixels[y][x] == 0:
                continue
            if (
                x == 0
                or y == 0
                or x == SIZE - 1
                or y == SIZE - 1
                or pixels[y - 1][x] == 0
                or pixels[y + 1][x] == 0
                or pixels[y][x - 1] == 0
                or pixels[y][x + 1] == 0
            ):
                pixels[y][x] = outline
    return pixels


def make_disabled_palette(palette: list[tuple[int, int, int, int]]) -> list[tuple[int, int, int, int]]:
    """Mirror vanilla badge disabled palettes: a grayscale luma ramp."""
    disabled: list[tuple[int, int, int, int]] = [(123, 123, 123, 0)]
    for r, g, b, _ in palette[1:]:
        gray = min(213, max(98, 98 + (luma((r, g, b)) * 115) // 255))
        disabled.append((gray, gray, gray, 255))
    while len(disabled) < PALETTE_SIZE:
        disabled.append((98, 98, 98, 255))
    return disabled


def rgba16(rgba: tuple[int, int, int, int]) -> int:
    r, g, b, a = rgba
    return ((r >> 3) << 11) | ((g >> 3) << 6) | ((b >> 3) << 1) | (1 if a >= 128 else 0)


def write_otr(path: Path, texture_type: int, width: int, height: int, payload: bytes) -> None:
    header = struct.pack(
        "<BBBBIIQ", 0, 0, 0, 0, OTR_HEADER_MAGIC, 0, OTR_HEADER_GUID
    )
    header += b"\x00" * (64 - len(header))
    body = struct.pack("<IIII", texture_type, width, height, len(payload)) + payload
    path.write_bytes(header + body)


def load_icon() -> tuple[list[tuple[int, int, int, int]], list[list[int]]]:
    if not PNG_PATH.exists():
        pixels = placeholder_pixels()
        write_indexed_png(PNG_PATH, PLACEHOLDER_PALETTE, pixels)
        return PLACEHOLDER_PALETTE, pixels

    rgba, indexed_palette, indexed_pixels = read_png(PNG_PATH)
    if indexed_pixels is not None and len(rgba) == SIZE:
        palette = list(indexed_palette[:PALETTE_SIZE])
        while len(palette) < PALETTE_SIZE:
            palette.append((0, 0, 0, 255))
        return palette, indexed_pixels

    if len(rgba) != SIZE:
        rgba = downsample_mode(rgba)
    palette, pixels = quantize(rgba)
    pixels = add_outline(palette, pixels)
    write_indexed_png(PNG_PATH, palette, pixels)
    return palette, pixels


def main() -> int:
    ICON_DIR.mkdir(parents=True, exist_ok=True)
    palette, pixels = load_icon()
    disabled = make_disabled_palette(palette)

    raster = bytearray()
    for y in range(SIZE):
        for x in range(0, SIZE, 2):
            raster.append(((pixels[y][x] & 0xF) << 4) | (pixels[y][x + 1] & 0xF))

    def pack_pal(colours: list[tuple[int, int, int, int]]) -> bytes:
        return b"".join(struct.pack(">H", rgba16(colour)) for colour in colours[:PALETTE_SIZE])

    write_otr(RASTER_PATH, 3, SIZE, SIZE, bytes(raster))
    write_otr(PALETTE_PATH, 2, PALETTE_SIZE, 1, pack_pal(palette))
    write_otr(DISABLED_PALETTE_PATH, 2, PALETTE_SIZE, 1, pack_pal(disabled))

    print(f"wrote {RASTER_PATH.relative_to(ROOT)}")
    print(f"wrote {PALETTE_PATH.relative_to(ROOT)}")
    print(f"wrote {DISABLED_PALETTE_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001 - generator should print a clear error
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
