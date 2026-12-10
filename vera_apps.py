"""
V.E.R.A — Bağımsız Windows Uygulama, Medya, Ses ve Çevrimdışı Komut Yöneticisi
İnternet veya API kotası olmadığında dahi temel masaüstü komutlarını
(uygulama açma, ses/medya kontrolü, yerel not alma, Pomodoro, ekran kilitleme) çalıştırır.
"""

from __future__ import annotations

import ctypes
import datetime
import os
import re
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path
from typing import Callable

# Windows sanal medya & ses tuşları
_VK_MEDIA_NEXT  = 0xB0
_VK_MEDIA_PREV  = 0xB1
_VK_MEDIA_PLAY  = 0xB3
_VK_VOL_MUTE    = 0xAD
_VK_VOL_DOWN    = 0xAE
_VK_VOL_UP      = 0xAF
_KEYEVENTF_UP   = 0x0002


def _tap_vk(vk: int, repeat: int = 1) -> None:
    if sys.platform != "win32":
        return
    try:
        u32 = ctypes.windll.user32
        for _ in range(max(1, repeat)):
            u32.keybd_event(vk, 0, 0, 0)
            u32.keybd_event(vk, 0, _KEYEVENTF_UP, 0)
    except Exception:
        pass


def send_media_key(action: str) -> str:
    act = (action or "").lower().strip()
    if act in ("play", "pause", "play_pause", "toggle"):
        _tap_vk(_VK_MEDIA_PLAY)
        return "Medya oynat/duraklat tuşu gönderildi."
    if act in ("next", "skip", "sonraki"):
        _tap_vk(_VK_MEDIA_NEXT)
        return "Sonraki parçaya geçildi."
    if act in ("prev", "previous", "onceki", "önceki"):
        _tap_vk(_VK_MEDIA_PREV)
        return "Önceki parçaya dönüldü."
    if act in ("vol_up", "up", "artir"):
        _tap_vk(_VK_VOL_UP, repeat=4)
        return "Sistem sesi artırıldı."
    if act in ("vol_down", "down", "azalt"):
        _tap_vk(_VK_VOL_DOWN, repeat=4)
        return "Sistem sesi azaltıldı."
    if act in ("vol_mute", "mute", "sessiz"):
        _tap_vk(_VK_VOL_MUTE)
        return "Sistem sesi kapatıldı / açıldı."
    return "Bilinmeyen medya komutu."


def save_local_note(text: str) -> str:
    local = os.environ.get("LOCALAPPDATA") or str(Path.home())
    notes_dir = Path(local) / "VERA"
    notes_dir.mkdir(parents=True, exist_ok=True)
    notes_file = notes_dir / "notes.txt"
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    with notes_file.open("a", encoding="utf-8") as f:
        f.write(f"[{ts}] {text.strip()}\n")
    return f"Not yerel deftere kaydedildi: \"{text.strip()}\""


def _launch_uwp_app(name_pattern: str) -> bool:
    clean = "".join(ch for ch in name_pattern if ch.isalnum() or ch in " ._-").strip()
    if not clean:
        return False
    try:
        ps = (
            f"$a = Get-StartApps | Where-Object {{ $_.Name -like '*{clean}*' }} | Select-Object -First 1; "
            "if ($a) { Write-Output $a.AppID }"
        )
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True, text=True, timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        app_id = (res.stdout or "").strip().splitlines()[0].strip() if res.stdout else ""
        if app_id:
            subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app_id}"], shell=False)
            return True
    except Exception:
        pass
    return False


def _launch_pwa_window(url: str) -> bool:
    browsers = [
        Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Google" / "Chrome" / "Application" / "chrome.exe",
        Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")) / "Google" / "Chrome" / "Application" / "chrome.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "Application" / "chrome.exe",
        Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
    ]
    for b in browsers:
        if b.is_file():
            try:
                subprocess.Popen([str(b), f"--app={url}"], shell=False)
                return True
            except Exception:
                pass
    return False


