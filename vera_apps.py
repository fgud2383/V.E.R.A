"""
V.E.R.A — Bağımsız Windows Masaüstü Uygulama Başlatıcısı
Discord, Spotify, YouTube, Netflix ve sistem uygulamalarını tarayıcı sekmesi yerine
doğrudan bilgisayar uygulamalarından (exe / Store UWP / PWA App penceresi) açar.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import webbrowser
from pathlib import Path


def _launch_uwp_app(name_pattern: str) -> bool:
    """Windows Microsoft Store / Başlat Menüsü uygulamasını AppID ile açar."""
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
    """Kurulu masaüstü uygulaması yoksa Chrome/Edge'in bağımsız uygulama penceresiyle (--app=) açar."""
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
    candidates = [
        Path(appdata) / "Spotify" / "Spotify.exe" if appdata else None,
        Path(localapp) / "Microsoft" / "WindowsApps" / "Spotify.exe" if localapp else None,
        Path(localapp) / "Spotify" / "Spotify.exe" if localapp else None,
        Path(r"C:\Program Files\Spotify\Spotify.exe"),
    ]
    for exe in candidates:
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
    # 1) Windows'ta kurulu YouTube PWA / Store uygulaması varsa onu aç
    if _launch_uwp_app("YouTube"):
        return "YouTube uygulaması açıldı."
    # 2) Yoksa Chrome/Edge bağımsız uygulama penceresi (--app=) olarak aç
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
