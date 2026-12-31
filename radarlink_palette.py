#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""
Few-colour PNG pictures for the web live view.

A radar screen uses only a handful of colours, which JPEG handles badly (it is made
for photos). Here the radar's main colours are learned from the live picture, every
pixel is snapped to the nearest of them (this also removes capture-card noise), and
the result is written as a palette PNG: lossless, sharp text, and typically several
times smaller than JPEG.
"""
import struct, zlib

import cv2
import numpy as np

MIN_DIST = 48          # colours closer than this are treated as the same colour (noise)
COLOUR_CHOICES = (4, 8, 16, 32, 64)


def learn(frame, max_colours=16):
    """The frame's main colours (BGR tuples), most common first; black always included."""
    f = frame[::2, ::2].reshape(-1, 3).astype(np.int32)
    cell = (f[:, 0] >> 3) << 10 | (f[:, 1] >> 3) << 5 | (f[:, 2] >> 3)      # 5 bits per channel
    counts = np.bincount(cell, minlength=32768)
    sums = [np.bincount(cell, weights=f[:, c], minlength=32768) for c in range(3)]
    min_count = max(3, f.shape[0] // 200000)                                 # ignore stray noise pixels
    order = [i for i in np.argsort(counts)[::-1] if counts[i] >= min_count]
    chosen = [(0, 0, 0)]
    for i in order:
        col = tuple(int(round(s[i] / counts[i])) for s in sums)
        if all(sum((a - b) ** 2 for a, b in zip(col, c)) >= MIN_DIST ** 2 for c in chosen):
            chosen.append(col)
            if len(chosen) >= max_colours:
                break
    return chosen


class Palette:
    def __init__(self, colours):
        self.colours = [tuple(int(v) for v in c) for c in colours][:256] or [(0, 0, 0)]
        pal = np.array(self.colours, np.int32)
        # lookup table: 5-bit-per-channel colour cell -> nearest palette index
        g = (np.arange(32) * 8 + 4)
        cells = np.stack(np.meshgrid(g, g, g, indexing="ij"), -1).reshape(-1, 1, 3)
        d = ((cells - pal[None]) ** 2).sum(-1)
        self.lut = d.argmin(-1).astype(np.uint8).reshape(32, 32, 32)
        self.plte = bytes(v for b, gr, r in self.colours for v in (r, gr, b))
        self.bits = 1 if len(self.colours) <= 2 else 2 if len(self.colours) <= 4 else 4 if len(self.colours) <= 16 else 8

    def index(self, frame):
        f = frame >> 3
        return self.lut[f[:, :, 0], f[:, :, 1], f[:, :, 2]]

    def png(self, frame, level=6):
        """BGR frame -> palette PNG bytes."""
        return self.write(self.index(frame), level)

    def write(self, idx, level=6):
        """Palette numbers (one per pixel) -> PNG bytes."""
        h, w = idx.shape
        per = 8 // self.bits
        if per > 1:                                     # pack several pixels per byte
            pad = (-w) % per
            if pad:
                idx = np.pad(idx, ((0, 0), (0, pad)))
            idx = idx.reshape(h, -1, per)
            packed = np.zeros(idx.shape[:2], np.uint8)
            for k in range(per):
                packed |= idx[:, :, k] << (self.bits * (per - 1 - k))
            idx = packed
        raw = np.hstack([np.zeros((h, 1), np.uint8), idx]).tobytes()   # filter type 0 per row
        return b"".join((b"\x89PNG\r\n\x1a\n",
                         _chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, self.bits, 3, 0, 0, 0)),
                         _chunk(b"PLTE", self.plte),
                         _chunk(b"IDAT", zlib.compress(raw, level)),
                         _chunk(b"IEND", b"")))

    def hex(self):
        return ["#%02x%02x%02x" % (r, g, b) for b, g, r in self.colours]


def read(png):
    """Palette PNG bytes -> (palette numbers, colours), exact. None when it is not a palette PNG."""
    i = png.find(b"PLTE", 0, 200)
    img = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR) if i > 0 else None
    if img is None:
        return None
    n = struct.unpack(">I", png[i - 4:i])[0]
    rgb = np.frombuffer(png[i + 4:i + 4 + n], np.uint8).reshape(-1, 3).astype(np.int32)
    code = rgb[:, 0] << 16 | rgb[:, 1] << 8 | rgb[:, 2]
    order = np.argsort(code, kind="stable")
    f = img.astype(np.int32)
    pos = np.searchsorted(code[order], f[:, :, 2] << 16 | f[:, :, 1] << 8 | f[:, :, 0])
    return order[np.minimum(pos, len(order) - 1)].astype(np.uint8), [(int(b), int(g), int(r)) for r, g, b in rgb]


def from_hex(values):
    out = []
    for v in values:
        v = str(v).lstrip("#")
        if len(v) != 6:
            raise ValueError("palette colours must look like #rrggbb")
        r, g, b = int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16)
        out.append((b, g, r))
    return out


def validate_palette(value):
    if not isinstance(value, list) or len(value) > 256:
        raise ValueError("palette must be a list of up to 256 colours")
    try:
        cols = from_hex(value)
    except ValueError:
        raise ValueError("palette colours must look like #rrggbb")
    return ["#%02x%02x%02x" % (r, g, b) for b, g, r in cols]


def _chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