def open_discord() -> str:
    localapp = os.environ.get("LOCALAPPDATA", "")
    if localapp:
        for folder in ("Discord", "DiscordPTB", "DiscordCanary"):
            d_dir = Path(localapp) / folder
            upd = d_dir / "Update.exe"
            exe_name = f"{folder}.exe"
            if upd.is_file():
                try:
                    subprocess.Popen(
                        [str(upd), "--processStart", exe_name],
                        shell=False,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
                    return "Discord masaüstü uygulaması açıldı."
                except Exception:
                    pass
            if d_dir.is_dir():
                for app_dir in sorted(d_dir.glob("app-*"), reverse=True):
                    exe = app_dir / exe_name
                    if exe.is_file():
                        try:
                            subprocess.Popen([str(exe)], shell=False)
                            return "Discord masaüstü uygulaması açıldı."
                        except Exception:
                            pass
    if _launch_uwp_app("Discord"):
        return "Discord masaüstü uygulaması açıldı."
    if _launch_pwa_window("https://discord.com/app"):
        return "Discord kurulu bulunamadı, uygulama penceresinde açıldı."
    webbrowser.open("https://discord.com/app")
    return "Discord tarayıcıda açıldı."


def open_spotify() -> str:
    appdata = os.environ.get("APPDATA", "")
    localapp = os.environ.get("LOCALAPPDATA", "")
    for exe in (
        Path(appdata) / "Spotify" / "Spotify.exe" if appdata else None,
        Path(localapp) / "Microsoft" / "WindowsApps" / "Spotify.exe" if localapp else None,
        Path(localapp) / "Spotify" / "Spotify.exe" if localapp else None,
        Path(r"C:\Program Files\Spotify\Spotify.exe"),
    ):
        if exe and exe.is_file():
            try:
                subprocess.Popen([str(exe)], shell=False)
                return "Spotify masaüstü uygulaması açıldı."
            except Exception:
                pass
    if _launch_uwp_app("Spotify"):
        return "Spotify masaüstü uygulaması açıldı."
    try:
        os.startfile("spotify:")
        return "Spotify uygulaması açıldı."
    except Exception:
        pass
    if _launch_pwa_window("https://open.spotify.com"):
        return "Spotify kurulu bulunamadı, uygulama penceresinde açıldı."
    webbrowser.open("https://open.spotify.com")
    return "Spotify tarayıcıda açıldı."


def open_youtube() -> str:
    if _launch_uwp_app("YouTube"):
        return "YouTube uygulaması açıldı."
    if _launch_pwa_window("https://www.youtube.com"):
        return "YouTube uygulama penceresinde açıldı."
    webbrowser.open("https://www.youtube.com")
    return "YouTube açıldı."


def open_netflix() -> str:
    if _launch_uwp_app("Netflix"):
        return "Netflix uygulaması açıldı."
    if _launch_pwa_window("https://www.netflix.com"):
        return "Netflix uygulama penceresinde açıldı."
    webbrowser.open("https://www.netflix.com")
    return "Netflix açıldı."


def open_desktop_app(name: str) -> str:
    low = (name or "").strip().lower()
    if "discord" in low or low == "dc":
        return open_discord()
    if "spotify" in low:
        return open_spotify()
    if "youtube" in low:
        return open_youtube()
    if "netflix" in low:
        return open_netflix()
    if "not" in low or "notepad" in low:
        subprocess.Popen(["notepad.exe"])
        return "Not Defteri açıldı."
    if "hesap" in low or "calc" in low:
        subprocess.Popen(["calc.exe"])
        return "Hesap Makinesi açıldı."
    if "görev" in low or "taskmgr" in low:
        subprocess.Popen(["taskmgr.exe"])
        return "Görev Yöneticisi açıldı."
    if "chrome" in low or "tarayıcı" in low:
        exe = shutil.which("chrome")
        if exe:
            subprocess.Popen([exe])
        else:
            webbrowser.open("https://www.google.com")
        return "Chrome açıldı."
    if _launch_uwp_app(name):
        return f"{name} uygulaması açıldı."
    return f"'{name}' uygulaması bulunamadı."


def try_offline_command(
    text: str,
    on_pomodoro: Callable[[int], None] | None = None,
) -> str | None:
    """
    İnternet veya API anahtarı yokken (ya da hızlı yerel komutlarda) çalışan çevrimdışı komut işleyici.
    Eşleşmezse None döner.
    """
    raw = (text or "").strip()
    low = raw.lower()
    if not low:
        return None

    # 1) Pomodoro / Odaklanma
    if any(k in low for k in ("pomodoro", "odaklan", "odaklanma")):
        m = re.search(r"(\d+)\s*(dk|dakika)", low)
        mins = int(m.group(1)) if m else 25
        mins = max(1, min(120, mins))
        if on_pomodoro:
            on_pomodoro(mins)
        return f"{mins} dakikalık Pomodoro odaklanma sayacı başlatıldı."

    # 2) Yerel not alma ("not al: ...")
    m_note = re.match(r"^(?:not\s+al|not\s+ekle|kaydet)[:\s]+(.+)$", raw, re.IGNORECASE)
    if m_note:
        return save_local_note(m_note.group(1))

    # 3) Sistem sesi & medya kontrolü
    if any(k in low for k in ("sesi aç", "sesi artır", "sesi yükselt")):
        return send_media_key("vol_up")
    if any(k in low for k in ("sesi kıs", "sesi azalt", "sesi düşür")):
        return send_media_key("vol_down")
    if any(k in low for k in ("sesi kapat", "sessize al")):
        return send_media_key("vol_mute")
    if any(k in low for k in ("müziği durdur", "şarkıyı durdur", "müziği başlat", "devam ettir")):
        return send_media_key("play_pause")
    if any(k in low for k in ("sonraki şarkı", "şarkıyı geç", "sonraki parça")):
        return send_media_key("next")
    if any(k in low for k in ("önceki şarkı", "önceki parça")):
        return send_media_key("prev")

    # 4) Bilgisayarı kilitle / kapat
    if "bilgisayarı kilitle" in low or "ekranı kilitle" in low:
        if sys.platform == "win32":
            ctypes.windll.user32.LockWorkStation()
        return "Bilgisayar kilitlendi."
    if "bilgisayarı kapat" in low:
        if sys.platform == "win32":
            subprocess.Popen(["shutdown", "/s", "/t", "30"], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return "Bilgisayar 30 saniye içinde kapatılacak (iptal için: shutdown /a)."

    # 5) Doğrudan uygulama açma
    if low.endswith(" aç") or low in ("discord", "spotify", "youtube", "netflix", "not defteri", "hesap makinesi", "görev yöneticisi", "chrome"):
        target = low[:-3].strip() if low.endswith(" aç") else low
        if any(k in target for k in ("discord", "dc", "spotify", "youtube", "netflix", "not", "hesap", "görev", "chrome")):
            return open_desktop_app(target)

    # 6) Saat / tarih
    if low in ("saat kaç", "saat kaç?", "tarih ne", "bugün günlerden ne"):
        now = datetime.datetime.now()
        return f"Saat {now.strftime('%H:%M')}, tarih {now.strftime('%d.%m.%Y')}."

    return None
