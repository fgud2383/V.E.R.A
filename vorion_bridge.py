"""
V.O.R.I.O.N çekirdek projesini (V.O.R.I.O.N / Vorion) otomatik bulup bağlar.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent


def find_vorion_root() -> Path | None:
    """Bağlı ana V.O.R.I.O.N proje klasörünü arar."""
    candidates: list[Path] = []

    env_path = os.environ.get("VORION_ROOT", "").strip()
    if env_path:
        candidates.append(Path(env_path))

    cfg_txt = APP_DIR / "vorion_path.txt"
    if cfg_txt.is_file():
        try:
            raw = cfg_txt.read_text(encoding="utf-8").strip()
            if raw:
                candidates.append(Path(raw))
        except Exception:
            pass

    parent = APP_DIR.parent
    candidates.extend([
        parent / "V.O.R.I.O.N",
        parent / "Vorion",
        parent / "VORION",
        APP_DIR / "V.O.R.I.O.N",
    ])

    for p in candidates:
        try:
            if (p / "main.py").is_file():
                return p.resolve()
        except Exception:
            pass
    return None


def attach_vorion_core() -> Path | None:
    """Ana V.O.R.I.O.N klasörünü sys.path'e ekler ve yolunu döndürür."""
    root = find_vorion_root()
    if root is not None and str(root) not in sys.path:
        sys.path.insert(0, str(root))
    return root
