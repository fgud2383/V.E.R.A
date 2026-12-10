"""
V.E.R.A — Bağımsız Kişisel Yapay Zekâ Masaüstü Asistanı
Obsidian & Altın Glassmorphism HUD, Tam Ekran (F11 / ⛶), Akıcı Çok Katmanlı
Animasyonlar, Bağımsız Gemini Live Ses Motoru ve Masaüstü Uygulama Başlatıcısı.
"""

from __future__ import annotations

import ctypes
import datetime
import json
import math
import os
import random
import subprocess
import sys
import threading
import time
import tkinter as tk
from collections import deque
from pathlib import Path
from typing import Any, Callable
import webbrowser

# Windows yüksek DPI keskinliği
if sys.platform == "win32":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass

import psutil
import requests
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps, ImageTk

from vera_apps import open_desktop_app
from vera_engine import VeraEngine


def _resource_dir() -> Path:
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return Path(__file__).resolve().parent


def _user_data_dir() -> Path:
    local = os.environ.get("LOCALAPPDATA") or str(Path.home())
    d = Path(local) / "VERA"
    d.mkdir(parents=True, exist_ok=True)
    return d


RES_DIR     = _resource_dir()
ASSETS_DIR  = RES_DIR / "assets"
CONFIG_FILE = _user_data_dir() / "config.json"
LOGO_PNG    = ASSETS_DIR / "vorion_chat_logo.png"
LOGO_ICO    = ASSETS_DIR / "vorion_chat_logo.ico"

POSE_FILES = {
    "idle":     ASSETS_DIR / "avatar_idle.jpg",
    "speaking": ASSETS_DIR / "avatar_speaking.jpg",
    "thinking": ASSETS_DIR / "avatar_thinking.jpg",
}

SYSTEM_NAME = "V.E.R.A"
SUBTITLE    = "Kişisel Yapay Zekâ Asistanı"

FEMALE_VOICES = [
    ("Aoede",  "Aoede — Sıcak & Doğal"),
    ("Kore",   "Kore — Net & Enerjik"),
    ("Leda",   "Leda — Yumuşak & Samimi"),
    ("Zephyr", "Zephyr — Canlı & Modern"),
]

C_BG        = "#080A0F"
C_GOLD      = "#F5A623"
C_GOLD_BRT  = "#FFD166"
C_GOLD_DIM  = "#6B4A14"
C_GOLD_LINE = "#3B2D16"
C_TEXT      = "#F7F3EB"
C_SUBTEXT   = "#B8A98E"
C_MUTED_TXT = "#756A58"
C_GREEN     = "#22C55E"
C_PURPLE    = "#A855F7"
C_RED       = "#EF4444"

DAYS_TR = [
    "Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"
]
MONTHS_TR = [
    "", "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
    "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"
]

WMO_TR = {
    0: ("Açık", "sun"),
    1: ("Az Bulutlu", "partly"),
    2: ("Parçalı Bulutlu", "partly"),
    3: ("Kapalı", "cloud"),
    45: ("Sisli", "cloud"),
    48: ("Kırağılı Sis", "cloud"),
    51: ("Hafif Çiseleme", "rain"),
    53: ("Çiseleme", "rain"),
    55: ("Yoğun Çiseleme", "rain"),
    61: ("Hafif Yağmur", "rain"),
    63: ("Yağmurlu", "rain"),
    65: ("Şiddetli Yağmur", "rain"),
    71: ("Hafif Kar", "snow"),
    73: ("Kar Yağışlı", "snow"),
    75: ("Yoğun Kar", "snow"),
    80: ("Sağanak Yağış", "rain"),
    81: ("Orta Sağanak", "rain"),
    82: ("Şiddetli Sağanak", "rain"),
    95: ("Gök Gürültülü", "storm"),
    96: ("Dolu & Fırtına", "storm"),
    99: ("Şiddetli Fırtına", "storm"),
}


def _load_cfg() -> dict[str, Any]:
    if CONFIG_FILE.exists():
        try:
            return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "gemini_api_key": "",
        "city": "İstanbul",
        "voice": "Aoede",
        "particles": True,
        "fullscreen": False,
    }


def _save_cfg(cfg: dict[str, Any]) -> None:
    try:
        CONFIG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def _rounded_mask(w: int, h: int, r: int) -> Image.Image:
    scale = 2
    mw, mh, mr = w * scale, h * scale, r * scale
    mask = Image.new("L", (mw, mh), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, mw - 1, mh - 1], radius=mr, fill=255)
    return mask.resize((w, h), Image.Resampling.LANCZOS)


