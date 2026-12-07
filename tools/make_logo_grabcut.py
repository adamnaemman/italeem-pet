"""Buang latar belakang gambar maskot dan simpan PNG telus.

Guna GrabCut (OpenCV) — tiada model tambahan, sesuai untuk ilustrasi dengan
siluet jelas seperti maskot kartun.
"""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np

SRC = Path(sys.argv[1])
DST = Path(sys.argv[2])
SIZE = int(sys.argv[3]) if len(sys.argv) > 3 else 0

img = cv2.imread(str(SRC), cv2.IMREAD_COLOR)
if img is None:
    sys.exit(f"tidak dapat baca {SRC}")

h, w = img.shape[:2]
mask = np.zeros((h, w), np.uint8)
bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
rect = (int(w * 0.02), int(h * 0.02), int(w * 0.96), int(h * 0.96))
cv2.grabCut(img, mask, rect, bgd, fgd, 6, cv2.GC_INIT_WITH_RECT)

alpha = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)

# bersihkan bintik & tutup lubang kecil
kernel = np.ones((5, 5), np.uint8)
alpha = cv2.morphologyEx(alpha, cv2.MORPH_CLOSE, kernel, iterations=2)
alpha = cv2.morphologyEx(alpha, cv2.MORPH_OPEN, kernel, iterations=1)

# pastikan komponen terbesar sahaja (buang sisa latar)
num, labels, stats, _ = cv2.connectedComponentsWithStats(alpha, connectivity=8)
if num > 1:
    biggest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    keep = np.zeros_like(alpha)
    keep[labels == biggest] = 255
    # gabungkan komponen besar lain (>2% keluasan) supaya aksesori tidak hilang
    for i in range(1, num):
        if stats[i, cv2.CC_STAT_AREA] > 0.02 * h * w:
            keep[labels == i] = 255
    alpha = keep

# tepi lembut
alpha = cv2.GaussianBlur(alpha, (3, 3), 0)

b, g, r = cv2.split(img)
rgba = cv2.merge([b, g, r, alpha])

# potong margin telus
ys, xs = np.where(alpha > 8)
if len(xs) and len(ys):
    pad = 12
    x0, x1 = max(xs.min() - pad, 0), min(xs.max() + pad, w)
    y0, y1 = max(ys.min() - pad, 0), min(ys.max() + pad, h)
    rgba = rgba[y0:y1, x0:x1]

if SIZE:
    ch, cw = rgba.shape[:2]
    scale = SIZE / max(ch, cw)
    rgba = cv2.resize(rgba, (int(cw * scale), int(ch * scale)), interpolation=cv2.INTER_AREA)
    canvas = np.zeros((SIZE, SIZE, 4), np.uint8)
    oy, ox = (SIZE - rgba.shape[0]) // 2, (SIZE - rgba.shape[1]) // 2
    canvas[oy:oy + rgba.shape[0], ox:ox + rgba.shape[1]] = rgba
    rgba = canvas

DST.parent.mkdir(parents=True, exist_ok=True)
cv2.imwrite(str(DST), rgba)
print(f"OK {DST} ({rgba.shape[1]}x{rgba.shape[0]})")
