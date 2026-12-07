"""Buang latar guna model segmentasi (rembg / U2Net) — dijalankan dalam .venv-logo.

Guna: .venv-logo\\Scripts\\python.exe tools/rembg_logo.py <src> <dst> [saiz]

Larian pertama akan memuat turun model u2net (~176 MB) ke ~/.u2net.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image
from rembg import remove

src, dst = Path(sys.argv[1]), Path(sys.argv[2])
size = int(sys.argv[3]) if len(sys.argv) > 3 else 0

img = Image.open(src).convert("RGBA")
cut = remove(img)  # U2Net

# potong margin telus
bbox = cut.getbbox()
if bbox:
    cut = cut.crop(bbox)

# beri sedikit padding supaya tidak melekat pada tepi
pad = int(max(cut.size) * 0.03)
canvas = Image.new("RGBA", (cut.width + pad * 2, cut.height + pad * 2), (0, 0, 0, 0))
canvas.paste(cut, (pad, pad))
cut = canvas

if size:
    cut.thumbnail((size, size), Image.LANCZOS)
    square = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    square.paste(cut, ((size - cut.width) // 2, (size - cut.height) // 2))
    cut = square

dst.parent.mkdir(parents=True, exist_ok=True)
cut.save(dst)

alpha = cut.getchannel("A")
transparent = sum(1 for p in alpha.getdata() if p < 16) / (cut.width * cut.height) * 100
print(f"OK {dst} ({cut.width}x{cut.height}) telus {transparent:.1f}%")