def _draw_gold_glass_panel(
    base_rgba: Image.Image,
    box: tuple[int, int, int, int],
    radius: int = 16,
    blur: int = 14,
    tint: tuple[int, int, int, int] = (14, 15, 22, 178),
    border_rgba: tuple[int, int, int, int] = (245, 166, 35, 120),
    top_highlight: bool = True,
) -> None:
    x1, y1, x2, y2 = box
    w, h = max(1, x2 - x1), max(1, y2 - y1)

    crop = base_rgba.crop((x1, y1, x2, y2)).filter(ImageFilter.GaussianBlur(radius=blur))
    overlay = Image.new("RGBA", (w, h), tint)
    glass = Image.alpha_composite(crop, overlay)

    if top_highlight:
        shine = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shine)
        sh_h = min(44, h // 2)
        for row in range(sh_h):
            alpha = int(20 * (1.0 - row / max(1, sh_h)))
            sd.line([(0, row), (w, row)], fill=(255, 209, 102, alpha))
        glass = Image.alpha_composite(glass, shine)

    mask = _rounded_mask(w, h, radius)
    base_rgba.paste(glass, (x1, y1), mask)

    scale = 2
    border_layer = Image.new("RGBA", (w * scale, h * scale), (0, 0, 0, 0))
    bd = ImageDraw.Draw(border_layer)
    bd.rounded_rectangle(
        [1, 1, w * scale - 2, h * scale - 2],
        radius=radius * scale,
        outline=border_rgba,
        width=scale,
    )
    bd.line(
        [(radius * scale, 1), (w * scale - radius * scale, 1)],
        fill=(255, 218, 128, min(255, border_rgba[3] + 75)),
        width=scale,
    )
    base_rgba.alpha_composite(border_layer.resize((w, h), Image.Resampling.LANCZOS), (x1, y1))


class VeraAppUI:
    """V.E.R.A — Tam Ekran Destekli, Akıcı Animasyonlu, Bağımsız AI Asistan Arayüzü."""

    def __init__(self, preview_mode: bool = False) -> None:
        self.preview_mode = preview_mode
        self._cfg = _load_cfg()
        self._closing = False
        self._state = "LISTENING"
        self.muted = False
        self._fullscreen = bool(self._cfg.get("fullscreen", False))

        # Canlı ses seviyesi (gerçek PyAudio RMS değerinden beslenir)
        self._live_audio_rms: float = 0.0
        self._smooth_rms: float = 0.0
        self._eq_bars: list[float] = [0.15] * 14

        # Metrik geçmişleri
        self._hist_cpu: deque[float] = deque([10, 14, 12, 16, 13, 15, 11, 14, 12, 15, 13, 12], maxlen=24)
        self._hist_ram: deque[float] = deque([44, 45, 45, 46, 45, 45, 46, 45, 45, 45, 46, 45], maxlen=24)
        self._hist_gpu: deque[float] = deque([8, 12, 10, 14, 9, 11, 13, 10, 12, 9, 11, 10], maxlen=24)
        self._hist_dsk: deque[float] = deque([62] * 12, maxlen=24)
        self._gpu_pct_cache: float = 10.0

        self._weather = {
            "city": self._cfg.get("city", "İstanbul"),
            "temp": "17°",
            "desc": "Yükleniyor...",
            "humidity": "--%",
            "wind": "-- km/s",
            "icon": "partly",
        }

        self._active_tab = "Ana Sayfa"
        self._current_pose = "idle"
        self._target_pose = "idle"
        self._manual_pose_until = 0.0
        self._crossfade_frames: list[ImageTk.PhotoImage] = []
        self._crossfade_idx = 0
        self._holo_angle = 0.0
        self._wave_phase = 0.0
        self._anim_tick = 0
        self._particles: list[dict[str, float]] = []

        self._bubble_text = "Merhaba! Ben V.E.R.A.\nSenin için buradayım, biraz sohbet edelim mi?"
        self._chat_history: list[tuple[str, str]] = [
            ("Sen", "Selam Vera!"),
            ("Vera", "Selam! Seni gördüğüme sevindim, bugün günün nasıl geçiyor?"),
        ]
        if not self.api_key and not preview_mode:
            self._chat_history.append(
                ("SYS", "Sesli sohbeti başlatmak için Ayarlar'dan ücretsiz Gemini API anahtarını gir.")
            )

        # Tkinter pencere
        self.root = tk.Tk()
        self.root.title("V.E.R.A — Kişisel Yapay Zekâ Asistanı")
        self.root.configure(bg=C_BG)

        if LOGO_ICO.exists():
            try:
                self.root.iconbitmap(str(LOGO_ICO))
            except Exception:
                pass
        if LOGO_PNG.exists():
            try:
                self._win_icon_photo = ImageTk.PhotoImage(Image.open(LOGO_PNG).resize((64, 64), Image.Resampling.LANCZOS))
                self.root.iconphoto(True, self._win_icon_photo)
            except Exception:
                pass

        self._sw = self.root.winfo_screenwidth()
        self._sh = self.root.winfo_screenheight()
        self.W = self._sw if self._fullscreen else min(1400, max(1180, int(self._sw * 0.78)))
        self.H = self._sh if self._fullscreen else min(860, max(720, int(self._sh * 0.80)))
        self._apply_window_geometry()

        self.root.overrideredirect(True)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.bind("<F11>", lambda _e: self._toggle_fullscreen())
        self.root.bind("<Escape>", lambda _e: self._exit_fullscreen_if_active())
        self.root.after(15, self._enable_taskbar_presence)

        self._drag_x = 0
        self._drag_y = 0

        self.canvas = tk.Canvas(
            self.root, width=self.W, height=self.H, bg=C_BG, highlightthickness=0, bd=0
        )
        self.canvas.pack(fill="both", expand=True)

        self._overlay_frame: tk.Frame | None = None
        self._overlay_win_id: int | None = None
        self._pose_pils: dict[str, Image.Image] = {}
        self._pose_photos: dict[str, ImageTk.PhotoImage] = {}

        # Arayüzü inşa et
        self._rebuild_ui()

        # Bağımsız V.E.R.A ses & AI motorunu başlat
        self.engine = VeraEngine(
            get_api_key=lambda: self.api_key,
            get_voice=lambda: self.selected_voice,
            on_log=self.write_log,
            on_state=self.set_state,
            on_audio_level=self.set_audio_level,
        )
        if not preview_mode:
            self.engine.start()

        # Canlı döngüler
        self._tick_clock_and_metrics()
        self._tick_animations()
        threading.Thread(target=self._fetch_weather_bg, daemon=True).start()
        threading.Thread(target=self._poll_gpu_bg, daemon=True).start()

    @property
    def api_key(self) -> str:
        return str(self._cfg.get("gemini_api_key", "") or "").strip()

    @property
    def selected_voice(self) -> str:
        return str(self._cfg.get("voice", "Aoede") or "Aoede")

    # ── Pencere & Tam Ekran Yönetimi ─────────────────────────────────────────
    def _apply_window_geometry(self) -> None:
        if self._fullscreen:
            self.W, self.H = self._sw, self._sh
            self.root.geometry(f"{self.W}x{self.H}+0+0")
        else:
            self.W = min(1400, max(1180, int(self._sw * 0.78)))
            self.H = min(860, max(720, int(self._sh * 0.80)))
            px = max(0, (self._sw - self.W) // 2)
            py = max(0, (self._sh - self.H) // 2)
            self.root.geometry(f"{self.W}x{self.H}+{px}+{py}")

    def _toggle_fullscreen(self) -> None:
        self._fullscreen = not self._fullscreen
        self._cfg["fullscreen"] = self._fullscreen
        _save_cfg(self._cfg)
        self._close_overlay()
        self._apply_window_geometry()
        self.canvas.configure(width=self.W, height=self.H)
        self._rebuild_ui()
        if self._active_tab != "Ana Sayfa":
            self._open_tab_overlay(self._active_tab)

    def _exit_fullscreen_if_active(self) -> None:
        if self._fullscreen:
            self._toggle_fullscreen()

    def _enable_taskbar_presence(self) -> None:
        if sys.platform != "win32":
            return
        try:
            self.root.update_idletasks()
            user32 = ctypes.windll.user32
            hwnd = user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
            get_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
            set_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
            style = get_long(hwnd, -20)
            style = (style & ~0x00000080) | 0x00040000
            set_long(hwnd, -20, style)
            user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0020)
            self.root.withdraw()
            self.root.after(15, lambda: (self.root.deiconify(), self.root.lift(), self.root.focus_force()))
        except Exception:
            pass

    def _rebuild_ui(self) -> None:
        self.canvas.delete("all")
        self._compute_layout()
        self._init_particles()
        self._prepare_all_pose_backgrounds()
        self._bg_item_id = self.canvas.create_image(
            0, 0, anchor="nw", image=self._pose_photos[self._current_pose], tags=("bg",)
        )
        self.canvas.tag_lower("bg")

        self._build_chrome()
        self._build_brand_header()
        self._build_sidebar()
        self._build_system_card()
        self._build_clock()
        self._build_speech_bubble()
        self._build_weather_card()
        self._build_chat_card()
        self._build_quick_commands()
        self._build_bottom_dock()

        for sender, msg in self._chat_history:
            self._append_chat_widget(sender, msg)

    # ── Geometri ─────────────────────────────────────────────────────────────
    def _compute_layout(self) -> None:
        W, H = self.W, self.H
        left_w = max(235, min(280, int(W * 0.175)))
        right_w = max(325, min(390, int(W * 0.245)))
        margin = 24
        dock_h = 80

        self.box_sidebar = (margin, 94, margin + left_w, 404)
        self.box_system  = (margin, 418, margin + left_w, H - dock_h - 116)
        self.box_clock   = (margin + 6, H - dock_h - 100, margin + left_w, H - dock_h - 14)

        rx1 = W - margin - right_w
        rx2 = W - margin
        self.box_weather = (rx1, 40, rx2, 154)
        self.box_chat    = (rx1, 168, rx2, H - dock_h - 242)
        self.box_quick   = (rx1, H - dock_h - 228, rx2, H - dock_h - 14)

        cx1 = margin + left_w + 34
        cx2 = rx1 - 34
        self.box_bubble  = (cx1 + 12, H - dock_h - 122, cx2 - 12, H - dock_h - 20)
        self.box_overlay = (margin + left_w + 20, 80, rx1 - 20, H - dock_h - 20)
        self.box_dock    = (margin, H - dock_h, W - margin, H - 12)
        self.center_aura = ((cx1 + cx2) // 2, int(H * 0.44))

    def _init_particles(self) -> None:
        self._particles = []
        cx1 = self.box_sidebar[2] + 24
        cx2 = self.box_weather[0] - 24
        for _ in range(26):
            self._particles.append({
                "x": random.uniform(cx1, cx2),
                "y": random.uniform(45, self.H - 130),
                "r": random.uniform(1.3, 3.2),
                "vy": random.uniform(0.35, 1.15),
                "vx": random.uniform(-0.22, 0.22),
                "phase": random.uniform(0, math.tau),
                "twinkle": random.uniform(0.05, 0.14),
            })

    # ── Buzlu Cam Kompozitleri + Akıcı Crossfade ─────────────────────────────
    def _compose_pil_for_image(self, path: Path) -> Image.Image:
        W, H = self.W, self.H
        if path.exists():
            src = Image.open(path).convert("RGBA")
            bg = ImageOps.fit(src, (W, H), method=Image.Resampling.LANCZOS, centering=(0.5, 0.36))
            bg = ImageEnhance.Sharpness(bg).enhance(1.18)
            bg = ImageEnhance.Contrast(bg).enhance(1.04)
        else:
            bg = Image.new("RGBA", (W, H), (8, 10, 15, 255))

        vignette = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        vd = ImageDraw.Draw(vignette)
        lw = self.box_sidebar[2] + 45
        rw = W - self.box_weather[0] + 45
        for x in range(lw):
            vd.line([(x, 0), (x, H)], fill=(6, 7, 11, int(155 * (1.0 - x / max(1, lw)))))
        for x in range(rw):
            vd.line([(W - 1 - x, 0), (W - 1 - x, H)], fill=(6, 7, 11, int(165 * (1.0 - x / max(1, rw)))))
        for y in range(140):
            vd.line([(0, H - 1 - y), (W, H - 1 - y)], fill=(6, 7, 11, int(205 * (1.0 - y / 140.0))))
        bg = Image.alpha_composite(bg, vignette)

        _draw_gold_glass_panel(bg, self.box_sidebar, radius=14, blur=14, tint=(13, 14, 20, 170))
        _draw_gold_glass_panel(bg, self.box_system,  radius=14, blur=14, tint=(13, 14, 20, 178))
        _draw_gold_glass_panel(bg, self.box_weather, radius=14, blur=14, tint=(13, 14, 20, 176))
        _draw_gold_glass_panel(bg, self.box_chat,    radius=14, blur=14, tint=(13, 14, 20, 184))
        _draw_gold_glass_panel(bg, self.box_quick,   radius=14, blur=14, tint=(13, 14, 20, 178))
        _draw_gold_glass_panel(bg, self.box_bubble,  radius=14, blur=12, tint=(12, 13, 19, 175), border_rgba=(245, 166, 35, 145))

        chrome_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        cd = ImageDraw.Draw(chrome_layer)
        dy = self.box_dock[1] - 4
        cd.line([(20, dy), (W - 20, dy)], fill=(245, 166, 35, 85), width=1)
        if not self._fullscreen:
            cd.rounded_rectangle([1, 1, W - 2, H - 2], radius=14, outline=(245, 166, 35, 110), width=2)
        bg = Image.alpha_composite(bg, chrome_layer)
        return bg.convert("RGB")

    def _prepare_all_pose_backgrounds(self) -> None:
        fallback = POSE_FILES["idle"]
        self._pose_pils = {}
        self._pose_photos = {}
        for pose_key, p in POSE_FILES.items():
            use_path = p if p.exists() else fallback
            pil_img = self._compose_pil_for_image(use_path)
            self._pose_pils[pose_key] = pil_img
            self._pose_photos[pose_key] = ImageTk.PhotoImage(pil_img)

    def _set_avatar_pose(self, pose: str, manual_secs: float = 0.0) -> None:
        if pose not in self._pose_pils:
            return
        if manual_secs > 0:
            self._manual_pose_until = time.time() + manual_secs
        if pose == self._target_pose:
            return
        prev_pil = self._pose_pils.get(self._current_pose)
        next_pil = self._pose_pils.get(pose)
        self._target_pose = pose
        if prev_pil is not None and next_pil is not None:
            # 5 karelik yumuşak crossfade geçişi (sert zıplamayı tamamen giderir)
            self._crossfade_frames = [
                ImageTk.PhotoImage(Image.blend(prev_pil, next_pil, alpha))
                for alpha in (0.2, 0.4, 0.65, 0.85, 1.0)
            ]
            self._crossfade_idx = 0
        else:
            self._current_pose = pose
            self.canvas.itemconfigure(self._bg_item_id, image=self._pose_photos[pose])

    # ── Pencere Başlığı (Küçült — Tam Ekran ⛶ — Kapat ✕) ─────────────────────
    def _build_chrome(self) -> None:
        drag_bar = self.canvas.create_rectangle(0, 0, self.W - 130, 36, fill="", outline="", tags=("drag",))
        self.canvas.tag_bind(drag_bar, "<ButtonPress-1>", self._start_drag)
        self.canvas.tag_bind(drag_bar, "<B1-Motion>", self._do_drag)
        self.canvas.tag_bind(drag_bar, "<Double-Button-1>", lambda _e: self._toggle_fullscreen())

        min_btn = self.canvas.create_text(self.W - 92, 18, text="—", fill=C_SUBTEXT, font=("Segoe UI", 11, "bold"))
        fs_sym  = "❐" if self._fullscreen else "⛶"
        fs_btn  = self.canvas.create_text(self.W - 58, 18, text=fs_sym, fill=C_SUBTEXT, font=("Segoe UI Symbol", 12))
        cls_btn = self.canvas.create_text(self.W - 24, 18, text="✕", fill=C_SUBTEXT, font=("Segoe UI", 12))

        self.canvas.tag_bind(min_btn, "<Button-1>", lambda _e: self._minimize())
        self.canvas.tag_bind(min_btn, "<Enter>", lambda _e: self.canvas.itemconfigure(min_btn, fill=C_GOLD_BRT))
        self.canvas.tag_bind(min_btn, "<Leave>", lambda _e: self.canvas.itemconfigure(min_btn, fill=C_SUBTEXT))

        self.canvas.tag_bind(fs_btn, "<Button-1>", lambda _e: self._toggle_fullscreen())
        self.canvas.tag_bind(fs_btn, "<Enter>", lambda _e: self.canvas.itemconfigure(fs_btn, fill=C_GOLD_BRT))
        self.canvas.tag_bind(fs_btn, "<Leave>", lambda _e: self.canvas.itemconfigure(fs_btn, fill=C_SUBTEXT))

        self.canvas.tag_bind(cls_btn, "<Button-1>", lambda _e: self._on_close())
        self.canvas.tag_bind(cls_btn, "<Enter>", lambda _e: self.canvas.itemconfigure(cls_btn, fill=C_RED))
        self.canvas.tag_bind(cls_btn, "<Leave>", lambda _e: self.canvas.itemconfigure(cls_btn, fill=C_SUBTEXT))

    def _start_drag(self, event: tk.Event) -> None:
        if self._fullscreen:
            return
        self._drag_x = event.x
        self._drag_y = event.y

    def _do_drag(self, event: tk.Event) -> None:
        if self._fullscreen:
            return
        nx = self.root.winfo_x() + (event.x - self._drag_x)
        ny = self.root.winfo_y() + (event.y - self._drag_y)
        self.root.geometry(f"+{nx}+{ny}")

    def _minimize(self) -> None:
        self.root.overrideredirect(False)
        self.root.iconify()
        self.root.bind("<Map>", self._on_restore_from_min)

    def _on_restore_from_min(self, _event: tk.Event) -> None:
        if self.root.state() == "normal":
            self.root.unbind("<Map>")
            self.root.overrideredirect(True)
            self.root.after(15, self._enable_taskbar_presence)

    # ── Sol Üst Yeni V.E.R.A Logosu & Başlık ─────────────────────────────────
    def _build_brand_header(self) -> None:
        tx = 26
        if LOGO_PNG.exists():
            try:
                logo_img = Image.open(LOGO_PNG).convert("RGBA").resize((46, 46), Image.Resampling.LANCZOS)
                self._header_logo_photo = ImageTk.PhotoImage(logo_img)
                self.canvas.create_image(24, 24, anchor="nw", image=self._header_logo_photo)
                tx = 80
            except Exception:
                pass
        self.canvas.create_text(tx + 1, 35, anchor="w", text=SYSTEM_NAME, fill="#B45309", font=("Segoe UI Semibold", 20, "bold"))
        self.canvas.create_text(tx, 34, anchor="w", text=SYSTEM_NAME, fill=C_GOLD_BRT, font=("Segoe UI Semibold", 20, "bold"))
        self.canvas.create_line(tx, 52, tx + 150, 52, fill=C_GOLD, width=2)
        self.canvas.create_text(tx + 1, 65, anchor="w", text=SUBTITLE, fill=C_SUBTEXT, font=("Segoe UI", 9))

    # ── Sol Menü ─────────────────────────────────────────────────────────────
    def _build_sidebar(self) -> None:
        self._nav_items = [
            ("Ana Sayfa",   "⌂"),
            ("Komutlar",    "≡"),
            ("Sohbet",      "💬"),
            ("Sistem",      "⚙"),
            ("Uygulamalar", "⊞"),
            ("Ayarlar",     "✦"),
            ("Hakkında",    "ⓘ"),
        ]
        self._nav_widgets: dict[str, tuple[int, int, int]] = {}
        x1, y1, x2, _ = self.box_sidebar
        row_h = 41
        start_y = y1 + 12

        for idx, (label, icon) in enumerate(self._nav_items):
            ry1 = start_y + idx * row_h
            ry2 = ry1 + row_h - 4
            tag = f"nav_{idx}"
            rect_id = self._create_round_rect(x1 + 8, ry1, x2 - 8, ry2, r=9, fill="", outline="", tags=(tag,))
            icon_id = self.canvas.create_text(x1 + 28, (ry1 + ry2) // 2, text=icon, fill=C_SUBTEXT, font=("Segoe UI Symbol", 12), tags=(tag,))
            text_id = self.canvas.create_text(x1 + 52, (ry1 + ry2) // 2, anchor="w", text=label, fill=C_TEXT, font=("Segoe UI", 10), tags=(tag,))
            self._nav_widgets[label] = (rect_id, icon_id, text_id)
            self.canvas.tag_bind(tag, "<Button-1>", lambda _e, lbl=label: self._select_tab(lbl))
            self.canvas.tag_bind(tag, "<Enter>", lambda _e, lbl=label: self._hover_nav(lbl, True))
            self.canvas.tag_bind(tag, "<Leave>", lambda _e, lbl=label: self._hover_nav(lbl, False))

        self._refresh_nav_styles()

    def _create_round_rect(self, x1: float, y1: float, x2: float, y2: float, r: float = 10, **kwargs: Any) -> int:
        pts = [
            x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
            x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
        ]
        return self.canvas.create_polygon(pts, smooth=True, **kwargs)

    def _refresh_nav_styles(self) -> None:
        for label, (rect_id, icon_id, text_id) in self._nav_widgets.items():
            if label == self._active_tab:
                self.canvas.itemconfigure(rect_id, fill="#2A2010", outline=C_GOLD, width=1.5)
                self.canvas.itemconfigure(icon_id, fill=C_GOLD_BRT)
                self.canvas.itemconfigure(text_id, fill="#FFFFFF", font=("Segoe UI Semibold", 10))
            else:
                self.canvas.itemconfigure(rect_id, fill="", outline="", width=0)
                self.canvas.itemconfigure(icon_id, fill=C_SUBTEXT)
                self.canvas.itemconfigure(text_id, fill="#E5DAC5", font=("Segoe UI", 10))

    def _hover_nav(self, label: str, entering: bool) -> None:
        if label == self._active_tab:
            return
        rect_id, icon_id, _ = self._nav_widgets[label]
        if entering:
            self.canvas.itemconfigure(rect_id, fill="#1E180F", outline="#78541A", width=1)
            self.canvas.itemconfigure(icon_id, fill=C_GOLD)
        else:
            self.canvas.itemconfigure(rect_id, fill="", outline="", width=0)
            self.canvas.itemconfigure(icon_id, fill=C_SUBTEXT)

    def _select_tab(self, label: str) -> None:
        self._active_tab = label
        self._refresh_nav_styles()
        self._close_overlay()
        if label != "Ana Sayfa":
            self._open_tab_overlay(label)

    # ── Sistem Bilgileri ─────────────────────────────────────────────────────
    def _build_system_card(self) -> None:
        x1, y1, x2, y2 = self.box_system
        self.canvas.create_text(x1 + 14, y1 + 18, anchor="w", text="SİSTEM BİLGİLERİ", fill=C_GOLD_BRT, font=("Segoe UI Semibold", 9))
        self.canvas.create_line(x1 + 12, y1 + 31, x2 - 12, y1 + 31, fill=C_GOLD_LINE, width=1)

        metrics = [("CPU", C_GOLD_BRT, "cpu"), ("RAM", C_PURPLE, "ram"), ("GPU", C_GREEN, "gpu"), ("DISK", "#FF7A00", "dsk")]
        row_h = max(36, ((y2 - y1) - 42) // 4)
        self._sys_val_ids: dict[str, int] = {}
        self._sys_spark_boxes: dict[str, tuple[int, int, int, int, str]] = {}

        for idx, (name, color, key) in enumerate(metrics):
            cy = y1 + 52 + idx * row_h
            self.canvas.create_text(x1 + 14, cy, anchor="w", text=name, fill="#E0D3BC", font=("Segoe UI", 9, "bold"))
            self._sys_val_ids[key] = self.canvas.create_text(x1 + 80, cy, anchor="e", text="0%", fill=C_TEXT, font=("Segoe UI Semibold", 10))
            sx1, sy1, sx2, sy2 = x1 + 94, cy - 13, x2 - 14, cy + 13
            self.canvas.create_line(sx1, sy2, sx2, sy2, fill="#2A2419", width=1)
            self._sys_spark_boxes[key] = (sx1, sy1, sx2, sy2, color)

    def _redraw_sparklines(self) -> None:
        self.canvas.delete("spark")
        for key, vals in {"cpu": self._hist_cpu, "ram": self._hist_ram, "gpu": self._hist_gpu, "dsk": self._hist_dsk}.items():
            sx1, sy1, sx2, sy2, color = self._sys_spark_boxes[key]
            arr = list(vals)
            if len(arr) < 2:
                continue
            step = (sx2 - sx1) / (len(arr) - 1)
            pts: list[float] = []
            for i, v in enumerate(arr):
                pts.extend([sx1 + i * step, sy2 - (max(2.0, min(100.0, float(v))) / 100.0) * (sy2 - sy1)])
            self.canvas.create_line(pts, fill=color, width=1.8, smooth=True, tags=("spark",))
            lx, ly = pts[-2], pts[-1]
            self.canvas.create_oval(lx - 2.2, ly - 2.2, lx + 2.2, ly + 2.2, fill=color, outline="", tags=("spark",))

    # ── Saat ─────────────────────────────────────────────────────────────────
    def _build_clock(self) -> None:
        x1, y1, _, _ = self.box_clock
        self._clock_time_id = self.canvas.create_text(x1 + 2, y1 + 24, anchor="w", text="23:00", fill=C_TEXT, font=("Segoe UI Light", 34))
        self._clock_date_id = self.canvas.create_text(x1 + 4, y1 + 60, anchor="w", text="", fill=C_SUBTEXT, font=("Segoe UI", 9))

    # ── Orta Konuşma Balonu ──────────────────────────────────────────────────
    def _build_speech_bubble(self) -> None:
        x1, y1, x2, y2 = self.box_bubble
        self._bubble_text_id = self.canvas.create_text(
            x1 + 22, y1 + 36, anchor="w", text=self._bubble_text,
            fill=C_TEXT, font=("Segoe UI", 11), width=(x2 - x1) - 48,
        )
        moods = [
            ("👋 Selamla", "idle",     "Merhaba! Seninle konuşmak her zaman harika."),
            ("✨ Konuş",   "speaking", "Harikayım! Bugün neler konuşalım?"),
            ("💭 Düşün",   "thinking", "Hmm, bunu birlikte düşünelim..."),
        ]
        bx, by = x1 + 20, y2 - 20
        for idx, (lbl, pose, line) in enumerate(moods):
            tag = f"mood_{idx}"
            pill = self._create_round_rect(bx, by - 11, bx + 86, by + 11, r=8, fill="#1D170E", outline="#5A4219", width=1, tags=(tag,))
            self.canvas.create_text(bx + 43, by, text=lbl, fill=C_GOLD_BRT, font=("Segoe UI", 8), tags=(tag,))
            self.canvas.tag_bind(tag, "<Button-1>", lambda _e, p=pose, t=line: (self._set_avatar_pose(p, manual_secs=8.0), self.set_bubble(t)))
            self.canvas.tag_bind(tag, "<Enter>", lambda _e, r=pill: self.canvas.itemconfigure(r, fill="#2E2212", outline=C_GOLD))
            self.canvas.tag_bind(tag, "<Leave>", lambda _e, r=pill: self.canvas.itemconfigure(r, fill="#1D170E", outline="#5A4219"))
            bx += 94

        heart = self.canvas.create_text(x2 - 22, by, text="💛", fill=C_GOLD_BRT, font=("Segoe UI Emoji", 11))
        self.canvas.tag_bind(heart, "<Button-1>", lambda _e: self._on_heart_click())

    def _on_heart_click(self) -> None:
        self._set_avatar_pose("speaking", manual_secs=6.0)
        self.set_bubble(random.choice([
            "Senin için buradayım! Biraz sohbet edelim mi?",
            "Keyfin yerinde mi? Bana her şeyi anlatabilirsin!",
            "Müzik açmamı, sohbet etmemi ya da bir şey araştırmamı ister misin?",
        ]))

    def set_bubble(self, text: str) -> None:
        self._bubble_text = text.strip()[:165]
        self._safe_ui(lambda: self.canvas.itemconfigure(self._bubble_text_id, text=self._bubble_text))

    # ── Hava Durumu ──────────────────────────────────────────────────────────
    def _build_weather_card(self) -> None:
        x1, y1, x2, y2 = self.box_weather
        self._weather_icon_center = (x1 + 50, (y1 + y2) // 2)
        self._draw_weather_icon(self._weather["icon"])
        tx = x1 + 102
        self._w_city_id = self.canvas.create_text(tx, y1 + 22, anchor="w", text=self._weather["city"], fill="#E8DAC0", font=("Segoe UI", 10))
        self._w_temp_id = self.canvas.create_text(tx, y1 + 54, anchor="w", text=self._weather["temp"], fill=C_GOLD_BRT, font=("Segoe UI Light", 26))
        self._w_desc_id = self.canvas.create_text(tx, y1 + 82, anchor="w", text=self._weather["desc"], fill=C_TEXT, font=("Segoe UI", 9))
        self._w_meta_id = self.canvas.create_text(
            tx, y1 + 100, anchor="w",
            text=f"Nem: {self._weather['humidity']}  |  Rüzgar: {self._weather['wind']}",
            fill=C_SUBTEXT, font=("Segoe UI", 8),
        )

    def _draw_weather_icon(self, kind: str) -> None:
        self.canvas.delete("w_icon")
        cx, cy = self._weather_icon_center
        if kind == "sun":
            self.canvas.create_oval(cx - 14, cy - 14, cx + 14, cy + 14, outline=C_GOLD_BRT, width=2, tags=("w_icon",))
            for deg in range(0, 360, 45):
                rad = math.radians(deg)
                self.canvas.create_line(cx + math.cos(rad) * 19, cy + math.sin(rad) * 19, cx + math.cos(rad) * 25, cy + math.sin(rad) * 25, fill=C_GOLD, width=2, tags=("w_icon",))
        else:
            self.canvas.create_oval(cx - 22, cy - 10, cx - 2, cy + 8, outline=C_GOLD_BRT, width=2, tags=("w_icon",))
            self.canvas.create_oval(cx - 12, cy - 20, cx + 14, cy + 6, outline=C_GOLD_BRT, width=2, tags=("w_icon",))
            self.canvas.create_oval(cx + 4, cy - 10, cx + 22, cy + 8, outline=C_GOLD_BRT, width=2, tags=("w_icon",))
            self.canvas.create_line(cx - 14, cy + 8, cx + 14, cy + 8, fill=C_GOLD_BRT, width=2, tags=("w_icon",))
            if kind in ("rain", "storm"):
                for dx in (-10, 0, 10):
                    self.canvas.create_line(cx + dx, cy + 13, cx + dx - 3, cy + 21, fill=C_GOLD, width=2, tags=("w_icon",))

    def _fetch_weather_bg(self) -> None:
        city = str(self._cfg.get("city", "İstanbul") or "İstanbul").strip()
        try:
            geo = requests.get("https://geocoding-api.open-meteo.com/v1/search", params={"name": city, "count": 1, "language": "tr", "format": "json"}, timeout=8)
            geo.raise_for_status()
            results = geo.json().get("results") or []
            if not results:
                return
            lat, lon = results[0]["latitude"], results[0]["longitude"]
            city_name = results[0].get("name") or city
            fc = requests.get(
                "https://api.open-meteo.com/v1/forecast",
                params={"latitude": lat, "longitude": lon, "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code", "timezone": "auto"},
                timeout=8,
            )
            fc.raise_for_status()
            cur = fc.json().get("current") or {}
            desc, icon = WMO_TR.get(int(cur.get("weather_code", 0)), ("Parçalı Bulutlu", "partly"))
            self._weather = {
                "city": city_name,
                "temp": f"{round(float(cur.get('temperature_2m', 17)))}°",
                "desc": desc,
                "humidity": f"{round(float(cur.get('relative_humidity_2m', 60)))}%",
                "wind": f"{round(float(cur.get('wind_speed_10m', 10)))} km/s",
                "icon": icon,
            }
            def _apply() -> None:
                self.canvas.itemconfigure(self._w_city_id, text=self._weather["city"])
                self.canvas.itemconfigure(self._w_temp_id, text=self._weather["temp"])
                self.canvas.itemconfigure(self._w_desc_id, text=self._weather["desc"])
                self.canvas.itemconfigure(self._w_meta_id, text=f"Nem: {self._weather['humidity']}  |  Rüzgar: {self._weather['wind']}")
                self._draw_weather_icon(self._weather["icon"])
            self._safe_ui(_apply)
        except Exception:
            pass

    # ── Sohbet Kartı ─────────────────────────────────────────────────────────
    def _build_chat_card(self) -> None:
        x1, y1, x2, y2 = self.box_chat
        self.canvas.create_text(x1 + 14, y1 + 18, anchor="w", text="V.E.R.A SOHBET", fill=C_GOLD_BRT, font=("Segoe UI Semibold", 9))
        b_clr = self.canvas.create_text(x2 - 20, y1 + 18, text="↺", fill=C_SUBTEXT, font=("Segoe UI", 10))
        b_exp = self.canvas.create_text(x2 - 42, y1 + 18, text="▢", fill=C_SUBTEXT, font=("Segoe UI", 9))
        b_cfg = self.canvas.create_text(x2 - 64, y1 + 18, text="⚙", fill=C_SUBTEXT, font=("Segoe UI", 10))
        self.canvas.tag_bind(b_clr, "<Button-1>", lambda _e: self._clear_chat())
        self.canvas.tag_bind(b_exp, "<Button-1>", lambda _e: self._select_tab("Sohbet"))
        self.canvas.tag_bind(b_cfg, "<Button-1>", lambda _e: self._select_tab("Ayarlar"))
        self.canvas.create_line(x1 + 12, y1 + 31, x2 - 12, y1 + 31, fill=C_GOLD_LINE, width=1)

        self._chat_text = tk.Text(
            self.root, bg="#0F1118", fg=C_TEXT, insertbackground=C_GOLD,
            relief="flat", bd=0, highlightthickness=0, wrap="word",
            font=("Segoe UI", 9), padx=6, pady=4, cursor="arrow", state="disabled",
        )
        self._chat_text.tag_configure("user_lbl", foreground=C_GOLD_BRT, font=("Segoe UI Semibold", 9))
        self._chat_text.tag_configure("bot_lbl", foreground=C_GOLD, font=("Segoe UI Semibold", 9))
        self._chat_text.tag_configure("sys_lbl", foreground="#8B806D", font=("Segoe UI", 8))
        self._chat_text.tag_configure("err_lbl", foreground=C_RED, font=("Segoe UI Semibold", 9))
        self._chat_text.tag_configure("body", foreground=C_TEXT, font=("Segoe UI", 9))
        self.canvas.create_window(x1 + 11, y1 + 36, anchor="nw", width=(x2 - x1) - 22, height=(y2 - y1) - 82, window=self._chat_text)

        iy1, iy2 = y2 - 38, y2 - 10
        self._create_round_rect(x1 + 12, iy1, x2 - 12, iy2, r=8, fill="#0B0D13", outline="#5C441B", width=1)
        self._chat_entry = tk.Entry(self.root, bg="#0B0D13", fg=C_TEXT, insertbackground=C_GOLD_BRT, relief="flat", bd=0, highlightthickness=0, font=("Segoe UI", 9))
        self._setup_placeholder(self._chat_entry, "Bir şeyler yaz...")
        self._chat_entry.bind("<Return>", lambda _e: self._submit_entry(self._chat_entry, "Bir şeyler yaz..."))
        self.canvas.create_window(x1 + 20, iy1 + 4, anchor="nw", width=(x2 - x1) - 66, height=20, window=self._chat_entry)
        send_ic = self.canvas.create_text(x2 - 26, (iy1 + iy2) // 2, text="➤", fill=C_GOLD_BRT, font=("Segoe UI", 11))
        self.canvas.tag_bind(send_ic, "<Button-1>", lambda _e: self._submit_entry(self._chat_entry, "Bir şeyler yaz..."))

    def _clear_chat(self) -> None:
        self._chat_history.clear()
        self._chat_text.configure(state="normal")
        self._chat_text.delete("1.0", "end")
        self._chat_text.configure(state="disabled")

    def _append_chat_widget(self, sender: str, msg: str) -> None:
        self._chat_text.configure(state="normal")
        if sender == "Sen":
            self._chat_text.insert("end", "Sen: ", "user_lbl")
            self._chat_text.insert("end", f"{msg}\n\n", "body")
        elif sender == "SYS":
            self._chat_text.insert("end", f"• {msg}\n", "sys_lbl")
        elif sender == "ERR":
            self._chat_text.insert("end", f"⚠ {msg}\n\n", "err_lbl")
        else:
            self._chat_text.insert("end", "Vera: ", "bot_lbl")
            self._chat_text.insert("end", f"{msg}\n\n", "body")
        self._chat_text.see("end")
        self._chat_text.configure(state="disabled")

    # ── Hızlı Komutlar (Masaüstü Uygulamalarından Açar!) ─────────────────────
    def _build_quick_commands(self) -> None:
        x1, y1, x2, y2 = self.box_quick
        self.canvas.create_text(x1 + 14, y1 + 16, anchor="w", text="HIZLI KOMUTLAR", fill=C_GOLD_BRT, font=("Segoe UI Semibold", 9))
        commands = [
            ("Spotify Aç",   "#1DB954", "♫", lambda: self._run_app("spotify")),
            ("YouTube Aç",   "#FF2E2E", "▶", lambda: self._run_app("youtube")),
            ("Discord Aç",   "#5865F2", "◈", lambda: self._run_app("discord")),
            ("Netflix Aç",   "#E50914", "N", lambda: self._run_app("netflix")),
            ("Hava Durumu",  C_GOLD,    "☁", self._quick_weather),
            ("Not Defteri",  "#94A3B8", "✎", lambda: self._run_app("notepad")),
        ]
        row_h = max(27, ((y2 - y1) - 34) // len(commands))
        start_y = y1 + 28
        for idx, (label, badge_color, sym, action) in enumerate(commands):
            ry1 = start_y + idx * row_h
            ry2 = ry1 + row_h - 4
            cy = (ry1 + ry2) // 2
            tag = f"qcmd_{idx}"
            rect = self._create_round_rect(x1 + 12, ry1, x2 - 12, ry2, r=7, fill="#14161F", outline="#382C18", width=1, tags=(tag,))
            self.canvas.create_oval(x1 + 20, cy - 8, x1 + 36, cy + 8, fill=badge_color, outline="", tags=(tag,))
            self.canvas.create_text(x1 + 28, cy, text=sym, fill="#FFFFFF", font=("Segoe UI", 8, "bold"), tags=(tag,))
            self.canvas.create_text(x1 + 46, cy, anchor="w", text=label, fill=C_TEXT, font=("Segoe UI", 9), tags=(tag,))
            self.canvas.create_text(x2 - 22, cy, text="›", fill=C_SUBTEXT, font=("Segoe UI", 12), tags=(tag,))
            self.canvas.tag_bind(tag, "<Button-1>", lambda _e, fn=action, lbl=label: self._run_quick(lbl, fn))
            self.canvas.tag_bind(tag, "<Enter>", lambda _e, r=rect: self.canvas.itemconfigure(r, fill="#241D12", outline=C_GOLD))
            self.canvas.tag_bind(tag, "<Leave>", lambda _e, r=rect: self.canvas.itemconfigure(r, fill="#14161F", outline="#382C18"))

    def _run_quick(self, label: str, fn: Callable[[], None]) -> None:
        self.write_log(f"Sen: {label}")
        self._set_avatar_pose("speaking", manual_secs=3.0)
        threading.Thread(target=fn, daemon=True).start()

    def _run_app(self, app_key: str) -> None:
        res = open_desktop_app(app_key)
        self.write_log(f"VERA: {res}")

    def _quick_weather(self) -> None:
        self._fetch_weather_bg()
        w = self._weather
        self.write_log(f"VERA: {w['city']} şu an {w['temp']}, {w['desc']} (Nem: {w['humidity']}, Rüzgar: {w['wind']}).")

    # ── Alt Dock (Mikrofon + İkonlar + Komut + 14-Bar Ekolayzır & Enerji Küresi)
    def _build_bottom_dock(self) -> None:
        x1, y1, x2, y2 = self.box_dock
        cy = (y1 + y2) // 2

        mx = x1 + 34
        self._mic_center = (mx, cy)
        self._mic_outer = self.canvas.create_oval(mx - 31, cy - 31, mx + 31, cy + 31, fill="#14110B", outline="#6E4D14", width=1.5, tags=("mic_btn",))
        self._mic_ring  = self.canvas.create_oval(mx - 26, cy - 26, mx + 26, cy + 26, fill="#1F180D", outline=C_GOLD_BRT, width=2.2, tags=("mic_btn",))
        self.canvas.create_oval(mx - 5, cy - 12, mx + 5, cy + 2, fill=C_GOLD_BRT, outline="", tags=("mic_btn",))
        self.canvas.create_arc(mx - 9, cy - 8, mx + 9, cy + 7, start=200, extent=140, style="arc", outline=C_GOLD_BRT, width=2, tags=("mic_btn",))
        self.canvas.create_line(mx, cy + 7, mx, cy + 13, fill=C_GOLD_BRT, width=2, tags=("mic_btn",))
        self.canvas.create_line(mx - 6, cy + 13, mx + 6, cy + 13, fill=C_GOLD_BRT, width=2, tags=("mic_btn",))
        self.canvas.tag_bind("mic_btn", "<Button-1>", lambda _e: self._toggle_mic())

        dock_icons = [
            ("⊞", lambda: self._select_tab("Uygulamalar")),
            ("⛶", self._toggle_fullscreen),
            ("♫", lambda: self._run_quick("Spotify Aç", lambda: self._run_app("spotify"))),
            ("⚙", lambda: self._select_tab("Ayarlar")),
        ]
        ix = mx + 68
        for sym, fn in dock_icons:
            ic = self.canvas.create_text(ix, cy, text=sym, fill=C_GOLD, font=("Segoe UI Symbol", 15))
            self.canvas.tag_bind(ic, "<Button-1>", lambda _e, f=fn: f())
            self.canvas.tag_bind(ic, "<Enter>", lambda _e, i=ic: self.canvas.itemconfigure(i, fill="#FFFFFF"))
            self.canvas.tag_bind(ic, "<Leave>", lambda _e, i=ic: self.canvas.itemconfigure(i, fill=C_GOLD))
            ix += 46

        cmd_x1 = ix + 18
        cmd_x2 = x2 - 260
        self._create_round_rect(cmd_x1, cy - 20, cmd_x2, cy + 20, r=10, fill="#0D0F16", outline="#63481A", width=1.2)
        self._cmd_entry = tk.Entry(self.root, bg="#0D0F16", fg=C_TEXT, insertbackground=C_GOLD_BRT, relief="flat", bd=0, highlightthickness=0, font=("Segoe UI", 10))
        self._setup_placeholder(self._cmd_entry, "V.E.R.A'ya bir şey sor veya komut ver...")
        self._cmd_entry.bind("<Return>", lambda _e: self._submit_entry(self._cmd_entry, "V.E.R.A'ya bir şey sor veya komut ver..."))
        self.canvas.create_window(cmd_x1 + 14, cy - 12, anchor="nw", width=(cmd_x2 - cmd_x1) - 56, height=24, window=self._cmd_entry)
        cmd_send = self.canvas.create_text(cmd_x2 - 22, cy, text="➤", fill=C_GOLD_BRT, font=("Segoe UI", 13))
        self.canvas.tag_bind(cmd_send, "<Button-1>", lambda _e: self._submit_entry(self._cmd_entry, "V.E.R.A'ya bir şey sor veya komut ver..."))

        self._wave_box = (cmd_x2 + 22, cy - 26, x2 - 8, cy + 26)
        self._orb_center = (x2 - 34, cy)

    def _toggle_mic(self) -> None:
        self.muted = not self.muted
        self.engine.muted = self.muted
        if self.muted:
            self.set_state("MUTED")
            self.set_bubble("Mikrofon kapatıldı. Tekrar konuşmak için mikrofon simgesine tıkla.")
        else:
            self.set_state("LISTENING")
            self.set_bubble("Dinliyorum! Ne konuşalım?")

    def _setup_placeholder(self, entry: tk.Entry, placeholder: str) -> None:
        entry.insert(0, placeholder)
        entry.configure(fg=C_MUTED_TXT)
        entry.bind("<FocusIn>", lambda _e: (entry.delete(0, "end"), entry.configure(fg=C_TEXT)) if entry.get() == placeholder else None)
        entry.bind("<FocusOut>", lambda _e: (entry.insert(0, placeholder), entry.configure(fg=C_MUTED_TXT)) if not entry.get().strip() else None)

    def _submit_entry(self, entry: tk.Entry, placeholder: str) -> None:
        txt = entry.get().strip()
        if not txt or txt == placeholder:
            return
        entry.delete(0, "end")
        self.write_log(f"Sen: {txt}")
        low = txt.lower()
        if low in ("discord aç", "discord", "spotify aç", "spotify", "youtube aç", "youtube", "netflix aç", "netflix", "not defteri aç"):
            self._set_avatar_pose("speaking", manual_secs=3.0)
            threading.Thread(target=self._run_app, args=(low,), daemon=True).start()
            return
        self.engine.send_text(txt)

    # ── İkincil Sekmeler ─────────────────────────────────────────────────────
    def _close_overlay(self) -> None:
        if self._overlay_win_id is not None:
            self.canvas.delete(self._overlay_win_id)
            self._overlay_win_id = None
        if self._overlay_frame is not None:
            self._overlay_frame.destroy()
            self._overlay_frame = None

    def _open_tab_overlay(self, tab: str) -> None:
        x1, y1, x2, y2 = self.box_overlay
        frame = tk.Frame(self.root, bg="#101219", highlightbackground=C_GOLD, highlightthickness=1)
        self._overlay_frame = frame
        self._overlay_win_id = self.canvas.create_window(x1, y1, anchor="nw", width=x2 - x1, height=y2 - y1, window=frame)

        hdr = tk.Frame(frame, bg="#161922", height=44)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)
        tk.Label(hdr, text=tab.upper(), bg="#161922", fg=C_GOLD_BRT, font=("Segoe UI Semibold", 11)).pack(side="left", padx=16)
        tk.Button(
            hdr, text="✕ Ana Sayfa", bg="#261E11", fg=C_GOLD_BRT, activebackground="#382B16",
            activeforeground="#FFFFFF", relief="flat", bd=0, padx=12, pady=4,
            font=("Segoe UI", 9), cursor="hand2", command=lambda: self._select_tab("Ana Sayfa"),
        ).pack(side="right", padx=12, pady=8)

        body = tk.Frame(frame, bg="#101219")
        body.pack(fill="both", expand=True, padx=16, pady=12)

        if tab == "Komutlar":
            self._fill_commands_tab(body)
        elif tab == "Sohbet":
            self._fill_chat_tab(body)
        elif tab == "Sistem":
            self._fill_system_tab(body)
        elif tab == "Uygulamalar":
            self._fill_apps_tab(body)
        elif tab == "Ayarlar":
            self._fill_settings_tab(body)
        elif tab == "Hakkında":
            self._fill_about_tab(body)

    def _fill_commands_tab(self, parent: tk.Frame) -> None:
        cmds = [
            ("💬 Sohbet Başlat", "Nasılsın Vera, bugün biraz sohbet edelim!"),
            ("🌤️ Hava Durumu",   "Bugün hava nasıl?"),
            ("🎵 Spotify Aç",    "Spotify aç"),
            ("◈ Discord Aç",     "Discord aç"),
            ("▶ YouTube Aç",     "YouTube aç"),
            ("🎬 Netflix Aç",    "Netflix aç"),
            ("📝 Not Defteri",   "Not defteri aç"),
            ("😂 Espri Yap",     "Bana güzel bir espri yap"),
        ]
        grid = tk.Frame(parent, bg="#101219")
        grid.pack(fill="both", expand=True)
        for i, (title, prompt) in enumerate(cmds):
            r, c = divmod(i, 2)
            tk.Button(
                grid, text=f"{title}\n{prompt}", bg="#171A24", fg=C_TEXT,
                activebackground="#292113", activeforeground="#FFFFFF",
                relief="flat", bd=0, padx=14, pady=12, justify="left", anchor="w",
                font=("Segoe UI", 10), cursor="hand2",
                command=lambda p=prompt: (self._select_tab("Ana Sayfa"), self.write_log(f"Sen: {p}"), self.engine.send_text(p)),
            ).grid(row=r, column=c, sticky="nsew", padx=6, pady=6)
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

    def _fill_chat_tab(self, parent: tk.Frame) -> None:
        txt = tk.Text(parent, bg="#0B0D13", fg=C_TEXT, relief="flat", bd=0, wrap="word", font=("Segoe UI", 10), padx=10, pady=8)
        txt.tag_configure("u", foreground=C_GOLD_BRT, font=("Segoe UI Semibold", 10))
        txt.tag_configure("b", foreground=C_GOLD, font=("Segoe UI Semibold", 10))
        for s, m in self._chat_history:
            txt.insert("end", f"{s}: ", "u" if s == "Sen" else "b")
            txt.insert("end", f"{m}\n\n")
        txt.configure(state="disabled")
        txt.see("end")
        txt.pack(fill="both", expand=True)

    def _fill_system_tab(self, parent: tk.Frame) -> None:
        vm = psutil.virtual_memory()
        dk = psutil.disk_usage(os.path.abspath(os.sep))
        cpu = psutil.cpu_percent(interval=None)
        batt = psutil.sensors_battery()
        batt_txt = f"%{batt.percent:.0f} ({'Şarjda' if batt.power_plugged else 'Pilde'})" if batt else "Masaüstü / Pil Yok"
        for k, v in [
            ("İşlemci (CPU)", f"%{cpu:.0f} ({psutil.cpu_count(logical=True)} çekirdek)"),
            ("Bellek (RAM)",  f"%{vm.percent:.0f} ({vm.used/(1024**3):.1f} / {vm.total/(1024**3):.1f} GB)"),
            ("Grafik (GPU)",  f"%{self._gpu_pct_cache:.0f}"),
            ("Disk Alanı",    f"%{dk.percent:.0f} ({dk.used/(1024**3):.0f} / {dk.total/(1024**3):.0f} GB)"),
            ("Pil Durumu",    batt_txt),
            ("Aktif Ses",     self.selected_voice),
        ]:
            card = tk.Frame(parent, bg="#171A24", padx=14, pady=10)
            card.pack(fill="x", pady=5)
            tk.Label(card, text=k, bg="#171A24", fg=C_GOLD_BRT, font=("Segoe UI Semibold", 10)).pack(side="left")
            tk.Label(card, text=v, bg="#171A24", fg=C_TEXT, font=("Segoe UI", 10)).pack(side="right")

    def _fill_apps_tab(self, parent: tk.Frame) -> None:
        apps = [
            ("Spotify",        "spotify"),
            ("YouTube",        "youtube"),
            ("Discord",        "discord"),
            ("Netflix",        "netflix"),
            ("Google Chrome",  "chrome"),
            ("Not Defteri",    "notepad"),
            ("Hesap Makinesi", "calc"),
            ("Görev Yönet.",   "taskmgr"),
        ]
        grid = tk.Frame(parent, bg="#101219")
        grid.pack(fill="both", expand=True)
        for i, (name, key) in enumerate(apps):
            r, c = divmod(i, 2)
            tk.Button(
                grid, text=name, bg="#171A24", fg=C_TEXT,
                activebackground="#362814", activeforeground="#FFFFFF",
                relief="flat", bd=0, pady=14, font=("Segoe UI Semibold", 10), cursor="hand2",
                command=lambda n=name, k=key: self._run_quick(f"{n} Aç", lambda: self._run_app(k)),
            ).grid(row=r, column=c, sticky="nsew", padx=6, pady=6)
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

    def _fill_settings_tab(self, parent: tk.Frame) -> None:
        # 1) V.E.R.A'nın Kendi Bağımsız Gemini API Anahtarı
        tk.Label(parent, text="Gemini API Anahtarı (V.E.R.A Bağımsız Ses & AI)", bg="#101219", fg=C_GOLD_BRT, font=("Segoe UI Semibold", 10)).pack(anchor="w", pady=(2, 4))
        row_api = tk.Frame(parent, bg="#101219")
        row_api.pack(fill="x", pady=(0, 6))
        api_var = tk.StringVar(value=self.api_key)
        tk.Entry(row_api, textvariable=api_var, show="•", bg="#0B0D13", fg=C_TEXT, insertbackground=C_GOLD, relief="flat", font=("Segoe UI", 10)).pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))

        def _save_api() -> None:
            k = api_var.get().strip()
            self._cfg["gemini_api_key"] = k
            _save_cfg(self._cfg)
            self.engine.reconnect()
            self.set_bubble("API anahtarı kaydedildi! Canlı ses bağlantısı başlatılıyor...")
            self.write_log("SYS: Gemini API anahtarı kaydedildi, canlı ses bağlanıyor...")

        tk.Button(row_api, text="Kaydet & Bağlan", bg=C_GOLD, fg="#0A0C10", relief="flat", padx=12, pady=6, font=("Segoe UI Semibold", 9), cursor="hand2", command=_save_api).pack(side="right")

        link = tk.Label(parent, text="🔑 Ücretsiz Gemini API Anahtarı Al (aistudio.google.com/apikey)", bg="#101219", fg=C_GOLD, font=("Segoe UI", 8, "underline"), cursor="hand2")
        link.pack(anchor="w", pady=(0, 12))
        link.bind("<Button-1>", lambda _e: webbrowser.open("https://aistudio.google.com/apikey"))

        # 2) Ses Profili — Seçince anında 'Merhaba!' diye önizleme okur!
        hdr_v = tk.Frame(parent, bg="#101219")
        hdr_v.pack(fill="x", pady=(2, 4))
        tk.Label(hdr_v, text="Ses Profili (Tıklayınca sesli 'Merhaba!' der)", bg="#101219", fg=C_GOLD_BRT, font=("Segoe UI Semibold", 10)).pack(side="left")
        tk.Button(
            hdr_v, text="🔊 Sesi Dinle", bg="#261E11", fg=C_GOLD_BRT, relief="flat",
            padx=10, pady=2, font=("Segoe UI", 8), cursor="hand2",
            command=lambda: self.engine.preview_voice(self.selected_voice),
        ).pack(side="right")

        voice_var = tk.StringVar(value=self.selected_voice)
        for code, desc in FEMALE_VOICES:
            tk.Radiobutton(
                parent, text=desc, variable=voice_var, value=code,
                bg="#101219", fg=C_TEXT, selectcolor="#2A2010",
                activebackground="#101219", activeforeground=C_GOLD_BRT,
                font=("Segoe UI", 9),
                command=lambda c=code: self._on_select_voice(c),
            ).pack(anchor="w", pady=1)

        # 3) Ekran & Animasyon
        row_opts = tk.Frame(parent, bg="#101219")
        row_opts.pack(fill="x", pady=(10, 10))
        part_var = tk.BooleanVar(value=bool(self._cfg.get("particles", True)))
        tk.Checkbutton(
            row_opts, text="Hologram & Altın Parçacık Animasyonları",
            variable=part_var, bg="#101219", fg=C_TEXT, selectcolor="#2A2010",
            activebackground="#101219", activeforeground=C_GOLD_BRT, font=("Segoe UI", 9),
            command=lambda: self._toggle_particles(part_var.get()),
        ).pack(side="left")
        tk.Button(
            row_opts, text="⛶ Tam Ekran (F11)", bg="#1E1A12", fg=C_GOLD_BRT, relief="flat",
            padx=10, pady=4, font=("Segoe UI", 8), cursor="hand2", command=self._toggle_fullscreen,
        ).pack(side="right")

        # 4) Hava Durumu Şehri
        tk.Label(parent, text="Hava Durumu Şehri", bg="#101219", fg=C_GOLD_BRT, font=("Segoe UI Semibold", 10)).pack(anchor="w", pady=(2, 4))
        row_city = tk.Frame(parent, bg="#101219")
        row_city.pack(fill="x")
        city_var = tk.StringVar(value=str(self._cfg.get("city", "İstanbul")))
        tk.Entry(row_city, textvariable=city_var, bg="#0B0D13", fg=C_TEXT, insertbackground=C_GOLD, relief="flat", font=("Segoe UI", 10)).pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))

        def _save_city() -> None:
            self._cfg["city"] = city_var.get().strip() or "İstanbul"
            _save_cfg(self._cfg)
            threading.Thread(target=self._fetch_weather_bg, daemon=True).start()
            self.set_bubble(f"Hava durumu şehri {self._cfg['city']} olarak güncellendi!")

        tk.Button(row_city, text="Kaydet", bg=C_GOLD, fg="#0A0C10", relief="flat", padx=14, pady=6, font=("Segoe UI Semibold", 9), cursor="hand2", command=_save_city).pack(side="right")

    def _on_select_voice(self, voice_code: str) -> None:
        self._cfg["voice"] = voice_code
        _save_cfg(self._cfg)
        self._set_avatar_pose("speaking", manual_secs=4.0)
        self.set_bubble(f"Merhaba! Ben V.E.R.A ({voice_code} sesi). Sesimi nasıl buldun?")
        self.engine.preview_voice(voice_code)
        self.engine.reconnect()

    def _toggle_particles(self, enabled: bool) -> None:
        self._cfg["particles"] = bool(enabled)
        _save_cfg(self._cfg)
        if not enabled:
            self.canvas.delete("fx_particle")
            self.canvas.delete("fx_holo")

    def _fill_about_tab(self, parent: tk.Frame) -> None:
        tk.Label(parent, text="V.E.R.A — Kişisel Yapay Zekâ Asistanı", bg="#101219", fg=C_GOLD_BRT, font=("Segoe UI Semibold", 13)).pack(anchor="w", pady=(6, 8))
        info = (
            "V.E.R.A, tamamen bağımsız çalışan yeni nesil masaüstü yapay zekâ asistanıdır.\n\n"
            "• Gerçek zamanlı çift yönlü sesli sohbet (Gemini Live)\n"
            "• 4 farklı kadın ses profili ve anlık ses önizleme\n"
            "• Tam ekran modu (F11 veya sağ üst ⛶ tuşu)\n"
            "• Masaüstü uygulamalarını (Discord, Spotify, YouTube, Netflix) doğrudan açma\n"
            "• Akıcı crossfade ifadeler, dönen altın hologram halkaları ve canlı ekolayzır"
        )
        tk.Label(parent, text=info, bg="#101219", fg=C_TEXT, justify="left", font=("Segoe UI", 10)).pack(anchor="w")

    # ── Akıcı Animasyon & Telemetri Döngüleri (~38 FPS) ──────────────────────
    def _tick_clock_and_metrics(self) -> None:
        if self._closing:
            return
        now = datetime.datetime.now()
        self.canvas.itemconfigure(self._clock_time_id, text=now.strftime("%H:%M"))
        self.canvas.itemconfigure(self._clock_date_id, text=f"{now.day} {MONTHS_TR[now.month]} {now.year} {DAYS_TR[now.weekday()]}")
        try:
            cpu = psutil.cpu_percent(interval=None)
            ram = psutil.virtual_memory().percent
            dsk = psutil.disk_usage(os.path.abspath(os.sep)).percent
            gpu = self._gpu_pct_cache
            self._hist_cpu.append(cpu)
            self._hist_ram.append(ram)
            self._hist_gpu.append(gpu)
            self._hist_dsk.append(dsk)
            self.canvas.itemconfigure(self._sys_val_ids["cpu"], text=f"{int(round(cpu))}%")
            self.canvas.itemconfigure(self._sys_val_ids["ram"], text=f"{int(round(ram))}%")
            self.canvas.itemconfigure(self._sys_val_ids["gpu"], text=f"{int(round(gpu))}%")
            self.canvas.itemconfigure(self._sys_val_ids["dsk"], text=f"{int(round(dsk))}%")
            self._redraw_sparklines()
        except Exception:
            pass
        self.root.after(1500, self._tick_clock_and_metrics)

    def _poll_gpu_bg(self) -> None:
        has_nvidia = True
        while not self._closing:
            if has_nvidia:
                try:
                    out = subprocess.check_output(
                        ["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
                        stderr=subprocess.DEVNULL,
                        creationflags=0x08000000 if sys.platform == "win32" else 0,
                        timeout=2,
                    ).decode("utf-8").strip()
                    self._gpu_pct_cache = max(0.0, min(100.0, float(out.splitlines()[0].strip())))
                except Exception:
                    has_nvidia = False
            if not has_nvidia:
                self._gpu_pct_cache = max(4.0, min(95.0, psutil.cpu_percent(interval=None) * 0.55 + random.uniform(2, 6)))
            time.sleep(2.5)

    def _tick_animations(self) -> None:
        if self._closing:
            return
        self._anim_tick += 1

        # 1) Yumuşak Crossfade geçişi
        if self._crossfade_frames:
            if self._crossfade_idx < len(self._crossfade_frames):
                self.canvas.itemconfigure(self._bg_item_id, image=self._crossfade_frames[self._crossfade_idx])
                self._crossfade_idx += 1
            else:
                self._current_pose = self._target_pose
                self.canvas.itemconfigure(self._bg_item_id, image=self._pose_photos[self._current_pose])
                self._crossfade_frames = []

        # 2) Duruma göre otomatik ifade seçimi
        if time.time() >= self._manual_pose_until:
            if self._state == "SPEAKING":
                self._set_avatar_pose("speaking")
            elif self._state == "THINKING":
                self._set_avatar_pose("thinking")
            else:
                self._set_avatar_pose("idle")

        # Gerçek ses seviyesini yumuşat (smooth interpolation)
        base_level = 0.72 if self._state == "SPEAKING" else (0.38 if self._state == "THINKING" else 0.14)
        target_rms = max(self._live_audio_rms, base_level * (0.65 + 0.35 * math.sin(self._anim_tick * 0.14)))
        if self._state in ("MUTED", "ERROR"):
            target_rms = 0.03
        self._smooth_rms += (target_rms - self._smooth_rms) * 0.24

        # 3) Dönen Çift Altın Hologram Halkası + Yumuşak Parçacıklar
        self.canvas.delete("fx_holo")
        self.canvas.delete("fx_particle")
        if self._active_tab == "Ana Sayfa" and self._cfg.get("particles", True):
            self._holo_angle = (self._holo_angle + (2.6 if self._state == "SPEAKING" else 1.1)) % 360.0
            acx, acy = self.center_aura
            r1 = 165 + self._smooth_rms * 24
            r2 = 205 + self._smooth_rms * 32
            for start_off in (0, 120, 240):
                self.canvas.create_arc(
                    acx - r1, acy - r1, acx + r1, acy + r1,
                    start=(self._holo_angle + start_off) % 360, extent=58,
                    style="arc", outline="#7A5618", width=1.4, tags=("fx_holo",),
                )
            for start_off in (40, 220):
                self.canvas.create_arc(
                    acx - r2, acy - r2, acx + r2, acy + r2,
                    start=(-self._holo_angle * 0.75 + start_off) % 360, extent=75,
                    style="arc", outline="#4A3612", width=1.2, tags=("fx_holo",),
                )

            cx1 = self.box_sidebar[2] + 20
            cx2 = self.box_weather[0] - 20
            spd = 1.0 + self._smooth_rms * 1.6
            for p in self._particles:
                p["y"] -= p["vy"] * spd
                p["x"] += p["vx"] + math.sin(self._anim_tick * 0.045 + p["phase"]) * 0.35
                if p["y"] < 36:
                    p["y"] = self.box_bubble[1] - 8
                    p["x"] = random.uniform(cx1, cx2)
                if cx1 <= p["x"] <= cx2:
                    tw = 0.65 + 0.35 * math.sin(self._anim_tick * p["twinkle"] + p["phase"])
                    r = p["r"] * tw
                    col = C_GOLD_BRT if tw > 0.82 else C_GOLD
                    self.canvas.create_oval(p["x"] - r, p["y"] - r, p["x"] + r, p["y"] + r, fill=col, outline="", tags=("fx_particle",))
            self.canvas.tag_raise("fx_holo", "bg")
            self.canvas.tag_raise("fx_particle", "fx_holo")

        # 4) Alt Dock: 14-Bar Altın Ekolayzır + Akıcı Dalga + Enerji Küresi
        self.canvas.delete("wave")
        wx1, wy1, wx2, wy2 = self._wave_box
        cy = (wy1 + wy2) / 2.0
        ox, oy = self._orb_center

        col = C_RED if self.muted else (C_PURPLE if self._state == "THINKING" else (C_GOLD_BRT if self._state == "SPEAKING" else C_GOLD))
        self._wave_phase += 0.16 + self._smooth_rms * 0.25

        # 14 canlı ekolayzır çubuğu (sol taraf)
        bar_area_w = max(80, (ox - 34) - wx1)
        n_bars = len(self._eq_bars)
        bar_step = bar_area_w / n_bars
        for i in range(n_bars):
            env = math.sin((i + 0.5) / n_bars * math.pi)
            target_h = (0.12 + 0.88 * self._smooth_rms * (0.55 + 0.45 * math.sin(self._wave_phase * 1.4 + i * 0.75))) * env
            self._eq_bars[i] += (target_h - self._eq_bars[i]) * 0.32
            bh = max(2.0, self._eq_bars[i] * 22.0)
            bx = wx1 + i * bar_step + bar_step * 0.5
            self.canvas.create_line(bx, cy - bh, bx, cy + bh, fill=col, width=3, capstyle="round", tags=("wave",))

        # Enerji küresi (pulse)
        pulse = 1.0 + 0.16 * self._smooth_rms + 0.06 * math.sin(self._wave_phase)
        r_out, r_in = 22 * pulse, 13 * pulse
        self.canvas.create_oval(ox - r_out, oy - r_out, ox + r_out, oy + r_out, outline="#6B4A14", width=1.4, tags=("wave",))
        self.canvas.create_oval(ox - r_in, oy - r_in, ox + r_in, oy + r_in, fill="#1E170C", outline=col, width=2.2, tags=("wave",))

        # Mikrofon nabız halkası
        mic_col = C_RED if self.muted else (C_GREEN if self._state == "SPEAKING" else C_GOLD_BRT)
        self.canvas.itemconfigure(self._mic_ring, outline=mic_col)
        mx, my = self._mic_center
        mr = 31 + self._smooth_rms * 5.0
        self.canvas.coords(self._mic_outer, mx - mr, my - mr, mx + mr, my + mr)

        self.root.after(26, self._tick_animations)

    # ── Callback API ─────────────────────────────────────────────────────────
    def _safe_ui(self, fn: Callable[[], None]) -> None:
        if self._closing:
            return
        try:
            self.root.after(0, fn)
        except Exception:
            pass

    def set_state(self, state: str) -> None:
        self._state = str(state or "LISTENING").upper()

    def set_audio_level(self, level: float) -> None:
        self._live_audio_rms = max(0.0, min(1.0, float(level)))

    def write_log(self, message: str) -> None:
        text = str(message or "").strip()
        if not text:
            return
        if text.startswith("Sen:") or text.startswith("Siz:"):
            sender, body = "Sen", text.split(":", 1)[1].strip()
        elif text.startswith("VERA:") or text.startswith("Vera:"):
            sender, body = "Vera", text.split(":", 1)[1].strip()
            self.set_bubble(body)
        elif text.startswith("ERR:"):
            sender, body = "ERR", text[4:].strip()
        elif text.startswith("SYS:"):
            sender, body = "SYS", text[4:].strip()
        else:
            sender, body = "Vera", text
            self.set_bubble(body)

        self._chat_history.append((sender, body))
        if len(self._chat_history) > 120:
            self._chat_history = self._chat_history[-120:]
        self._safe_ui(lambda: self._append_chat_widget(sender, body))

    def _on_close(self) -> None:
        self._closing = True
        try:
            self.engine.stop()
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass
