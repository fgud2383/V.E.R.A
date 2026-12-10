"""
V.O.R.I.O.N SOHBET — Obsidian & Gold Cyber-Anime Companion HUD
Sohbet/muhabbet odaklı, kadın sesli (Aoede/Kore/Leda), çoklu durum
animasyonlu (Idle / Speaking / Thinking) ve yüksek DPI netliğinde ayrı
VORION masaüstü uygulaması.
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

# Windows'ta yüksek DPI keskinliği (bulanıklığı tamamen kaldırır)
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

CHAT_DIR = Path(__file__).resolve().parent
if str(CHAT_DIR) not in sys.path:
    sys.path.insert(0, str(CHAT_DIR))

from vorion_bridge import attach_vorion_core
PROJECT_ROOT = attach_vorion_core() or CHAT_DIR.parent

try:
    from app_config import get_app_config_value, has_gemini_api_key
except Exception:
    def get_app_config_value(key: str, default: Any = None) -> Any:
        return default
    def has_gemini_api_key() -> bool:
        return False

try:
    from actions.open_app import open_app as _vorion_open_app
except Exception:
    _vorion_open_app = None

# ── Sabitler ve V.E.R.A (Vorion Robotics) Obsidian & Gold Renk Paleti ────────
SYSTEM_NAME  = "V.E.R.A"
SUBTITLE     = "Vorion Yoldaş Asistan"
ASSETS_DIR   = CHAT_DIR / "assets"
CONFIG_FILE  = CHAT_DIR / "chat_ui_config.json"
LOGO_PNG     = ASSETS_DIR / "vorion_chat_logo.png"
LOGO_ICO     = ASSETS_DIR / "vorion_chat_logo.ico"

POSE_FILES = {
    "idle":     ASSETS_DIR / "avatar_idle.jpg",
    "speaking": ASSETS_DIR / "avatar_speaking.jpg",
    "thinking": ASSETS_DIR / "avatar_thinking.jpg",
}

FEMALE_VOICES = [
    ("Aoede",  "Aoede (Sıcak & Doğal Kadın Sesi)"),
    ("Kore",   "Kore (Net & Enerjik Kadın Sesi)"),
    ("Leda",   "Leda (Yumuşak & Samimi Kadın Sesi)"),
    ("Zephyr", "Zephyr (Canlı & Modern Kadın Sesi)"),
]

C_BG        = "#080A0F"
C_PANEL     = "#10131C"
C_CARD      = "#151924"
C_GOLD      = "#F5A623"   # Ana V.O.R.I.O.N Amber-Altın
C_GOLD_BRT  = "#FFD166"   # Parlak Altın
C_GOLD_DIM  = "#6B4A14"
C_GOLD_LINE = "#3B2D16"
C_TEXT      = "#F7F3EB"
C_SUBTEXT   = "#B8A98E"
C_MUTED_TXT = "#756A58"
C_GREEN     = "#22C55E"
C_PURPLE    = "#A855F7"
C_CYAN      = "#38BDF8"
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


class _DummySound:
    def __init__(self) -> None:
        self.enabled = True

    def set_enabled(self, flag: bool) -> None:
        self.enabled = bool(flag)

    def play(self, *_args: Any, **_kwargs: Any) -> None:
        pass


def _load_cfg() -> dict[str, Any]:
    if CONFIG_FILE.exists():
        try:
            return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "city": get_app_config_value("weather_city", "İstanbul") or "İstanbul",
        "voice": "Aoede",
        "particles": True,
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
    border_rgba: tuple[int, int, int, int] = (245, 166, 35, 118),
    top_highlight: bool = True,
) -> None:
    """Obsidian & Gold gerçek buzlu cam panel çizer."""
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


class VorionChatUI:
    """
    VORION Sohbet — Obsidian & Gold Cyber-Anime HUD.
    main.py (VorionLive) ile %100 uyumlu ayrı sohbet & arkadaşlık uygulaması.
    """

    def __init__(self, preview_mode: bool = False) -> None:
        self.preview_mode = preview_mode
        self._cfg = _load_cfg()

        # main.py uyumluluk özellikleri & callback'leri
        self._vorion_state: str = "LISTENING"
        self.muted: bool = False
        self._sfx_on: bool = True
        self.sound = _DummySound()
        self._webcam_active: bool = False
        self._closing: bool = False

        self.on_text_command: Callable[[str], None] | None = None
        self.on_speak_vorion: Callable[[str], None] | None = None
        self.on_pause_toggle: Callable[[bool], None] | None = None
        self.on_effects_state_change: Callable[..., None] | None = None
        self.on_webcam_toggle: Callable[[bool], None] | None = None
        self.on_timer_finished: Callable[..., None] | None = None
        self.on_mascot_reading_toggle: Callable[[bool], None] | None = None
        self.on_mascot_visibility_toggle: Callable[[bool], None] | None = None
        self.on_focus_mode_toggle: Callable[[bool], None] | None = None
        self.on_log_mirror: Callable[[str], None] | None = None
        self.on_remote_toggle: Callable[[bool], None] | None = None
        self.on_remote_save_account: Callable[..., Any] | None = None
        self.on_remote_forgot_password: Callable[..., Any] | None = None
        self.on_remote_reset_password: Callable[..., Any] | None = None
        self.on_remote_change_password: Callable[..., Any] | None = None
        self.on_generate_pair_qr: Callable[..., Any] | None = None
        self.on_emergency_rotate: Callable[..., Any] | None = None
        self.on_create_qr_pairing: Callable[..., Any] | None = None
        self.on_get_health_report: Callable[..., Any] | None = None
        self.on_export_backup: Callable[..., Any] | None = None
        self.on_import_backup: Callable[..., Any] | None = None
        self.on_palette_command: Callable[..., Any] | None = None
        self.on_shutdown: Callable[[], None] | None = None

        self._api_key_ready = threading.Event()
        if has_gemini_api_key() or preview_mode:
            self._api_key_ready.set()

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

        self._active_tab: str = "Ana Sayfa"
        self._current_pose: str = "idle"
        self._manual_pose_until: float = 0.0
        self._bubble_text: str = "Merhaba! Ben V.E.R.A.\nSenin için buradayım, biraz sohbet edelim mi?"
        self._wave_phase: float = 0.0
        self._wave_amp: float = 0.25
        self._anim_tick: int = 0
        self._particles: list[dict[str, float]] = []

        self._chat_history: list[tuple[str, str]] = [
            ("Sen", "Selam Vera!"),
            ("Vera", "Selam! Seni gördüğüme sevindim, bugün günün nasıl geçiyor?"),
        ]

        # Tkinter pencere — yüksek DPI keskinliği + görev çubuğu görünürlüğü
        self.root = tk.Tk()
        self.root.title("V.E.R.A — Vorion AI Companion")
        self.root.configure(bg=C_BG)

        # Windows görev çubuğu ikonu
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

        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        # DPI farkındalığı aktif olduğundan fiziksel piksele göre şık ölçekle
        self.W = min(1440, max(1180, int(sw * 0.78)))
        self.H = min(880, max(720, int(sh * 0.80)))
        px = max(0, (sw - self.W) // 2)
        py = max(0, (sh - self.H) // 2)
        self.root.geometry(f"{self.W}x{self.H}+{px}+{py}")
        self.root.resizable(False, False)

        # Çerçevesiz modern pencere + kesin görev çubuğu görünürlüğü
        self.root.overrideredirect(True)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(15, self._enable_taskbar_presence)

        self._drag_x = 0
        self._drag_y = 0

        self.canvas = tk.Canvas(
            self.root,
            width=self.W,
            height=self.H,
            bg=C_BG,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack(fill="both", expand=True)

        self._compute_layout()
        self._init_particles()

        # 3 animasyon pozu için yüksek kaliteli buzlu cam arka planlarını hazırla
        self._pose_photos: dict[str, ImageTk.PhotoImage] = {}
        self._prepare_all_pose_backgrounds()
        self._bg_item_id = self.canvas.create_image(
            0, 0, anchor="nw", image=self._pose_photos["idle"], tags=("bg",)
        )
        self.canvas.tag_lower("bg")

        # UI katmanlarını oluştur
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

        self._overlay_frame: tk.Frame | None = None
        self._overlay_win_id: int | None = None

        for sender, msg in self._chat_history:
            self._append_chat_widget(sender, msg)

        self._start_loops()
        threading.Thread(target=self._fetch_weather_bg, daemon=True).start()
        threading.Thread(target=self._poll_gpu_bg, daemon=True).start()

    @property
    def selected_voice(self) -> str:
        return str(self._cfg.get("voice", "Aoede") or "Aoede")

    # ── Windows Görev Çubuğu Görünürlüğü (Kesin Çözüm) ──────────────────────
    def _enable_taskbar_presence(self) -> None:
        if sys.platform != "win32":
            return
        try:
            self.root.update_idletasks()
            GWL_EXSTYLE      = -20
            WS_EX_APPWINDOW  = 0x00040000
            WS_EX_TOOLWINDOW = 0x00000080
            SWP_NOSIZE       = 0x0001
            SWP_NOMOVE       = 0x0002
            SWP_NOZORDER     = 0x0004
            SWP_FRAMECHANGED = 0x0020

            user32 = ctypes.windll.user32
            hwnd = user32.GetParent(self.root.winfo_id())
            if not hwnd:
                hwnd = self.root.winfo_id()

            # 64-bit Windows için GetWindowLongPtrW / SetWindowLongPtrW
            get_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
            set_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
            style = get_long(hwnd, GWL_EXSTYLE)
            style = (style & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW
            set_long(hwnd, GWL_EXSTYLE, style)
            user32.SetWindowPos(
                hwnd, 0, 0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED,
            )
            self.root.withdraw()
            self.root.after(15, lambda: (self.root.deiconify(), self.root.lift(), self.root.focus_force()))
        except Exception:
            pass

    # ── Geometri Hesaplamaları ───────────────────────────────────────────────
    def _compute_layout(self) -> None:
        W, H = self.W, self.H
        left_w = max(230, int(W * 0.175))
        right_w = max(320, int(W * 0.245))
        margin = 24
        dock_h = 78

        self.box_sidebar = (margin, 94, margin + left_w, 404)
        self.box_system  = (margin, 418, margin + left_w, H - dock_h - 116)
        self.box_clock   = (margin + 6, H - dock_h - 100, margin + left_w, H - dock_h - 14)

        rx1 = W - margin - right_w
        rx2 = W - margin
        self.box_weather = (rx1, 38, rx2, 152)
        self.box_chat    = (rx1, 166, rx2, H - dock_h - 242)
        self.box_quick   = (rx1, H - dock_h - 228, rx2, H - dock_h - 14)

        cx1 = margin + left_w + 34
        cx2 = rx1 - 34
        self.box_bubble  = (cx1 + 12, H - dock_h - 120, cx2 - 12, H - dock_h - 20)
        self.box_overlay = (margin + left_w + 20, 80, rx1 - 20, H - dock_h - 20)
        self.box_dock    = (margin, H - dock_h, W - margin, H - 12)

    def _init_particles(self) -> None:
        self._particles = []
        cx1 = self.box_sidebar[2] + 30
        cx2 = self.box_weather[0] - 30
        for _ in range(18):
            self._particles.append({
                "x": random.uniform(cx1, cx2),
                "y": random.uniform(60, self.H - 120),
                "r": random.uniform(1.2, 2.8),
                "vy": random.uniform(0.35, 1.05),
                "vx": random.uniform(-0.22, 0.22),
                "phase": random.uniform(0, math.tau),
            })

    # ── 3 Poz İçin Gerçek Buzlu Cam Kompoziti ────────────────────────────────
    def _compose_bg_for_image(self, path: Path) -> ImageTk.PhotoImage:
        W, H = self.W, self.H
        if path.exists():
            src = Image.open(path).convert("RGBA")
            bg = ImageOps.fit(src, (W, H), method=Image.Resampling.LANCZOS, centering=(0.5, 0.36))
            # Yüksek netlik ve keskinlik artışı
            bg = ImageEnhance.Sharpness(bg).enhance(1.18)
            bg = ImageEnhance.Contrast(bg).enhance(1.04)
        else:
            bg = Image.new("RGBA", (W, H), (8, 10, 15, 255))

        # Yan kenarlarda yumuşak obsidian vinyet
        vignette = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        vd = ImageDraw.Draw(vignette)
        lw = self.box_sidebar[2] + 40
        rw = W - self.box_weather[0] + 40
        for x in range(lw):
            a = int(155 * (1.0 - x / max(1, lw)))
            vd.line([(x, 0), (x, H)], fill=(6, 7, 11, a))
        for x in range(rw):
            a = int(165 * (1.0 - x / max(1, rw)))
            vd.line([(W - 1 - x, 0), (W - 1 - x, H)], fill=(6, 7, 11, a))
        for y in range(135):
            a = int(205 * (1.0 - y / 135.0))
            vd.line([(0, H - 1 - y), (W, H - 1 - y)], fill=(6, 7, 11, a))
        bg = Image.alpha_composite(bg, vignette)

        # Obsidian & Gold buzlu cam kartlar
        _draw_gold_glass_panel(bg, self.box_sidebar, radius=14, blur=14, tint=(13, 14, 20, 170))
        _draw_gold_glass_panel(bg, self.box_system,  radius=14, blur=14, tint=(13, 14, 20, 178))
        _draw_gold_glass_panel(bg, self.box_weather, radius=14, blur=14, tint=(13, 14, 20, 176))
        _draw_gold_glass_panel(bg, self.box_chat,    radius=14, blur=14, tint=(13, 14, 20, 184))
        _draw_gold_glass_panel(bg, self.box_quick,   radius=14, blur=14, tint=(13, 14, 20, 178))
        _draw_gold_glass_panel(bg, self.box_bubble,  radius=14, blur=12, tint=(12, 13, 19, 175), border_rgba=(245, 166, 35, 145))

        # Alt dock üst çizgisi & dış altın pencere çerçevesi
        chrome_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        cd = ImageDraw.Draw(chrome_layer)
        dy = self.box_dock[1] - 4
        cd.line([(20, dy), (W - 20, dy)], fill=(245, 166, 35, 85), width=1)
        cd.rounded_rectangle([1, 1, W - 2, H - 2], radius=14, outline=(245, 166, 35, 110), width=2)
        bg = Image.alpha_composite(bg, chrome_layer)

        return ImageTk.PhotoImage(bg)

    def _prepare_all_pose_backgrounds(self) -> None:
        fallback = POSE_FILES["idle"]
        for pose_key, p in POSE_FILES.items():
            use_path = p if p.exists() else fallback
            self._pose_photos[pose_key] = self._compose_bg_for_image(use_path)

    def _set_avatar_pose(self, pose: str, manual_secs: float = 0.0) -> None:
        if pose not in self._pose_photos:
            return
        if manual_secs > 0:
            self._manual_pose_until = time.time() + manual_secs
        if pose != self._current_pose:
            self._current_pose = pose
            self.canvas.itemconfigure(self._bg_item_id, image=self._pose_photos[pose])

    # ── Pencere Başlık Kontrolleri & Sürükleme ───────────────────────────────
    def _build_chrome(self) -> None:
        drag_bar = self.canvas.create_rectangle(0, 0, self.W - 96, 36, fill="", outline="", tags=("drag",))
        self.canvas.tag_bind(drag_bar, "<ButtonPress-1>", self._start_drag)
        self.canvas.tag_bind(drag_bar, "<B1-Motion>", self._do_drag)

        min_btn = self.canvas.create_text(
            self.W - 58, 18, text="—", fill=C_SUBTEXT, font=("Segoe UI", 11, "bold")
        )
        cls_btn = self.canvas.create_text(
            self.W - 24, 18, text="✕", fill=C_SUBTEXT, font=("Segoe UI", 12)
        )
        self.canvas.tag_bind(min_btn, "<Button-1>", lambda _e: self._minimize())
        self.canvas.tag_bind(min_btn, "<Enter>", lambda _e: self.canvas.itemconfigure(min_btn, fill=C_GOLD_BRT))
        self.canvas.tag_bind(min_btn, "<Leave>", lambda _e: self.canvas.itemconfigure(min_btn, fill=C_SUBTEXT))

        self.canvas.tag_bind(cls_btn, "<Button-1>", lambda _e: self._on_close())
        self.canvas.tag_bind(cls_btn, "<Enter>", lambda _e: self.canvas.itemconfigure(cls_btn, fill=C_RED))
        self.canvas.tag_bind(cls_btn, "<Leave>", lambda _e: self.canvas.itemconfigure(cls_btn, fill=C_SUBTEXT))

    def _start_drag(self, event: tk.Event) -> None:
        self._drag_x = event.x
        self._drag_y = event.y

    def _do_drag(self, event: tk.Event) -> None:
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

    # ── Sol Üst Yeni Altın-Siyah Logo + Marka Başlığı ────────────────────────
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

        # Altın neon başlık
        self.canvas.create_text(
            tx + 1, 35, anchor="w", text=SYSTEM_NAME,
            fill="#B45309", font=("Segoe UI Semibold", 20, "bold"),
        )
        self.canvas.create_text(
            tx, 34, anchor="w", text=SYSTEM_NAME,
            fill=C_GOLD_BRT, font=("Segoe UI Semibold", 20, "bold"),
        )
        self.canvas.create_line(tx, 52, tx + 150, 52, fill=C_GOLD, width=2)
        self.canvas.create_text(
            tx + 1, 65, anchor="w", text=SUBTITLE,
            fill=C_SUBTEXT, font=("Segoe UI", 9),
        )

    # ── Sol Menü (Navigation) ────────────────────────────────────────────────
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

            rect_id = self._create_round_rect(
                x1 + 8, ry1, x2 - 8, ry2, r=9,
                fill="", outline="", tags=(tag,)
            )
            icon_id = self.canvas.create_text(
                x1 + 28, (ry1 + ry2) // 2, text=icon,
                fill=C_SUBTEXT, font=("Segoe UI Symbol", 12), tags=(tag,)
            )
            text_id = self.canvas.create_text(
                x1 + 52, (ry1 + ry2) // 2, anchor="w", text=label,
                fill=C_TEXT, font=("Segoe UI", 10), tags=(tag,)
            )
            self._nav_widgets[label] = (rect_id, icon_id, text_id)

            self.canvas.tag_bind(tag, "<Button-1>", lambda _e, lbl=label: self._select_tab(lbl))
            self.canvas.tag_bind(tag, "<Enter>", lambda _e, lbl=label: self._hover_nav(lbl, True))
            self.canvas.tag_bind(tag, "<Leave>", lambda _e, lbl=label: self._hover_nav(lbl, False))

        self._refresh_nav_styles()

    def _create_round_rect(
        self, x1: float, y1: float, x2: float, y2: float, r: float = 10, **kwargs: Any
    ) -> int:
        pts = [
            x1 + r, y1, x2 - r, y1,
            x2, y1, x2, y1 + r,
            x2, y2 - r, x2, y2,
            x2 - r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r,
            x1, y1 + r, x1, y1,
        ]
        return self.canvas.create_polygon(pts, smooth=True, **kwargs)

    def _refresh_nav_styles(self) -> None:
        for label, (rect_id, icon_id, text_id) in self._nav_widgets.items():
            active = (label == self._active_tab)
            if active:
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

    # ── Sistem Bilgileri + Canlı Sparkline Grafikleri ────────────────────────
    def _build_system_card(self) -> None:
        x1, y1, x2, y2 = self.box_system
        self.canvas.create_text(
            x1 + 14, y1 + 18, anchor="w", text="SİSTEM BİLGİLERİ",
            fill=C_GOLD_BRT, font=("Segoe UI Semibold", 9),
        )
        self.canvas.create_line(x1 + 12, y1 + 31, x2 - 12, y1 + 31, fill=C_GOLD_LINE, width=1)

        metrics = [
            ("CPU",  C_GOLD_BRT, "cpu"),
            ("RAM",  C_PURPLE,   "ram"),
            ("GPU",  C_GREEN,    "gpu"),
            ("DISK", "#FF7A00",  "dsk"),
        ]
        avail_h = (y2 - y1) - 42
        row_h = max(36, avail_h // 4)
        self._sys_val_ids: dict[str, int] = {}
        self._sys_spark_boxes: dict[str, tuple[int, int, int, int, str]] = {}

        for idx, (name, color, key) in enumerate(metrics):
            cy = y1 + 52 + idx * row_h
            self.canvas.create_text(
                x1 + 14, cy, anchor="w", text=name,
                fill="#E0D3BC", font=("Segoe UI", 9, "bold"),
            )
            val_id = self.canvas.create_text(
                x1 + 80, cy, anchor="e", text="0%",
                fill=C_TEXT, font=("Segoe UI Semibold", 10),
            )
            self._sys_val_ids[key] = val_id
            sx1, sy1, sx2, sy2 = x1 + 94, cy - 13, x2 - 14, cy + 13
            self.canvas.create_line(sx1, sy2, sx2, sy2, fill="#2A2419", width=1)
            self._sys_spark_boxes[key] = (sx1, sy1, sx2, sy2, color)

    def _redraw_sparklines(self) -> None:
        self.canvas.delete("spark")
        series = {
            "cpu": list(self._hist_cpu),
            "ram": list(self._hist_ram),
            "gpu": list(self._hist_gpu),
            "dsk": list(self._hist_dsk),
        }
        for key, vals in series.items():
            sx1, sy1, sx2, sy2, color = self._sys_spark_boxes[key]
            n = len(vals)
            if n < 2:
                continue
            pts: list[float] = []
            step = (sx2 - sx1) / (n - 1)
            for i, v in enumerate(vals):
                clamped = max(2.0, min(100.0, float(v)))
                pts.extend([sx1 + i * step, sy2 - (clamped / 100.0) * (sy2 - sy1)])
            self.canvas.create_line(pts, fill=color, width=1.8, smooth=True, tags=("spark",))
            lx, ly = pts[-2], pts[-1]
            self.canvas.create_oval(lx - 2.2, ly - 2.2, lx + 2.2, ly + 2.2, fill=color, outline="", tags=("spark",))

    # ── Sol Alt Saat & Tarih ─────────────────────────────────────────────────
    def _build_clock(self) -> None:
        x1, y1, _, _ = self.box_clock
        self._clock_time_id = self.canvas.create_text(
            x1 + 2, y1 + 24, anchor="w", text="22:30",
            fill=C_TEXT, font=("Segoe UI Light", 34),
        )
        self._clock_date_id = self.canvas.create_text(
            x1 + 4, y1 + 60, anchor="w", text="",
            fill=C_SUBTEXT, font=("Segoe UI", 9),
        )

    # ── Orta Konuşma Balonu + Canlı Animasyon / Poz Butonları ────────────────
    def _build_speech_bubble(self) -> None:
        x1, y1, x2, y2 = self.box_bubble
        self._bubble_text_id = self.canvas.create_text(
            x1 + 22, y1 + 36, anchor="w",
            text=self._bubble_text,
            fill=C_TEXT,
            font=("Segoe UI", 11),
            width=(x2 - x1) - 48,
        )

        # Mini etkileşimli animasyon / ifade geçiş butonları (balon alt satır)
        moods = [
            ("👋 Selamla", "idle",     "Merhaba! Seninle konuşmak her zaman harika."),
            ("✨ Konuş",   "speaking", "Harikayım! Bugün neler konuşalım?"),
            ("💭 Düşün",   "thinking", "Hmm, bunu birlikte düşünelim..."),
        ]
        bx = x1 + 20
        by = y2 - 20
        for idx, (lbl, pose, line) in enumerate(moods):
            tag = f"mood_{idx}"
            pill = self._create_round_rect(
                bx, by - 11, bx + 84, by + 11, r=8,
                fill="#1D170E", outline="#5A4219", width=1, tags=(tag,)
            )
            self.canvas.create_text(
                bx + 42, by, text=lbl, fill=C_GOLD_BRT, font=("Segoe UI", 8), tags=(tag,)
            )
            self.canvas.tag_bind(
                tag, "<Button-1>",
                lambda _e, p=pose, t=line: (self._set_avatar_pose(p, manual_secs=8.0), self.set_bubble(t))
            )
            self.canvas.tag_bind(tag, "<Enter>", lambda _e, r=pill: self.canvas.itemconfigure(r, fill="#2E2212", outline=C_GOLD))
            self.canvas.tag_bind(tag, "<Leave>", lambda _e, r=pill: self.canvas.itemconfigure(r, fill="#1D170E", outline="#5A4219"))
            bx += 92

        heart = self.canvas.create_text(
            x2 - 22, by, text="💛", fill=C_GOLD_BRT, font=("Segoe UI Emoji", 11), tags=("heart",)
        )
        self.canvas.tag_bind(heart, "<Button-1>", lambda _e: self._on_heart_click())

    def _on_heart_click(self) -> None:
        self._set_avatar_pose("speaking", manual_secs=6.0)
        greetings = [
            "Senin için buradayım! Biraz sohbet edelim mi?",
            "Keyfin yerinde mi? Bana her şeyi anlatabilirsin!",
            "Müzik açmamı, sohbet etmemi ya da bir şey araştırmamı ister misin?",
        ]
        self.set_bubble(random.choice(greetings))

    def set_bubble(self, text: str) -> None:
        self._bubble_text = text.strip()[:165]
        self._safe_ui(lambda: self.canvas.itemconfigure(self._bubble_text_id, text=self._bubble_text))

    # ── Sağ Üst Hava Durumu Kartı ────────────────────────────────────────────
    def _build_weather_card(self) -> None:
        x1, y1, x2, y2 = self.box_weather
        self._weather_icon_center = (x1 + 50, (y1 + y2) // 2)
        self._draw_weather_icon(self._weather["icon"])

        tx = x1 + 102
        self._w_city_id = self.canvas.create_text(
            tx, y1 + 22, anchor="w", text=self._weather["city"],
            fill="#E8DAC0", font=("Segoe UI", 10),
        )
        self._w_temp_id = self.canvas.create_text(
            tx, y1 + 54, anchor="w", text=self._weather["temp"],
            fill=C_GOLD_BRT, font=("Segoe UI Light", 26),
        )
        self._w_desc_id = self.canvas.create_text(
            tx, y1 + 82, anchor="w", text=self._weather["desc"],
            fill=C_TEXT, font=("Segoe UI", 9),
        )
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
                self.canvas.create_line(
                    cx + math.cos(rad) * 19, cy + math.sin(rad) * 19,
                    cx + math.cos(rad) * 25, cy + math.sin(rad) * 25,
                    fill=C_GOLD, width=2, tags=("w_icon",),
                )
        else:
            self.canvas.create_oval(cx - 22, cy - 10, cx - 2, cy + 8, outline=C_GOLD_BRT, width=2, tags=("w_icon",))
            self.canvas.create_oval(cx - 12, cy - 20, cx + 14, cy + 6, outline=C_GOLD_BRT, width=2, tags=("w_icon",))
            self.canvas.create_oval(cx + 4, cy - 10, cx + 22, cy + 8, outline=C_GOLD_BRT, width=2, tags=("w_icon",))
            self.canvas.create_line(cx - 14, cy + 8, cx + 14, cy + 8, fill=C_GOLD_BRT, width=2, tags=("w_icon",))
            if kind in ("rain", "storm"):
                for dx in (-10, 0, 10):
                    self.canvas.create_line(
                        cx + dx, cy + 13, cx + dx - 3, cy + 21,
                        fill=C_GOLD, width=2, tags=("w_icon",),
                    )

    def _fetch_weather_bg(self) -> None:
        city = str(self._cfg.get("city", "İstanbul") or "İstanbul").strip()
        try:
            geo = requests.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": city, "count": 1, "language": "tr", "format": "json"},
                timeout=8,
            )
            geo.raise_for_status()
            results = geo.json().get("results") or []
            if not results:
                return
            lat, lon = results[0]["latitude"], results[0]["longitude"]
            city_name = results[0].get("name") or city

            fc = requests.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code",
                    "timezone": "auto",
                },
                timeout=8,
            )
            fc.raise_for_status()
            cur = fc.json().get("current") or {}
            temp = round(float(cur.get("temperature_2m", 17)))
            hum = round(float(cur.get("relative_humidity_2m", 60)))
            wind = round(float(cur.get("wind_speed_10m", 10)))
            code = int(cur.get("weather_code", 0))
            desc, icon = WMO_TR.get(code, ("Parçalı Bulutlu", "partly"))

            self._weather = {
                "city": city_name,
                "temp": f"{temp}°",
                "desc": desc,
                "humidity": f"{hum}%",
                "wind": f"{wind} km/s",
                "icon": icon,
            }
            def _apply() -> None:
                self.canvas.itemconfigure(self._w_city_id, text=self._weather["city"])
                self.canvas.itemconfigure(self._w_temp_id, text=self._weather["temp"])
                self.canvas.itemconfigure(self._w_desc_id, text=self._weather["desc"])
                self.canvas.itemconfigure(
                    self._w_meta_id,
                    text=f"Nem: {self._weather['humidity']}  |  Rüzgar: {self._weather['wind']}",
                )
                self._draw_weather_icon(self._weather["icon"])
            self._safe_ui(_apply)
        except Exception:
            pass

    # ── Sağ Orta Sohbet Kartı (VORION SOHBET) ────────────────────────────────
    def _build_chat_card(self) -> None:
        x1, y1, x2, y2 = self.box_chat
        self.canvas.create_text(
            x1 + 14, y1 + 18, anchor="w", text="V.E.R.A SOHBET",
            fill=C_GOLD_BRT, font=("Segoe UI Semibold", 9),
        )
        b_clr = self.canvas.create_text(x2 - 20, y1 + 18, text="↺", fill=C_SUBTEXT, font=("Segoe UI", 10))
        b_exp = self.canvas.create_text(x2 - 42, y1 + 18, text="▢", fill=C_SUBTEXT, font=("Segoe UI", 9))
        b_cfg = self.canvas.create_text(x2 - 64, y1 + 18, text="⚙", fill=C_SUBTEXT, font=("Segoe UI", 10))

        self.canvas.tag_bind(b_clr, "<Button-1>", lambda _e: self._clear_chat())
        self.canvas.tag_bind(b_exp, "<Button-1>", lambda _e: self._select_tab("Sohbet"))
        self.canvas.tag_bind(b_cfg, "<Button-1>", lambda _e: self._select_tab("Ayarlar"))
        self.canvas.create_line(x1 + 12, y1 + 31, x2 - 12, y1 + 31, fill=C_GOLD_LINE, width=1)

        chat_w = (x2 - x1) - 22
        chat_h = (y2 - y1) - 82
        self._chat_text = tk.Text(
            self.root,
            bg="#0F1118",
            fg=C_TEXT,
            insertbackground=C_GOLD,
            relief="flat",
            bd=0,
            highlightthickness=0,
            wrap="word",
            font=("Segoe UI", 9),
            padx=6,
            pady=4,
            cursor="arrow",
            state="disabled",
        )
        self._chat_text.tag_configure("user_lbl", foreground=C_GOLD_BRT, font=("Segoe UI Semibold", 9))
        self._chat_text.tag_configure("bot_lbl", foreground=C_GOLD, font=("Segoe UI Semibold", 9))
        self._chat_text.tag_configure("sys_lbl", foreground="#7C7366", font=("Segoe UI", 8))
        self._chat_text.tag_configure("err_lbl", foreground=C_RED, font=("Segoe UI Semibold", 9))
        self._chat_text.tag_configure("body", foreground=C_TEXT, font=("Segoe UI", 9))

        self.canvas.create_window(x1 + 11, y1 + 36, anchor="nw", width=chat_w, height=chat_h, window=self._chat_text)

        iy1 = y2 - 38
        iy2 = y2 - 10
        self._create_round_rect(x1 + 12, iy1, x2 - 12, iy2, r=8, fill="#0B0D13", outline="#5C441B", width=1)

        self._chat_entry = tk.Entry(
            self.root,
            bg="#0B0D13",
            fg=C_TEXT,
            insertbackground=C_GOLD_BRT,
            relief="flat",
            bd=0,
            highlightthickness=0,
            font=("Segoe UI", 9),
        )
        self._setup_placeholder(self._chat_entry, "Bir şeyler yaz...")
        self._chat_entry.bind("<Return>", lambda _e: self._submit_entry(self._chat_entry, "Bir şeyler yaz..."))
        self.canvas.create_window(
            x1 + 20, iy1 + 4, anchor="nw", width=(x2 - x1) - 66, height=20, window=self._chat_entry
        )

        send_ic = self.canvas.create_text(
            x2 - 26, (iy1 + iy2) // 2, text="➤", fill=C_GOLD_BRT, font=("Segoe UI", 11)
        )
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

    # ── Sağ Alt Hızlı Komutlar ───────────────────────────────────────────────
    def _build_quick_commands(self) -> None:
        x1, y1, x2, y2 = self.box_quick
        self.canvas.create_text(
            x1 + 14, y1 + 16, anchor="w", text="HIZLI KOMUTLAR",
            fill=C_GOLD_BRT, font=("Segoe UI Semibold", 9),
        )
        commands = [
            ("Spotify Aç",   "#1DB954", "♫", lambda: self._quick_open("spotify", "https://open.spotify.com")),
            ("YouTube Aç",   "#FF2E2E", "▶", lambda: webbrowser.open("https://www.youtube.com")),
            ("Discord Aç",   "#5865F2", "◈", lambda: self._quick_open("discord", "https://discord.com/app")),
            ("Netflix Aç",   "#E50914", "N", lambda: webbrowser.open("https://www.netflix.com")),
            ("Hava Durumu",  C_GOLD,    "☁", self._quick_weather),
            ("Not Defteri",  "#94A3B8", "✎", lambda: self._quick_open("notepad", None)),
        ]
        avail_h = (y2 - y1) - 34
        row_h = max(27, avail_h // len(commands))
        start_y = y1 + 28

        for idx, (label, badge_color, sym, action) in enumerate(commands):
            ry1 = start_y + idx * row_h
            ry2 = ry1 + row_h - 4
            cy = (ry1 + ry2) // 2
            tag = f"qcmd_{idx}"

            rect = self._create_round_rect(
                x1 + 12, ry1, x2 - 12, ry2, r=7,
                fill="#14161F", outline="#382C18", width=1, tags=(tag,)
            )
            self.canvas.create_oval(x1 + 20, cy - 8, x1 + 36, cy + 8, fill=badge_color, outline="", tags=(tag,))
            self.canvas.create_text(x1 + 28, cy, text=sym, fill="#FFFFFF", font=("Segoe UI", 8, "bold"), tags=(tag,))
            self.canvas.create_text(x1 + 46, cy, anchor="w", text=label, fill=C_TEXT, font=("Segoe UI", 9), tags=(tag,))
            self.canvas.create_text(x2 - 22, cy, text="›", fill=C_SUBTEXT, font=("Segoe UI", 12), tags=(tag,))

            self.canvas.tag_bind(tag, "<Button-1>", lambda _e, fn=action, lbl=label: self._run_quick(lbl, fn))
            self.canvas.tag_bind(tag, "<Enter>", lambda _e, r=rect: self.canvas.itemconfigure(r, fill="#241D12", outline=C_GOLD))
            self.canvas.tag_bind(tag, "<Leave>", lambda _e, r=rect: self.canvas.itemconfigure(r, fill="#14161F", outline="#382C18"))

    def _run_quick(self, label: str, fn: Callable[[], None]) -> None:
        self.write_log(f"Siz: {label}")
        self._set_avatar_pose("speaking", manual_secs=3.0)
        try:
            fn()
        except Exception as exc:
            self.write_log(f"ERR: {exc}")

    def _quick_open(self, app_name: str, fallback_url: str | None) -> None:
        if _vorion_open_app is not None:
            res = _vorion_open_app(app_name)
            self.write_log(f"VORION: {res}")
            return
        if app_name == "notepad":
            subprocess.Popen(["notepad.exe"])
            self.write_log("VORION: Not Defteri açıldı.")
        elif fallback_url:
            webbrowser.open(fallback_url)
            self.write_log(f"VORION: {app_name.title()} tarayıcıda açıldı.")

    def _quick_weather(self) -> None:
        threading.Thread(target=self._fetch_weather_bg, daemon=True).start()
        w = self._weather
        self.write_log(f"VORION: {w['city']} şu an {w['temp']}, {w['desc']} (Nem: {w['humidity']}, Rüzgar: {w['wind']}).")

    # ── Alt Dock Bar (Altın Mikrofon + İkonlar + Komut + Ses Dalgası) ────────
    def _build_bottom_dock(self) -> None:
        x1, y1, x2, y2 = self.box_dock
        cy = (y1 + y2) // 2

        mx = x1 + 34
        self._mic_center = (mx, cy)
        self._mic_outer = self.canvas.create_oval(
            mx - 31, cy - 31, mx + 31, cy + 31,
            fill="#14110B", outline="#6E4D14", width=1.5, tags=("mic_btn",)
        )
        self._mic_ring = self.canvas.create_oval(
            mx - 26, cy - 26, mx + 26, cy + 26,
            fill="#1F180D", outline=C_GOLD_BRT, width=2.2, tags=("mic_btn",)
        )
        self.canvas.create_oval(mx - 5, cy - 12, mx + 5, cy + 2, fill=C_GOLD_BRT, outline="", tags=("mic_btn",))
        self.canvas.create_arc(mx - 9, cy - 8, mx + 9, cy + 7, start=200, extent=140, style="arc", outline=C_GOLD_BRT, width=2, tags=("mic_btn",))
        self.canvas.create_line(mx, cy + 7, mx, cy + 13, fill=C_GOLD_BRT, width=2, tags=("mic_btn",))
        self.canvas.create_line(mx - 6, cy + 13, mx + 6, cy + 13, fill=C_GOLD_BRT, width=2, tags=("mic_btn",))
        self.canvas.tag_bind("mic_btn", "<Button-1>", lambda _e: self._toggle_mic())

        dock_icons = [
            ("⊞", lambda: self._select_tab("Uygulamalar")),
            ("🌐", lambda: webbrowser.open("https://www.google.com")),
            ("♫", lambda: self._quick_open("spotify", "https://open.spotify.com")),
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
        cmd_x2 = x2 - 240
        self._create_round_rect(
            cmd_x1, cy - 20, cmd_x2, cy + 20, r=10,
            fill="#0D0F16", outline="#63481A", width=1.2
        )
        self._cmd_entry = tk.Entry(
            self.root,
            bg="#0D0F16",
            fg=C_TEXT,
            insertbackground=C_GOLD_BRT,
            relief="flat",
            bd=0,
            highlightthickness=0,
            font=("Segoe UI", 10),
        )
        self._setup_placeholder(self._cmd_entry, "Komut verin veya sohbet edin...")
        self._cmd_entry.bind("<Return>", lambda _e: self._submit_entry(self._cmd_entry, "Komut verin veya sohbet edin..."))
        self.canvas.create_window(
            cmd_x1 + 14, cy - 12, anchor="nw", width=(cmd_x2 - cmd_x1) - 56, height=24, window=self._cmd_entry
        )
        cmd_send = self.canvas.create_text(
            cmd_x2 - 22, cy, text="➤", fill=C_GOLD_BRT, font=("Segoe UI", 13)
        )
        self.canvas.tag_bind(cmd_send, "<Button-1>", lambda _e: self._submit_entry(self._cmd_entry, "Komut verin veya sohbet edin..."))

        self._wave_box = (cmd_x2 + 24, cy - 26, x2 - 8, cy + 26)
        self._orb_center = ((cmd_x2 + 24 + x2 - 8) // 2 + 12, cy)

    def _toggle_mic(self) -> None:
        self.muted = not self.muted
        if self.muted:
            self.set_state("MUTED")
            self.set_bubble("Mikrofon kapatıldı. Tekrar konuşmak için mikrofon simgesine dokun.")
        else:
            self.set_state("LISTENING")
            self.set_bubble("Dinliyorum! Ne konuşalım?")
        if self.on_pause_toggle:
            try:
                self.on_pause_toggle(self.muted)
            except Exception:
                pass

    def _setup_placeholder(self, entry: tk.Entry, placeholder: str) -> None:
        entry.insert(0, placeholder)
        entry.configure(fg=C_MUTED_TXT)

        def _on_in(_e: tk.Event) -> None:
            if entry.get() == placeholder:
                entry.delete(0, "end")
                entry.configure(fg=C_TEXT)

        def _on_out(_e: tk.Event) -> None:
            if not entry.get().strip():
                entry.insert(0, placeholder)
                entry.configure(fg=C_MUTED_TXT)

        entry.bind("<FocusIn>", _on_in)
        entry.bind("<FocusOut>", _on_out)

    def _submit_entry(self, entry: tk.Entry, placeholder: str) -> None:
        txt = entry.get().strip()
        if not txt or txt == placeholder:
            return
        entry.delete(0, "end")
        self._dispatch_command(txt)

    def _dispatch_command(self, text: str) -> None:
        if self.on_text_command is not None:
            self.set_state("THINKING")
            threading.Thread(target=self.on_text_command, args=(text,), daemon=True).start()
            return

        self.write_log(f"Siz: {text}")
        low = text.lower()
        if "hava" in low:
            self._quick_weather()
        elif "saat" in low:
            self.write_log(f"VORION: Saat şu an {datetime.datetime.now().strftime('%H:%M')}.")
        elif "spotify" in low:
            self._quick_open("spotify", "https://open.spotify.com")
        elif "discord" in low:
            self._quick_open("discord", "https://discord.com/app")
        elif "youtube" in low:
            webbrowser.open("https://www.youtube.com")
            self.write_log("VORION: YouTube açılıyor!")
        else:
            self.write_log("VORION: Önizleme modundayım. Tam sesli sohbet için BASLAT_SOHBET.bat ile başlatabilirsin!")

    # ── İkincil Sekme Overlay Görünümleri ────────────────────────────────────
    def _close_overlay(self) -> None:
        if self._overlay_win_id is not None:
            self.canvas.delete(self._overlay_win_id)
            self._overlay_win_id = None
        if self._overlay_frame is not None:
            self._overlay_frame.destroy()
            self._overlay_frame = None

    def _open_tab_overlay(self, tab: str) -> None:
        x1, y1, x2, y2 = self.box_overlay
        w, h = x2 - x1, y2 - y1
        frame = tk.Frame(
            self.root, bg="#101219",
            highlightbackground=C_GOLD, highlightthickness=1,
        )
        self._overlay_frame = frame
        self._overlay_win_id = self.canvas.create_window(x1, y1, anchor="nw", width=w, height=h, window=frame)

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
        tk.Label(parent, text="Hızlı sohbet ve günlük komutlar (tıkla çalıştır):", bg="#101219", fg=C_SUBTEXT, font=("Segoe UI", 9)).pack(anchor="w", pady=(0, 10))
        cmds = [
            ("💬 Sohbet Başlat", "Nasılsın, bugün biraz sohbet edelim!"),
            ("🌤️ Hava Durumu",   "Bugün hava nasıl?"),
            ("🎵 Spotify Aç",    "Spotify aç"),
            ("◈ Discord Aç",     "Discord aç"),
            ("▶️ YouTube Aç",    "YouTube aç"),
            ("🕒 Saat Kaç?",     "Saat kaç?"),
            ("📝 Not Defteri",   "Not defteri aç"),
            ("😂 Şaka Yap",      "Bana güzel bir fıkra veya espri anlat"),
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
                command=lambda p=prompt: (self._select_tab("Ana Sayfa"), self._dispatch_command(p)),
            ).grid(row=r, column=c, sticky="nsew", padx=6, pady=6)
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

    def _fill_chat_tab(self, parent: tk.Frame) -> None:
        txt = tk.Text(
            parent, bg="#0B0D13", fg=C_TEXT, relief="flat", bd=0,
            wrap="word", font=("Segoe UI", 10), padx=10, pady=8,
        )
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
        cores = psutil.cpu_count(logical=True)
        batt = psutil.sensors_battery()
        batt_txt = f"%{batt.percent:.0f} ({'Şarjda' if batt.power_plugged else 'Pilde'})" if batt else "Masaüstü / Pil Yok"
        rows = [
            ("İşlemci (CPU)", f"%{cpu:.0f}  ({cores} mantıksal çekirdek)"),
            ("Bellek (RAM)",  f"%{vm.percent:.0f}  ({vm.used / (1024**3):.1f} GB / {vm.total / (1024**3):.1f} GB)"),
            ("Grafik (GPU)",  f"%{self._gpu_pct_cache:.0f}"),
            ("Disk Alanı",    f"%{dk.percent:.0f}  ({dk.used / (1024**3):.0f} GB / {dk.total / (1024**3):.0f} GB)"),
            ("Pil Durumu",    batt_txt),
            ("Asistan Sesi",  self.selected_voice),
        ]
        for k, v in rows:
            card = tk.Frame(parent, bg="#171A24", padx=14, pady=10)
            card.pack(fill="x", pady=5)
            tk.Label(card, text=k, bg="#171A24", fg=C_GOLD_BRT, font=("Segoe UI Semibold", 10)).pack(side="left")
            tk.Label(card, text=v, bg="#171A24", fg=C_TEXT, font=("Segoe UI", 10)).pack(side="right")

    def _fill_apps_tab(self, parent: tk.Frame) -> None:
        apps = [
            ("Spotify",        lambda: self._quick_open("spotify", "https://open.spotify.com")),
            ("YouTube",        lambda: webbrowser.open("https://www.youtube.com")),
            ("Discord",        lambda: self._quick_open("discord", "https://discord.com/app")),
            ("Netflix",        lambda: webbrowser.open("https://www.netflix.com")),
            ("Google Chrome",  lambda: self._quick_open("chrome", "https://www.google.com")),
            ("Not Defteri",    lambda: self._quick_open("notepad", None)),
            ("Hesap Makinesi", lambda: subprocess.Popen(["calc.exe"])),
            ("Ana V.O.R.I.O.N (Vori)", self._launch_main_vorion),
        ]
        grid = tk.Frame(parent, bg="#101219")
        grid.pack(fill="both", expand=True)
        for i, (name, fn) in enumerate(apps):
            r, c = divmod(i, 2)
            bg = "#2A2010" if "V.O.R.I.O.N" in name else "#171A24"
            fg = C_GOLD_BRT if "V.O.R.I.O.N" in name else C_TEXT
            tk.Button(
                grid, text=name, bg=bg, fg=fg,
                activebackground="#362814", activeforeground="#FFFFFF",
                relief="flat", bd=0, pady=14, font=("Segoe UI Semibold", 10),
                cursor="hand2", command=lambda n=name, f=fn: self._run_quick(f"{n} Aç", f),
            ).grid(row=r, column=c, sticky="nsew", padx=6, pady=6)
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

    def _launch_main_vorion(self) -> None:
        bat = PROJECT_ROOT / "BASLAT.bat"
        if bat.exists():
            os.startfile(str(bat))
            self.write_log("VORION: Karmaşık görevler için Ana V.O.R.I.O.N başlatılıyor!")

    def _fill_settings_tab(self, parent: tk.Frame) -> None:
        # 1) Kadın Ses Seçimi
        tk.Label(parent, text="Kadın Ses Profili (Sonraki oturumda geçerli)", bg="#101219", fg=C_GOLD_BRT, font=("Segoe UI Semibold", 10)).pack(anchor="w", pady=(4, 6))
        voice_var = tk.StringVar(value=self.selected_voice)
        v_frame = tk.Frame(parent, bg="#101219")
        v_frame.pack(fill="x", pady=(0, 14))
        for code, desc in FEMALE_VOICES:
            rb = tk.Radiobutton(
                v_frame, text=desc, variable=voice_var, value=code,
                bg="#101219", fg=C_TEXT, selectcolor="#2A2010",
                activebackground="#101219", activeforeground=C_GOLD_BRT,
                font=("Segoe UI", 9),
                command=lambda c=code: self._save_voice(c),
            )
            rb.pack(anchor="w", pady=2)

        # 2) Altın Parçacık Animasyonu
        part_var = tk.BooleanVar(value=bool(self._cfg.get("particles", True)))
        tk.Checkbutton(
            parent, text="Altın enerji parçacıkları ve hologram animasyonları",
            variable=part_var, bg="#101219", fg=C_TEXT, selectcolor="#2A2010",
            activebackground="#101219", activeforeground=C_GOLD_BRT,
            font=("Segoe UI", 9),
            command=lambda: self._toggle_particles(part_var.get()),
        ).pack(anchor="w", pady=(2, 14))

        # 3) Hava Durumu Şehri
        tk.Label(parent, text="Hava Durumu Şehri", bg="#101219", fg=C_GOLD_BRT, font=("Segoe UI Semibold", 10)).pack(anchor="w", pady=(2, 4))
        row_city = tk.Frame(parent, bg="#101219")
        row_city.pack(fill="x", pady=(0, 14))
        city_var = tk.StringVar(value=str(self._cfg.get("city", "İstanbul")))
        tk.Entry(row_city, textvariable=city_var, bg="#0B0D13", fg=C_TEXT, insertbackground=C_GOLD, relief="flat", font=("Segoe UI", 10)).pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))

        def _save_city() -> None:
            c = city_var.get().strip() or "İstanbul"
            self._cfg["city"] = c
            _save_cfg(self._cfg)
            threading.Thread(target=self._fetch_weather_bg, daemon=True).start()
            self.set_bubble(f"Hava durumu şehri {c} olarak güncellendi!")

        tk.Button(row_city, text="Kaydet", bg=C_GOLD, fg="#0A0C10", relief="flat", padx=14, pady=6, font=("Segoe UI Semibold", 9), cursor="hand2", command=_save_city).pack(side="right")

        api_ok = "Bağlı (Hazır)" if has_gemini_api_key() else "Eksik (Ana V.O.R.I.O.N Ayarları'ndan ekleyin)"
        tk.Label(parent, text=f"Gemini API Durumu: {api_ok}", bg="#101219", fg=C_SUBTEXT, font=("Segoe UI", 9)).pack(anchor="w", pady=(6, 0))

    def _save_voice(self, voice_code: str) -> None:
        self._cfg["voice"] = voice_code
        _save_cfg(self._cfg)
        self.set_bubble(f"Ses profili {voice_code} olarak kaydedildi!")

    def _toggle_particles(self, enabled: bool) -> None:
        self._cfg["particles"] = bool(enabled)
        _save_cfg(self._cfg)
        if not enabled:
            self.canvas.delete("fx_particle")

    def _fill_about_tab(self, parent: tk.Frame) -> None:
        tk.Label(parent, text="V.E.R.A — Vorion Robotics AI Companion", bg="#101219", fg=C_GOLD_BRT, font=("Segoe UI Semibold", 13)).pack(anchor="w", pady=(6, 8))
        info = (
            "V.E.R.A, V.O.R.I.O.N ekosisteminin sohbet, muhabbet ve günlük eşlik\n"
            "odaklı kadın sesli masaüstü yoldaş asistanıdır.\n\n"
            "• Ana V.O.R.I.O.N (Vori): Karmaşık görevler, görsel oluşturma ve teknik araçlar.\n"
            "• V.E.R.A: Samimi sohbet, kadın ses profilleri (Aoede/Kore/Leda) ve canlı anime HUD.\n"
            "• Duruma göre otomatik değişen 3 karakter ifadesi (Selamlama, Konuşma, Düşünme)."
        )
        tk.Label(parent, text=info, bg="#101219", fg=C_TEXT, justify="left", font=("Segoe UI", 10)).pack(anchor="w")

    # ── Canlı Animasyon & Telemetri Döngüleri ────────────────────────────────
    def _start_loops(self) -> None:
        self._tick_clock_and_metrics()
        self._tick_animations()

    def _tick_clock_and_metrics(self) -> None:
        if self._closing:
            return
        now = datetime.datetime.now()
        self.canvas.itemconfigure(self._clock_time_id, text=now.strftime("%H:%M"))
        self.canvas.itemconfigure(
            self._clock_date_id,
            text=f"{now.day} {MONTHS_TR[now.month]} {now.year} {DAYS_TR[now.weekday()]}",
        )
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
                c = psutil.cpu_percent(interval=None)
                self._gpu_pct_cache = max(4.0, min(95.0, c * 0.55 + random.uniform(2, 6)))
            time.sleep(2.5)

    def _tick_animations(self) -> None:
        if self._closing:
            return
        self._anim_tick += 1

        # 1) Duruma göre otomatik karakter pozu animasyonu
        now_ts = time.time()
        if now_ts >= self._manual_pose_until:
            st = self._vorion_state
            if st == "SPEAKING":
                self._set_avatar_pose("speaking")
            elif st == "THINKING":
                self._set_avatar_pose("thinking")
            else:
                self._set_avatar_pose("idle")

        # 2) Altın enerji parçacıkları (yalnızca Ana Sayfa'da ve açıksa)
        self.canvas.delete("fx_particle")
        if self._active_tab == "Ana Sayfa" and self._cfg.get("particles", True):
            cx1 = self.box_sidebar[2] + 24
            cx2 = self.box_weather[0] - 24
            for p in self._particles:
                p["y"] -= p["vy"] * (1.7 if self._vorion_state == "SPEAKING" else 1.0)
                p["x"] += p["vx"] + math.sin(self._anim_tick * 0.05 + p["phase"]) * 0.25
                if p["y"] < 40:
                    p["y"] = self.box_bubble[1] - 10
                    p["x"] = random.uniform(cx1, cx2)
                if cx1 <= p["x"] <= cx2:
                    r = p["r"]
                    col = C_GOLD_BRT if (int(p["phase"] * 10) % 2 == 0) else C_GOLD
                    self.canvas.create_oval(
                        p["x"] - r, p["y"] - r, p["x"] + r, p["y"] + r,
                        fill=col, outline="", tags=("fx_particle",),
                    )
            self.canvas.tag_raise("fx_particle", "bg")

        # 3) Alt dock canlı ses dalgası + altın enerji küresi
        self.canvas.delete("wave")
        wx1, wy1, wx2, wy2 = self._wave_box
        cy = (wy1 + wy2) / 2.0
        ox, oy = self._orb_center

        state = self._vorion_state
        if state == "SPEAKING":
            target_amp, color, orb_col, speed = 0.88, C_GOLD_BRT, C_GOLD_BRT, 0.36
        elif state == "THINKING":
            target_amp, color, orb_col, speed = 0.56, C_PURPLE, C_PURPLE, 0.28
        elif state in ("MUTED", "PAUSED", "ERROR"):
            target_amp, color, orb_col, speed = 0.05, C_RED, C_RED, 0.08
        else:
            target_amp, color, orb_col, speed = 0.28, C_GOLD, C_GOLD, 0.16

        self._wave_amp += (target_amp - self._wave_amp) * 0.18
        self._wave_phase += speed

        pts: list[float] = []
        span = wx2 - wx1
        steps = 46
        for i in range(steps + 1):
            t = i / steps
            x = wx1 + t * span
            env = math.sin(t * math.pi) ** 1.3
            y_off = (
                math.sin(t * 14.0 + self._wave_phase) * 0.6
                + math.sin(t * 25.0 - self._wave_phase * 1.4) * 0.4
            ) * 18.0 * self._wave_amp * env
            pts.extend([x, cy + y_off])

        self.canvas.create_line(pts, fill=color, width=1.8, smooth=True, tags=("wave",))

        pulse = 1.0 + 0.13 * math.sin(self._wave_phase * 1.3) * (0.4 + self._wave_amp)
        r_outer = 21 * pulse
        r_inner = 13 * pulse
        self.canvas.create_oval(ox - r_outer, oy - r_outer, ox + r_outer, oy + r_outer, outline="#6B4A14", width=1.2, tags=("wave",))
        self.canvas.create_oval(ox - r_inner, oy - r_inner, ox + r_inner, oy + r_inner, fill="#1E170C", outline=orb_col, width=2, tags=("wave",))

        mic_col = C_RED if self.muted else (C_GREEN if state == "SPEAKING" else C_GOLD_BRT)
        self.canvas.itemconfigure(self._mic_ring, outline=mic_col)

        self.root.after(42, self._tick_animations)

    # ── main.py (VorionLive) Uyumluluk API'si ────────────────────────────────
    def _safe_ui(self, fn: Callable[[], None]) -> None:
        if self._closing:
            return
        try:
            self.root.after(0, fn)
        except Exception:
            pass

    def write_log(self, message: str) -> None:
        text = str(message or "").strip()
        if not text:
            return
        if self.on_log_mirror:
            try:
                self.on_log_mirror(text)
            except Exception:
                pass

        if text.startswith("Siz:") or text.startswith("Sen:"):
            body = text.split(":", 1)[1].strip()
            sender = "Sen"
        elif text.startswith("VORION"):
            body = text.split(":", 1)[1].strip() if ":" in text else text
            sender = "Vorion"
            self.set_bubble(body)
        elif text.startswith("ERR:"):
            body = text[4:].strip()
            sender = "ERR"
        elif text.startswith("SYS:"):
            body = text[4:].strip()
            sender = "SYS"
        else:
            body = text
            sender = "Vorion"

        self._chat_history.append((sender, body))
        if len(self._chat_history) > 120:
            self._chat_history = self._chat_history[-120:]
        self._safe_ui(lambda: self._append_chat_widget(sender, body))

    def write_debug(self, message: str, level: str = "INFO") -> None:
        if level == "ERROR":
            self.write_log(f"ERR: {message}")

    def set_state(self, state: str) -> None:
        self._vorion_state = str(state or "LISTENING").upper()

    def wait_for_api_key(self) -> None:
        self._api_key_ready.wait()

    def wake_up(self) -> None:
        def _wake() -> None:
            try:
                self.root.deiconify()
                self.root.lift()
                self.root.focus_force()
            except Exception:
                pass
        self._safe_ui(_wake)

    def mark_user_activity(self) -> None:
        pass

    def play_success_sfx(self) -> None:
        pass

    def focus_panel(self, panel: str, duration_ms: int = 4000) -> None:
        pass

    def hide_for_screenshot(self) -> None:
        self._safe_ui(self.root.withdraw)

    def restore_after_screenshot(self) -> None:
        self._safe_ui(self.root.deiconify)

    def set_webcam_active(self, active: bool) -> None:
        self._webcam_active = bool(active)

    def update_webcam_preview(self, _frame_bytes: bytes | None) -> None:
        pass

    def update_remote_info(self, _info: dict[str, Any]) -> None:
        pass

    def start_timer_from_tool(self, duration_seconds: int = 60, label: str = "Sayaç", action: str = "") -> str:
        secs = max(1, int(duration_seconds))
        def _countdown() -> None:
            time.sleep(secs)
            self.write_log(f"VORION: ⏰ '{label}' süresi doldu!")
            if self.on_timer_finished:
                try:
                    self.on_timer_finished(label, action)
                except Exception:
                    pass
        threading.Thread(target=_countdown, daemon=True).start()
        return f"'{label}' için {secs} saniyelik sayaç başlatıldı."

    def _click_health_report(self) -> None:
        if self.on_get_health_report:
            try:
                self.write_log(f"SYS: {self.on_get_health_report()}")
            except Exception:
                pass

    def _kick_brief_refresh(self) -> None:
        threading.Thread(target=self._fetch_weather_bg, daemon=True).start()

    def _render_schedule_body(self) -> None:
        pass

    def _on_close(self) -> None:
        self._closing = True
        if self.on_shutdown:
            try:
                self.on_shutdown()
            except Exception:
                pass
        try:
            self.root.destroy()
        except Exception:
            pass
