#!/usr/bin/env python3
"""
V.E.R.A — Bağımsız Kişisel Yapay Zekâ Masaüstü Asistanı Başlatıcısı
"""

from __future__ import annotations

import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from chat_ui import VeraAppUI


def main() -> None:
    preview = "--preview" in sys.argv
    app = VeraAppUI(preview_mode=preview)
    app.root.mainloop()


if __name__ == "__main__":
    main()
