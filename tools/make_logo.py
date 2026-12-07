"""Buang latar belakang maskot: flood-fill latar + ISI LUBANG (hole filling).

Motivasi: ilustrasi kartun ini ada latar cerah (dinding/kabinet) dan subjek beroutline
hitam. Flood fill sahaja akan membuang baju putih (ia cerah) kerana ia terkurung dalam
siluet. Jadi selepas flood fill, semua lubang tertutup di dalam subjek diisi semula.

Guna: python tools/make_logo.py <src> <dst> [saiz]
"""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np

src, dst = Path(sys.argv[1]), Path(sys.argv[2])
size = int(sys.argv[3]) if len(sys.argv) > 3 else 0

img = cv2.imread(str(src), cv2.IMREAD_COLOR)
if img is None:
    sys.exit(f"tidak dapat baca {src}")
h, w = img.shape[:2]

hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
v, s = hsv[:, :, 2], hsv[:, :, 1]

# calon latar: cerah & tidak tepu (dinding, kabinet kabur, kertas)
cand = (((v > 140) & (s < 95)).astype(np.uint8)) * 255
cand = cv2.morphologyEx(cand, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8), iterations=2)

# flood fill dari sempadan
work = cand.copy()
flood = np.zeros((h + 2, w + 2), np.uint8)
pts = ([(x, 0) for x in range(0, w, 6)] + [(x, h - 1) for x in range(0, w, 6)] +
       [(0, y) for y in range(0, h, 6)] + [(w - 1, y) for y in range(0, h, 6)])
for x, y in pts:
    if work[y, x] == 255:
        cv2.floodFill(work, flood, (x, y), 128, loDiff=(14,) * 3, upDiff=(14,) * 3,
                      flags=8 | cv2.FLOODFILL_FIXED_RANGE)
bg = np.where(work == 128, 255, 0).astype(np.uint8)

fg = cv2.bitwise_not(bg)

# --- ISI LUBANG: apa-apa kawasan "latar" yang tidak bersambung dengan sempadan ---
ff = fg.copy()
mask2 = np.zeros((h + 2, w + 2), np.uint8)
cv2.floodFill(ff, mask2, (0, 0), 255)          # banjir dari luar pada imej fg
holes = cv2.bitwise_not(ff)                    # lubang = bukan fg dan bukan luar
fg = cv2.bitwise_or(fg, holes)

# kemas: buang bintik luar, tutup liang kecil
k = np.ones((5, 5), np.uint8)
fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, k, iterations=2)
fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, k, iterations=1)

num, labels, stats, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
if num > 1:
    biggest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    keep = np.zeros_like(fg)
    keep[labels == biggest] = 255
    for i in range(1, num):
        if stats[i, cv2.CC_STAT_AREA] > 0.03 * h * w:
            keep[labels == i] = 255
    fg = keep

alpha = cv2.GaussianBlur(fg, (3, 3), 0)
b, g, r = cv2.split(img)
rgba = cv2.merge([b, g, r, alpha])

ys, xs = np.where(alpha > 16)
if len(xs) and len(ys):
    pad = 12
    rgba = rgba[max(ys.min() - pad, 0):min(ys.max() + pad, h),
                max(xs.min() - pad, 0):min(xs.max() + pad, w)]

if size:
    ch, cw = rgba.shape[:2]
    sc = size / max(ch, cw)
    rgba = cv2.resize(rgba, (int(cw * sc), int(ch * sc)), interpolation=cv2.INTER_AREA)
    canvas = np.zeros((size, size, 4), np.uint8)
    oy, ox = (size - rgba.shape[0]) // 2, (size - rgba.shape[1]) // 2
    canvas[oy:oy + rgba.shape[0], ox:ox + rgba.shape[1]] = rgba
    rgba = canvas

dst.parent.mkdir(parents=True, exist_ok=True)
cv2.imwrite(str(dst), rgba)
print(f"OK {dst} ({rgba.shape[1]}x{rgba.shape[0]}) telus {float((rgba[:,:,3] < 16).mean())*100:.1f}%")
