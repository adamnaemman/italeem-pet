"""Susun atur folder lokal ikut kod kursus.

data/
  courses/<COURSE_CODE>/materials/     fail bahan (PDF, slide, nota)
  courses/<COURSE_CODE>/index.json     metadata bahan yang disimpan
  state/sent.json                      rekod notifikasi (lihat app/store.py)
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

_SAFE_CODE = re.compile(r"[^A-Za-z0-9._-]+")


def normalise_course_code(code: str) -> str:
    """Contoh: 'biit 3304' -> 'BIIT3304' (selamat untuk nama folder)."""
    cleaned = _SAFE_CODE.sub("", code.strip().upper())
    if not cleaned:
        raise ValueError(f"kod kursus tidak sah: {code!r}")
    return cleaned


class CourseWorkspace:
    def __init__(self, courses_dir: Path, course_code: str) -> None:
        self.code = normalise_course_code(course_code)
        self.root = Path(courses_dir) / self.code
        self.materials_dir = self.root / "materials"
        self.index_path = self.root / "index.json"

    def ensure(self) -> "CourseWorkspace":
        self.materials_dir.mkdir(parents=True, exist_ok=True)
        if not self.index_path.exists():
            self._write_index({"course_code": self.code, "materials": {}})
        return self

    def _read_index(self) -> dict[str, Any]:
        try:
            return json.loads(self.index_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {"course_code": self.code, "materials": {}}

    def _write_index(self, data: dict[str, Any]) -> None:
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        self.index_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def save_material(self, filename: str, content: bytes) -> Path:
        """Simpan fail bahan; nama fail disanitasi supaya selamat di Windows."""
        self.ensure()
        safe_name = _SAFE_CODE.sub("_", Path(filename).name) or "material.bin"
        target = self.materials_dir / safe_name
        target.write_bytes(content)

        index = self._read_index()
        index.setdefault("materials", {})[safe_name] = {
            "size": len(content),
            "path": str(target),
        }
        self._write_index(index)
        return target

    def record_metadata(self, filename: str, meta: dict[str, Any]) -> None:
        self.ensure()
        index = self._read_index()
        entry = index.setdefault("materials", {}).setdefault(filename, {})
        entry.update(meta)
        self._write_index(index)

    def materials(self) -> list[str]:
        if not self.materials_dir.exists():
            return []
        return sorted(p.name for p in self.materials_dir.iterdir() if p.is_file())
