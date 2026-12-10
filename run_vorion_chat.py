#!/usr/bin/env python3
"""
VORION Sohbet — Bağımsız Obsidian & Gold Anime Yoldaş Uygulaması
Ana V.O.R.I.O.N çekirdeğine (..\V.O.R.I.O.N) otomatik bağlanarak
kadın sesli (Aoede/Kore/Leda) sohbet/muhabbet deneyimi sunar.
"""

from __future__ import annotations

import asyncio
import os
import sys
import threading
import time
import traceback
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from vorion_bridge import attach_vorion_core

VORION_ROOT = attach_vorion_core()
from chat_ui import VorionChatUI


def main() -> None:
    preview = "--preview" in sys.argv
    ui = VorionChatUI(preview_mode=preview)

    if "--background" in sys.argv:
        try:
            ui.root.withdraw()
        except Exception:
            pass

    VorionLive = None
    if not preview:
        if VORION_ROOT is None:
            ui.write_log("SYS: Bağlı V.O.R.I.O.N klasörü bulunamadı (vorion_path.txt veya ..\\V.O.R.I.O.N). Önizleme modunda açıldı.")
            preview = True
        else:
            try:
                # Ana V.O.R.I.O.N çalışma dizininden config/memory/prompt okunsun
                os.chdir(str(VORION_ROOT))
                import main as vorion_main
                VorionLive = vorion_main.VorionLive
            except Exception as exc:
                ui.write_log(f"ERR: V.O.R.I.O.N çekirdeği yüklenemedi ({exc}). Önizleme moduna geçildi.")
                preview = True

    if not preview and VorionLive is not None:
        vorion_ref: list = []

        def _on_clean_shutdown() -> None:
            try:
                if vorion_ref:
                    v = vorion_ref[0]
                    try:
                        v._stop_music()
                    except Exception:
                        pass
                    for attr in ("_webcam_streamer", "_remote_server", "_cloud_bridge"):
                        try:
                            obj = getattr(v, attr, None)
                            if obj is not None:
                                obj.stop()
                        except Exception:
                            pass
            except Exception:
                pass

        ui.on_shutdown = _on_clean_shutdown

        def runner() -> None:
            ui.wait_for_api_key()
            vorion = VorionLive(
                ui,
                mascot=None,
                voice_override=ui.selected_voice,
                companion_mode=True,
            )
            vorion_ref.append(vorion)
            while not ui._closing:
                try:
                    asyncio.run(vorion.run())
                except KeyboardInterrupt:
                    break
                except BaseException as exc:
                    traceback.print_exc()
                    try:
                        ui.write_debug(f"Canlı oturum döngüsü kurtarıldı: {exc}", level="WARN")
                    except Exception:
                        pass
                    time.sleep(3.0)

        threading.Thread(target=runner, daemon=True).start()

    ui.root.mainloop()


if __name__ == "__main__":
    main()
