"""
V.E.R.A v2.0 Beta — Bağımsız Kişisel Yapay Zekâ Masaüstü Asistanı
Obsidian & Altın Glassmorphism HUD · Canlı Sahne Animasyon Motoru ·
Durum Rozeti + Hızlı Ses Seçici · Çoklu Sağ Üst Widget (Hava / Medya / Pomodoro) ·
Gemini Live Vision · Pano Asistanı · Barge-in & Bas-Konuş · Derin Çalışma Sohbeti.
"""

from __future__ import annotations

import ctypes
import datetime
import io
import json
import math
import os
import queue
import random
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
from collections import deque
from pathlib import Path
from tkinter import filedialog
from typing import Any, Callable
import webbrowser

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
from PIL import Image, ImageDraw, ImageFilter, ImageGrab, ImageTk

from vera_apps import open_desktop_app, send_media_key
from vera_engine import PERSONALITIES, VeraEngine
from vera_stage import (
    BREATH_FRAMES,
    POSES,
    SKINS,
    build_breath_frames,
    compute_blink_patch,
    fit_pose,
    make_vignette,
    map_point,
)


def _resource_dir() -> Path:
    meipass = getattr(sys, "_MEIPASS", None)
    return Path(meipass) if meipass else Path(__file__).resolve().parent


def _user_data_dir() -> Path:
    d = Path(os.environ.get("LOCALAPPDATA") or str(Path.home())) / "VERA"
    d.mkdir(parents=True, exist_ok=True)
    return d


RES_DIR     = _resource_dir()
ASSETS_DIR  = RES_DIR / "assets"
CONFIG_FILE = _user_data_dir() / "config.json"
LOGO_PNG    = ASSETS_DIR / "vorion_chat_logo.png"
LOGO_ICO    = ASSETS_DIR / "vorion_chat_logo.ico"

SYSTEM_NAME = "V.E.R.A"
SUBTITLE    = "Kişisel Yapay Zekâ Asistanı"
APP_VERSION = "v2.0 Beta"

FEMALE_VOICES = [
    ("Aoede",  "Aoede — Sıcak & Doğal"),
    ("Kore",   "Kore — Net & Enerjik"),
    ("Leda",   "Leda — Yumuşak & Samimi"),
    ("Zephyr", "Zephyr — Canlı & Modern"),
]

PERSONALITY_ORDER = ["samimi", "profesyonel", "teknik"]

IDLE_LINES = {
    "happy":     ["Bugün harika görünüyorsun!", "Seninle çalışmak çok keyifli!", "Yeni bir fikrin var mı?"],
    "listening": ["Buradayım, seni dinliyorum...", "Yardıma ihtiyacın olursa söyle!"],
    "thinking":  ["Hmm, aklıma güzel bir fikir geldi...", "Odaklanmaya hazır mısın?"],
}

C_BG        = "#080A0F"
C_GOLD      = "#F5A623"
C_GOLD_BRT  = "#FFD166"
C_GOLD_DIM  = "#6B4A14"
C_GOLD_LINE = "#3B2D16"
C_CYAN      = "#38BDF8"
C_CYAN_BRT  = "#5CE1FF"
C_TEXT      = "#F7F3EB"
C_SUBTEXT   = "#B8A98E"
C_MUTED_TXT = "#756A58"
C_GRAY      = "#64748B"
C_GREEN     = "#22C55E"
C_PURPLE    = "#A855F7"
C_RED       = "#EF4444"

DAYS_TR   = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
MONTHS_TR = ["", "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
             "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]

WMO_TR = {
    0: ("Açık", "sun"), 1: ("Az Bulutlu", "partly"), 2: ("Parçalı Bulutlu", "partly"),
    3: ("Kapalı", "cloud"), 45: ("Sisli", "cloud"), 48: ("Kırağılı Sis", "cloud"),
    51: ("Hafif Çiseleme", "rain"), 53: ("Çiseleme", "rain"), 55: ("Yoğun Çiseleme", "rain"),
    61: ("Hafif Yağmur", "rain"), 63: ("Yağmurlu", "rain"), 65: ("Şiddetli Yağmur", "rain"),
    71: ("Hafif Kar", "snow"), 73: ("Kar Yağışlı", "snow"), 75: ("Yoğun Kar", "snow"),
    80: ("Sağanak Yağış", "rain"), 81: ("Orta Sağanak", "rain"), 82: ("Şiddetli Sağanak", "rain"),
    95: ("Gök Gürültülü", "storm"), 96: ("Dolu & Fırtına", "storm"), 99: ("Şiddetli Fırtına", "storm"),
}


def _load_cfg() -> dict[str, Any]:
    cfg: dict[str, Any] = {
        "gemini_api_key": "",
        "city": "İstanbul",
        "voice": "Aoede",
        "personality": "samimi",
        "skin": "cyber",
        "particles": True,
        "idle_moves": True,
        "push_to_talk": False,
        "barge_in": True,
        "fullscreen": False,
    }
    if CONFIG_FILE.exists():
        try:
            cfg.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
        except Exception:
            pass
    return cfg


def _save_cfg(cfg: dict[str, Any]) -> None:
    try:
        CONFIG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def pose_path(skin: str, name: str) -> Path | None:
    for s in (skin, "cyber"):
        p = ASSETS_DIR / "skins" / s / f"{name}.jpg"
        if p.exists():
            return p
    return None


def _rounded_mask(w: int, h: int, r: int) -> Image.Image:
    scale = 2
    mask = Image.new("L", (w * scale, h * scale), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w * scale - 1, h * scale - 1], radius=r * scale, fill=255)
    return mask.resize((w, h), Image.Resampling.LANCZOS)


def _render_panel_layer(
    source: Image.Image,
    panels: list[tuple[tuple[int, int, int, int], tuple[int, int, int, int], tuple[int, int, int, int]]],
    dock_y: int,
    fullscreen: bool,
) -> Image.Image:
    W, H = source.size
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for box, tint, border in panels:
        x1, y1, x2, y2 = box
        w, h = max(1, x2 - x1), max(1, y2 - y1)
        glass = source.crop(box).filter(ImageFilter.GaussianBlur(14))
        glass = Image.alpha_composite(glass, Image.new("RGBA", (w, h), tint))
        shine = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shine)
        sh_h = min(44, h // 2)
        for row in range(sh_h):
            sd.line([(0, row), (w, row)], fill=(255, 209, 102, int(20 * (1.0 - row / max(1, sh_h)))))
        glass = Image.alpha_composite(glass, shine)
        layer.paste(glass, (x1, y1), _rounded_mask(w, h, 14))

        bl = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
        bd = ImageDraw.Draw(bl)
        bd.rounded_rectangle([1, 1, w * 2 - 2, h * 2 - 2], radius=28, outline=border, width=2)
        bd.line([(28, 1), (w * 2 - 28, 1)], fill=(255, 218, 128, min(255, border[3] + 75)), width=2)
        layer.alpha_composite(bl.resize((w, h), Image.Resampling.LANCZOS), (x1, y1))

    cd = ImageDraw.Draw(layer)
    cd.line([(20, dock_y), (W - 20, dock_y)], fill=(245, 166, 35, 85), width=1)
    if not fullscreen:
        cd.rounded_rectangle([1, 1, W - 2, H - 2], radius=14, outline=(245, 166, 35, 110), width=2)
    return layer


class _StageWorker:
    """Poz paketlerini (arka plan + nefes/sallanma kareleri + göz kırpma) arka planda üretir."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._evt = threading.Event()
        self._job: dict[str, Any] | None = None
        self.results: queue.Queue[dict[str, Any]] = queue.Queue()
        self._geom_key: tuple | None = None
        self._geom: dict[str, Any] = {}
        self._fits: dict[tuple[str, str], Image.Image | None] = {}
        self._vig: Image.Image | None = None
        self._panel_layers: dict[str, Image.Image] = {}
        threading.Thread(target=self._loop, daemon=True).start()

    def configure(self, geom: dict[str, Any]) -> None:
        key = (geom["W"], geom["H"], geom["fullscreen"])
        with self._lock:
            if key != self._geom_key:
                self._fits.clear()
                self._panel_layers.clear()
                self._vig = None
                self._geom_key = key
            self._geom = geom

    def submit(self, job: dict[str, Any]) -> None:
        with self._lock:
            self._job = job
        self._evt.set()

    def _loop(self) -> None:
        while True:
            self._evt.wait()
            self._evt.clear()
            with self._lock:
                job, self._job = self._job, None
            if job is None:
                continue
            try:
                self.results.put(self.build(job))
            except Exception:
                pass

    def _fit(self, skin: str, name: str) -> Image.Image | None:
        key = (skin, name)
        if key not in self._fits:
            p = pose_path(skin, name)
            g = self._geom
            self._fits[key] = fit_pose(p, g["W"], g["H"]) if p else None
        return self._fits[key]

    def _base_layers(self, skin: str) -> tuple[Image.Image, Image.Image]:
        g = self._geom
        if self._vig is None:
            self._vig = make_vignette(g["W"], g["H"], g["vig_l"], g["vig_r"])
        if skin not in self._panel_layers:
            idle = self._fit(skin, "idle") or Image.new("RGBA", (g["W"], g["H"]), (8, 10, 15, 255))
            src = Image.alpha_composite(idle, self._vig)
            self._panel_layers[skin] = _render_panel_layer(src, g["panels"], g["dock_y"], g["fullscreen"])
        return self._vig, self._panel_layers[skin]

    def build(self, job: dict[str, Any]) -> dict[str, Any]:
        g = self._geom
        skin, pose = job["skin"], job["pose"]
        vig, panels = self._base_layers(skin)
        fit = self._fit(skin, pose) or self._fit(skin, "idle")
        if fit is None:
            fit = Image.new("RGBA", (g["W"], g["H"]), (8, 10, 15, 255))
        bg = Image.alpha_composite(Image.alpha_composite(fit, vig), panels).convert("RGB")
        res: dict[str, Any] = {"pose": pose, "skin": skin, "geom_key": self._geom_key, "bg": bg}
        if job.get("need_stage", True):
            sx1, sy1, sx2, sy2 = g["stage"]
            res["stage"] = build_breath_frames(bg.crop((sx1, sy1, sx2, sy2)), BREATH_FRAMES)
            blink_fit = self._fit(skin, f"{pose}_blink")
            res["blink"] = compute_blink_patch(fit, blink_fit, g["W"], g["H"]) if blink_fit is not None else None
        prev = job.get("prev_bg")
        if prev is not None and prev.size == bg.size:
            res["xfade"] = [Image.blend(prev, bg, a) for a in (0.22, 0.45, 0.68, 0.88)]
        return res


class VeraAppUI:
    """V.E.R.A v2.0 Beta — Sürekli Canlı Animasyonlu Bağımsız AI Asistan Arayüzü."""

    def __init__(self, preview_mode: bool = False) -> None:
        self.preview_mode = preview_mode
        self._cfg = _load_cfg()
        self._closing = False
        self._state = "LISTENING"
        self.muted = False
        self._fullscreen = bool(self._cfg.get("fullscreen", False))
        self._skin = str(self._cfg.get("skin", "cyber"))
        if self._skin not in SKINS:
            self._skin = "cyber"

        # Canlı bağlantı durumu rozeti & toast
        self._live_connected = False
        self._status_label = "Çevrimdışı"
        self._toast_text = ""
        self._toast_until = 0.0
        self._last_vera_reply = "Merhaba! Ben V.E.R.A. Senin için buradayım, biraz sohbet edelim mi?"

        # Sağ üst çoklu widget (0: Hava Durumu, 1: Medya Kontrolü, 2: Pomodoro)
        self._widget_idx = 0
        self._pomo_total = 25 * 60
        self._pomo_left = 25 * 60
        self._pomo_running = False
        self._pomo_last_tick = time.time()

        # Ses & ekolayzır
        self._live_audio_rms = 0.0
        self._smooth_rms = 0.0
        self._last_voice_ts = 0.0
        self._eq_bars: list[float] = [0.15] * 16

        # Sistem metrikleri
        self._hist_cpu: deque[float] = deque([10, 14, 12, 16, 13, 15, 11, 14, 12, 15, 13, 12], maxlen=24)
        self._hist_ram: deque[float] = deque([44, 45, 45, 46, 45, 45, 46, 45, 45, 45, 46, 45], maxlen=24)
        self._hist_gpu: deque[float] = deque([8, 12, 10, 14, 9, 11, 13, 10, 12, 9, 11, 10], maxlen=24)
        self._hist_dsk: deque[float] = deque([62] * 12, maxlen=24)
        self._gpu_pct_cache = 10.0

        self._weather = {
            "city": self._cfg.get("city", "İstanbul"), "temp": "--°", "desc": "Yükleniyor...",
            "humidity": "--%", "wind": "-- km/s", "icon": "partly",
        }

        # Canlı sahne durumu
        self._worker = _StageWorker()
        self._packs: dict[str, dict[str, Any]] = {}
        self._pending: dict[str, Any] | None = None
        self._pending_tasks: deque[tuple[str, int, Image.Image]] = deque()
        self._displayed_pose = "idle"
        self._target_pose = "idle"
        self._manual_pose_until = 0.0
        self._xfade_photos: list[ImageTk.PhotoImage] = []
        self._xfade_idx = 0
        self._breath_t = 0.0
        self._stage_frame_idx = -1
        self._blink_seq: list[str] = []
        self._next_blink_at = time.time() + random.uniform(2.0, 4.0)
        self._next_idle_action = time.time() + random.uniform(8.0, 13.0)

        self._active_tab = "Ana Sayfa"
        self._holo_angle = 0.0
        self._wave_phase = 0.0
        self._anim_tick = 0
        self._last_frame_ts = time.time()
        self._particles: list[dict[str, float]] = []
        self._sparkles: list[dict[str, float]] = []
        self._scan_start = time.time() + 4.0
        self._colon_on = True

        self._bubble_target = self._last_vera_reply
        self._bubble_len = 0
        self._last_bubble_ts = time.time()

        self._chat_history: list[tuple[str, str]] = [
            ("Sen", "Selam Vera!"),
            ("Vera", "Selam! Seni gördüğüme sevindim, bugün birlikte neler yapalım?"),
        ]

        # Tkinter pencere
        self.root = tk.Tk()
        self.root.title(f"V.E.R.A {APP_VERSION} — {SUBTITLE}")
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
        self.W, self.H = 1280, 780
        self._apply_window_geometry()

        self.root.overrideredirect(True)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.bind("<F11>", lambda _e: self._toggle_fullscreen())
        self.root.bind("<Escape>", lambda _e: self._exit_fullscreen_if_active())
        self.root.after(15, self._enable_taskbar_presence)
        self._drag_x = 0
        self._drag_y = 0

        self.canvas = tk.Canvas(self.root, width=self.W, height=self.H, bg=C_BG, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)

        self._overlay_frame: tk.Frame | None = None
        self._overlay_win_id: int | None = None
        self._voice_menu: tk.Menu | None = None
        self._deep_chat_text: tk.Text | None = None

        self._rebuild_ui()

        # Bağımsız V.E.R.A v2.0 motoru
        self.engine = VeraEngine(
            get_api_key=lambda: self.api_key,
            get_voice=lambda: self.selected_voice,
            get_personality=lambda: self.personality,
            get_clipboard=self._read_clipboard_safe,
            on_log=self.write_log,
            on_state=self.set_state,
            on_status=self.set_connection_status,
            on_audio_level=self.set_audio_level,
            on_pomodoro=self.start_pomodoro,
        )
        self.engine.push_to_talk = bool(self._cfg.get("push_to_talk", False))
        self.engine.barge_in = bool(self._cfg.get("barge_in", True))
        if not preview_mode:
            self.engine.start()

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

    @property
    def personality(self) -> str:
        p = str(self._cfg.get("personality", "samimi") or "samimi")
        return p if p in PERSONALITIES else "samimi"

    def _read_clipboard_safe(self) -> str:
        res = {"txt": ""}
        evt = threading.Event()
        def _grab() -> None:
            try:
                res["txt"] = str(self.root.clipboard_get() or "")
            except Exception:
                res["txt"] = ""
            evt.set()
        self._safe_ui(_grab)
        evt.wait(timeout=1.0)
        return res["txt"].strip()

    # ── Pencere & Tam Ekran ──────────────────────────────────────────────────
    def _apply_window_geometry(self) -> None:
        if self._fullscreen:
            self.W, self.H = self._sw, self._sh
            self.root.geometry(f"{self.W}x{self.H}+0+0")
        else:
            self.W = min(1400, max(1180, int(self._sw * 0.78)))
            self.H = min(860, max(720, int(self._sh * 0.80)))
            px, py = max(0, (self._sw - self.W) // 2), max(0, (self._sh - self.H) // 2)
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
            set_long(hwnd, -20, (get_long(hwnd, -20) & ~0x00000080) | 0x00040000)
            user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0020)
            self.root.withdraw()
            self.root.after(15, lambda: (self.root.deiconify(), self.root.lift(), self.root.focus_force()))
        except Exception:
            pass

    # ── Arayüz İnşası ────────────────────────────────────────────────────────
    def _geom(self) -> dict[str, Any]:
        border = (245, 166, 35, 120)
        return {
            "W": self.W, "H": self.H, "fullscreen": self._fullscreen,
            "vig_l": self.box_sidebar[2] + 45, "vig_r": self.W - self.box_top_widget[0] + 45,
            "dock_y": self.box_dock[1] - 4,
            "stage": self.box_stage,
            "panels": [
                (self.box_sidebar,    (13, 14, 20, 170), border),
                (self.box_system,     (13, 14, 20, 178), border),
                (self.box_top_widget, (13, 14, 20, 176), border),
                (self.box_chat,       (13, 14, 20, 184), border),
                (self.box_quick,      (13, 14, 20, 178), border),
                (self.box_bubble,     (12, 13, 19, 175), (245, 166, 35, 145)),
            ],
        }

    def _compute_layout(self) -> None:
        W, H = self.W, self.H
        left_w = max(235, min(280, int(W * 0.175)))
        right_w = max(325, min(395, int(W * 0.248)))
        margin, dock_h = 24, 82

        self.box_sidebar    = (margin, 94, margin + left_w, 364)
        self.box_system     = (margin, 378, margin + left_w, H - dock_h - 118)
        self.box_clock      = (margin + 6, H - dock_h - 104, margin + left_w, H - dock_h - 10)

        rx1, rx2 = W - margin - right_w, W - margin
        self.box_top_widget = (rx1, 38, rx2, 154)
        self.box_chat       = (rx1, 168, rx2, H - dock_h - 238)
        self.box_quick      = (rx1, H - dock_h - 224, rx2, H - dock_h - 14)

        cx1, cx2 = margin + left_w + 32, rx1 - 32
        self.box_bubble     = (cx1 + 10, H - dock_h - 122, cx2 - 10, H - dock_h - 18)
        self.box_overlay    = (margin + left_w + 20, 78, rx1 - 20, H - dock_h - 18)
        self.box_dock       = (margin, H - dock_h, W - margin, H - 10)
        self.box_stage      = (cx1, 40, cx2, self.box_bubble[1] - 2)
        self.center_aura    = ((cx1 + cx2) // 2, int(H * 0.44))

    def _init_particles(self) -> None:
        self._particles = []
        cx1, cx2 = self.box_sidebar[2] + 24, self.box_top_widget[0] - 24
        for _ in range(30):
            self._particles.append({
                "x": random.uniform(cx1, cx2), "y": random.uniform(45, self.H - 130),
                "r": random.uniform(1.2, 3.2), "vy": random.uniform(0.35, 1.15),
                "vx": random.uniform(-0.22, 0.22), "phase": random.uniform(0, math.tau),
                "twinkle": random.uniform(0.05, 0.14),
            })

    def _rebuild_ui(self) -> None:
        self.canvas.delete("all")
        self._compute_layout()
        self._init_particles()
        self._sparkles.clear()

        self._worker.configure(self._geom())
        self._packs.clear()
        self._pending = None
        self._pending_tasks.clear()
        self._xfade_photos = []
        pose = self._displayed_pose if self._displayed_pose in POSES else "idle"
        res = self._worker.build({"skin": self._skin, "pose": pose, "need_stage": True})
        self._packs[pose] = self._convert_pack_now(res)
        self._displayed_pose = self._target_pose = pose
        pack = self._packs[pose]

        sx1, sy1, _, _ = self.box_stage
        self._bg_item_id = self.canvas.create_image(0, 0, anchor="nw", image=pack["bg_photo"], tags=("bg",))
        self._stage_item = self.canvas.create_image(sx1, sy1, anchor="nw", image=pack["stage_photos"][0], tags=("stage",))
        self._blink_item = self.canvas.create_image(0, 0, anchor="center", state="hidden", tags=("stage_top",))
        self._stage_frame_idx = 0

        self._build_chrome()
        self._build_brand_header()
        self._build_sidebar()
        self._build_system_card()
        self._build_clock()
        self._build_speech_bubble()
        self._build_onboarding_banner()
        self._build_top_multi_widget()
        self._build_chat_card()
        self._build_quick_commands()
        self._build_bottom_dock()

        for sender, msg in self._chat_history:
            self._append_chat_widget(sender, msg)

    # ── Canlı Sahne Yardımcıları ─────────────────────────────────────────────
    def _convert_pack_now(self, res: dict[str, Any]) -> dict[str, Any]:
        return {
            "bg_pil": res["bg"],
            "bg_photo": ImageTk.PhotoImage(res["bg"]),
            "stage_photos": [ImageTk.PhotoImage(f) for f in res.get("stage", [])],
            "blink": self._blink_to_photos(res.get("blink")),
        }

    @staticmethod
    def _blink_to_photos(blink: Any) -> Any:
        if not blink:
            return None
        full, half, (bx, by) = blink
        return {"full": ImageTk.PhotoImage(full), "half": ImageTk.PhotoImage(half), "center": (bx + full.width / 2.0, by + full.height / 2.0)}

    def _request_pose_pack(self, pose: str) -> None:
        cur = self._packs.get(self._displayed_pose)
        self._worker.submit({"skin": self._skin, "pose": pose, "need_stage": pose not in self._packs, "prev_bg": cur["bg_pil"] if cur else None})

    def _process_stage_results(self, budget_s: float = 0.010) -> None:
        try:
            while True:
                res = self._worker.results.get_nowait()
                if res.get("geom_key") != self._worker._geom_key or res.get("skin") != self._skin:
                    continue
                self._pending = {"pose": res["pose"], "bg_pil": res["bg"], "stage_photos": [], "xfade": [],
                                 "has_stage": "stage" in res, "blink_raw": res.get("blink")}
                self._pending_tasks.clear()
                self._pending_tasks.append(("bg", 0, res["bg"]))
                for i, f in enumerate(res.get("stage", [])):
                    self._pending_tasks.append(("stage", i, f))
                for i, f in enumerate(res.get("xfade", [])):
                    self._pending_tasks.append(("xfade", i, f))
        except queue.Empty:
            pass

        if self._pending is None:
            return
        t0 = time.perf_counter()
        while self._pending_tasks and (time.perf_counter() - t0) < budget_s:
            kind, _i, img = self._pending_tasks.popleft()
            photo = ImageTk.PhotoImage(img)
            if kind == "bg":
                self._pending["bg_photo"] = photo
            elif kind == "stage":
                self._pending["stage_photos"].append(photo)
            else:
                self._pending["xfade"].append(photo)
        if self._pending_tasks:
            return

        p = self._pending
        self._pending = None
        pose = p["pose"]
        old = self._packs.get(pose, {})
        pack = {
            "bg_pil": p["bg_pil"], "bg_photo": p["bg_photo"],
            "stage_photos": p["stage_photos"] if p["has_stage"] else old.get("stage_photos", []),
            "blink": self._blink_to_photos(p["blink_raw"]) if p["has_stage"] else old.get("blink"),
        }
        if not pack["stage_photos"]:
            return
        self._packs[pose] = pack
        for k in list(self._packs.keys()):
            if k not in (pose, self._displayed_pose):
                del self._packs[k]
        if pose == self._target_pose and pose != self._displayed_pose:
            self._xfade_photos = p["xfade"] + [pack["bg_photo"]]
            self._xfade_idx = 0
            self.canvas.itemconfigure(self._stage_item, state="hidden")
            self.canvas.itemconfigure(self._blink_item, state="hidden")
            self._blink_seq = []

    def _set_avatar_pose(self, pose: str, manual_secs: float = 0.0) -> None:
        if pose not in POSES:
            return
        if manual_secs > 0:
            self._manual_pose_until = time.time() + manual_secs
        if pose == self._target_pose:
            return
        self._target_pose = pose
        if pose != self._displayed_pose:
            self._request_pose_pack(pose)

    def _step_stage(self, dt: float) -> None:
        if self._xfade_photos:
            if self._xfade_idx < len(self._xfade_photos):
                self.canvas.itemconfigure(self._bg_item_id, image=self._xfade_photos[self._xfade_idx])
                self._xfade_idx += 1
                return
            self._displayed_pose = self._target_pose if self._target_pose in self._packs else self._displayed_pose
            self._xfade_photos = []
            self._breath_t = 0.0
            self._stage_frame_idx = -1
            self.canvas.itemconfigure(self._bg_item_id, image=self._packs[self._displayed_pose]["bg_photo"])
            self.canvas.itemconfigure(self._stage_item, state="normal")

        pack = self._packs.get(self._displayed_pose)
        if not pack or not pack["stage_photos"]:
            return
        frames = pack["stage_photos"]
        n = len(frames)
        period = 2.2 if self._state == "SPEAKING" else (3.0 if self._state == "THINKING" else 3.6)
        self._breath_t = (self._breath_t + dt / period) % 1.0
        idx = int(self._breath_t * n) % n
        if idx != self._stage_frame_idx:
            self.canvas.itemconfigure(self._stage_item, image=frames[idx])
            self._stage_frame_idx = idx

        sx1, sy1, sx2, sy2 = self.box_stage
        bounce = -round(self._smooth_rms * 3.5) if self._state == "SPEAKING" else 0
        self.canvas.coords(self._stage_item, sx1, sy1 + bounce)

        blink = pack.get("blink")
        now = time.time()
        if blink and not self._blink_seq and now >= self._next_blink_at:
            self._blink_seq = ["half", "full", "full", "full", "half"]
            self._next_blink_at = now + random.uniform(2.6, 5.5)
        if blink and self._blink_seq:
            step = self._blink_seq.pop(0)
            cx, cy = blink["center"]
            mx, my = map_point(cx - sx1, cy - sy1, sx2 - sx1, sy2 - sy1, self._stage_frame_idx / n)
            self.canvas.coords(self._blink_item, sx1 + mx, sy1 + my + bounce)
            self.canvas.itemconfigure(self._blink_item, image=blink[step], state="normal")
        else:
            self.canvas.itemconfigure(self._blink_item, state="hidden")

    def _choose_pose(self) -> None:
        now = time.time()
        if now < self._manual_pose_until:
            return
        if self._state == "SPEAKING":
            self._set_avatar_pose("speaking")
        elif self._state == "THINKING":
            self._set_avatar_pose("thinking")
        elif self._state == "LISTENING" and (now - self._last_voice_ts) < 1.2:
            self._set_avatar_pose("listening")
        else:
            self._set_avatar_pose("idle")
            if (self._cfg.get("idle_moves", True) and not self.muted
                    and self._active_tab == "Ana Sayfa" and now >= self._next_idle_action):
                pose = random.choice(["happy", "thinking", "happy"])
                self._set_avatar_pose(pose, manual_secs=random.uniform(3.2, 4.6))
                if now - self._last_bubble_ts > 28:
                    self.set_bubble(random.choice(IDLE_LINES[pose]))
                self._next_idle_action = now + random.uniform(10.0, 17.0)

    # ── Toast Bildirimleri (2.5 sn) ──────────────────────────────────────────
    def show_toast(self, text: str, duration: float = 2.6) -> None:
        def _show() -> None:
            self._toast_text = text.strip()
            self._toast_until = time.time() + duration
        self._safe_ui(_show)

    def _draw_toast(self, now_ts: float) -> None:
        self.canvas.delete("toast")
        if not self._toast_text or now_ts > self._toast_until:
            return
        cx = self.W // 2
        tw = min(460, max(190, len(self._toast_text) * 8 + 42))
        x1, y1, x2, y2 = cx - tw // 2, 16, cx + tw // 2, 46
        self._create_round_rect(x1, y1, x2, y2, r=12, fill="#19140C", outline=C_GOLD, width=1.4, tags=("toast",))
        self.canvas.create_text(cx, (y1 + y2) // 2, text=self._toast_text, fill=C_GOLD_BRT, font=("Segoe UI Semibold", 9), tags=("toast",))

    # ── İlk Kurulum API Uyarı Şeridi (Onboarding Banner) ─────────────────────
    def _build_onboarding_banner(self) -> None:
        self.canvas.delete("onboard")
        if self.api_key or self.preview_mode:
            return
        sx1, _, sx2, _ = self.box_stage
        cx = (sx1 + sx2) // 2
        bw = min(520, (sx2 - sx1) - 24)
        x1, y1, x2, y2 = cx - bw // 2, 52, cx + bw // 2, 86
        self._create_round_rect(x1, y1, x2, y2, r=10, fill="#21180B", outline=C_GOLD, width=1.3, tags=("onboard",))
        self.canvas.create_text(
            x1 + 16, (y1 + y2) // 2, anchor="w",
            text="🔑 Sesli sohbet için ücretsiz Gemini API anahtarı ekle",
            fill=C_TEXT, font=("Segoe UI", 9), tags=("onboard",),
        )
        btn = self._create_round_rect(x2 - 114, y1 + 5, x2 - 8, y2 - 5, r=7, fill=C_GOLD, outline="", tags=("onboard", "onboard_btn"))
        self.canvas.create_text(x2 - 61, (y1 + y2) // 2, text="Ayarları Aç →", fill="#090B10", font=("Segoe UI Semibold", 8), tags=("onboard", "onboard_btn"))
        self.canvas.tag_bind("onboard_btn", "<Button-1>", lambda _e: self._select_tab("Ayarlar"))
        self.canvas.tag_bind("onboard_btn", "<Enter>", lambda _e: self.canvas.itemconfigure(btn, fill=C_GOLD_BRT))
        self.canvas.tag_bind("onboard_btn", "<Leave>", lambda _e: self.canvas.itemconfigure(btn, fill=C_GOLD))

    # ── Pencere Başlığı ──────────────────────────────────────────────────────
    def _build_chrome(self) -> None:
        drag = self.canvas.create_rectangle(0, 0, self.W - 130, 36, fill="", outline="")
        self.canvas.tag_bind(drag, "<ButtonPress-1>", self._start_drag)
        self.canvas.tag_bind(drag, "<B1-Motion>", self._do_drag)
        self.canvas.tag_bind(drag, "<Double-Button-1>", lambda _e: self._toggle_fullscreen())
        for sym, x, font, fn, hov in (
            ("—", self.W - 92, ("Segoe UI", 11, "bold"), self._minimize, C_GOLD_BRT),
            ("❐" if self._fullscreen else "⛶", self.W - 58, ("Segoe UI Symbol", 12), self._toggle_fullscreen, C_GOLD_BRT),
            ("✕", self.W - 24, ("Segoe UI", 12), self._on_close, C_RED),
        ):
            b = self.canvas.create_text(x, 18, text=sym, fill=C_SUBTEXT, font=font)
            self.canvas.tag_bind(b, "<Button-1>", lambda _e, f=fn: f())
            self.canvas.tag_bind(b, "<Enter>", lambda _e, i=b, c=hov: self.canvas.itemconfigure(i, fill=c))
            self.canvas.tag_bind(b, "<Leave>", lambda _e, i=b: self.canvas.itemconfigure(i, fill=C_SUBTEXT))

    def _start_drag(self, event: tk.Event) -> None:
        if not self._fullscreen:
            self._drag_x, self._drag_y = event.x, event.y

    def _do_drag(self, event: tk.Event) -> None:
        if not self._fullscreen:
            self.root.geometry(f"+{self.root.winfo_x() + event.x - self._drag_x}+{self.root.winfo_y() + event.y - self._drag_y}")

    def _minimize(self) -> None:
        self.root.overrideredirect(False)
        self.root.iconify()
        self.root.bind("<Map>", self._on_restore_from_min)

    def _on_restore_from_min(self, _event: tk.Event) -> None:
        if self.root.state() == "normal":
            self.root.unbind("<Map>")
            self.root.overrideredirect(True)
            self.root.after(15, self._enable_taskbar_presence)

    # ── Sol Üst Logo & Başlık ────────────────────────────────────────────────
    def _build_brand_header(self) -> None:
        tx = 26
        if LOGO_PNG.exists():
            try:
                self._header_logo_photo = ImageTk.PhotoImage(Image.open(LOGO_PNG).convert("RGBA").resize((46, 46), Image.Resampling.LANCZOS))
                self.canvas.create_image(24, 24, anchor="nw", image=self._header_logo_photo)
                tx = 80
            except Exception:
                pass
        self.canvas.create_text(tx + 1, 35, anchor="w", text=SYSTEM_NAME, fill="#B45309", font=("Segoe UI Semibold", 20, "bold"))
        self.canvas.create_text(tx, 34, anchor="w", text=SYSTEM_NAME, fill=C_GOLD_BRT, font=("Segoe UI Semibold", 20, "bold"))
        self.canvas.create_line(tx, 52, tx + 150, 52, fill=C_GOLD_DIM, width=2)
        self._brand_shine = self.canvas.create_line(tx, 52, tx + 30, 52, fill=C_GOLD_BRT, width=2)
        self._brand_x = (tx, tx + 150)
        self.canvas.create_text(tx + 1, 65, anchor="w", text=SUBTITLE, fill=C_SUBTEXT, font=("Segoe UI", 9))

    # ── Sadeleştirilmiş Sol Menü (Hakkında → Ayarlar'a taşındı) ──────────────
    def _build_sidebar(self) -> None:
        items = [("Ana Sayfa", "⌂"), ("Komutlar", "≡"), ("Sohbet", "💬"), ("Sistem", "⚙"), ("Uygulamalar", "⊞"), ("Ayarlar", "✦")]
        self._nav_widgets: dict[str, tuple[int, int, int]] = {}
        x1, y1, x2, _ = self.box_sidebar
        for idx, (label, icon) in enumerate(items):
            ry1 = y1 + 12 + idx * 41
            ry2 = ry1 + 37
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
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2,
               x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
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

    # ── Sistem Monitörü (%85+ Kırmızı Eşik Uyarısı!) ─────────────────────────
    def _build_system_card(self) -> None:
        x1, y1, x2, y2 = self.box_system
        self.canvas.create_text(x1 + 14, y1 + 18, anchor="w", text="SİSTEM BİLGİLERİ", fill=C_GOLD_BRT, font=("Segoe UI Semibold", 9))
        self.canvas.create_line(x1 + 12, y1 + 31, x2 - 12, y1 + 31, fill=C_GOLD_LINE, width=1)
        metrics = [("CPU", C_GOLD_BRT, "cpu"), ("RAM", C_PURPLE, "ram"), ("GPU", C_GREEN, "gpu"), ("DISK", "#FF7A00", "dsk")]
        row_h = max(36, ((y2 - y1) - 42) // 4)
        self._sys_val_ids: dict[str, int] = {}
        self._sys_warn_ids: dict[str, int] = {}
        self._sys_spark_boxes: dict[str, tuple[int, int, int, int, str]] = {}
        for idx, (name, color, key) in enumerate(metrics):
            cy = y1 + 52 + idx * row_h
            self.canvas.create_text(x1 + 14, cy, anchor="w", text=name, fill="#E0D3BC", font=("Segoe UI", 9, "bold"))
            self._sys_val_ids[key] = self.canvas.create_text(x1 + 80, cy, anchor="e", text="0%", fill=C_TEXT, font=("Segoe UI Semibold", 10))
            self._sys_warn_ids[key] = self.canvas.create_oval(x1 + 83, cy - 3, x1 + 89, cy + 3, fill=C_RED, outline="", state="hidden")
            sx1, sy1, sx2, sy2 = x1 + 96, cy - 13, x2 - 14, cy + 13
            self.canvas.create_line(sx1, sy2, sx2, sy2, fill="#2A2419", width=1)
            self._sys_spark_boxes[key] = (sx1, sy1, sx2, sy2, color)

    def _redraw_sparklines(self) -> None:
        self.canvas.delete("spark")
        for key, vals in {"cpu": self._hist_cpu, "ram": self._hist_ram, "gpu": self._hist_gpu, "dsk": self._hist_dsk}.items():
            sx1, sy1, sx2, sy2, base_col = self._sys_spark_boxes[key]
            arr = list(vals)
            if len(arr) < 2:
                continue
            high = arr[-1] >= 85.0
            col = C_RED if high else base_col
            self.canvas.itemconfigure(self._sys_val_ids[key], fill=C_RED if high else C_TEXT)
            self.canvas.itemconfigure(self._sys_warn_ids[key], state="normal" if high else "hidden")
            step = (sx2 - sx1) / (len(arr) - 1)
            pts: list[float] = []
            for i, v in enumerate(arr):
                pts.extend([sx1 + i * step, sy2 - (max(2.0, min(100.0, float(v))) / 100.0) * (sy2 - sy1)])
            self.canvas.create_line(pts, fill=col, width=1.8, smooth=True, tags=("spark",))
            self.canvas.create_oval(pts[-2] - 2.2, pts[-1] - 2.2, pts[-2] + 2.2, pts[-1] + 2.2, fill=col, outline="", tags=("spark",))

    # ── Saat + Sürüm Etiketi ─────────────────────────────────────────────────
    def _build_clock(self) -> None:
        x1, y1, _, _ = self.box_clock
        self._clock_time_id = self.canvas.create_text(x1 + 2, y1 + 24, anchor="w", text="--:--", fill=C_TEXT, font=("Segoe UI Light", 34))
        self._clock_date_id = self.canvas.create_text(x1 + 4, y1 + 58, anchor="w", text="", fill=C_SUBTEXT, font=("Segoe UI", 9))
        self.canvas.create_text(x1 + 4, y1 + 76, anchor="w", text=f"V.E.R.A {APP_VERSION}", fill=C_MUTED_TXT, font=("Segoe UI", 8))

    # ── İşlevsel Konuşma Balonu + Kişilik Modu Seçici ────────────────────────
    def _build_speech_bubble(self) -> None:
        x1, y1, x2, y2 = self.box_bubble
        self._bubble_text_id = self.canvas.create_text(
            x1 + 20, y1 + 35, anchor="w", text="", fill=C_TEXT, font=("Segoe UI", 11), width=(x2 - x1) - 44,
        )
        self._bubble_len = 0

        actions = [
            ("📋 Yanıtı Kopyala",  112, self._copy_last_reply),
            ("🔊 Tekrar Oku",      94,  self._repeat_last_reply),
            ("👁️ Ekranımı İncele", 116, self._capture_and_analyze_screen),
        ]
        bx, by = x1 + 18, y2 - 20
        for idx, (lbl, pw, fn) in enumerate(actions):
            tag = f"bact_{idx}"
            pill = self._create_round_rect(bx, by - 11, bx + pw, by + 11, r=8, fill="#1D170E", outline="#5A4219", width=1, tags=(tag,))
            self.canvas.create_text(bx + pw // 2, by, text=lbl, fill=C_GOLD_BRT, font=("Segoe UI", 8), tags=(tag,))
            self.canvas.tag_bind(tag, "<Button-1>", lambda _e, f=fn: f())
            self.canvas.tag_bind(tag, "<Enter>", lambda _e, r=pill: self.canvas.itemconfigure(r, fill="#2E2212", outline=C_GOLD))
            self.canvas.tag_bind(tag, "<Leave>", lambda _e, r=pill: self.canvas.itemconfigure(r, fill="#1D170E", outline="#5A4219"))
            bx += pw + 8

        # Sağ alt: Kişilik / Mod seçici (Samimi / Profesyonel / Teknik Mentor)
        p_label = PERSONALITIES[self.personality][0]
        p_w = 116
        self._pers_rect = self._create_round_rect(x2 - p_w - 14, by - 11, x2 - 14, by + 11, r=8, fill="#241B0E", outline=C_GOLD, width=1, tags=("pers_pill",))
        self._pers_txt  = self.canvas.create_text(x2 - p_w // 2 - 14, by, text=p_label, fill=C_GOLD_BRT, font=("Segoe UI Semibold", 8), tags=("pers_pill",))
        self.canvas.tag_bind("pers_pill", "<Button-1>", lambda _e: self._cycle_personality())

    def _cycle_personality(self) -> None:
        idx = (PERSONALITY_ORDER.index(self.personality) + 1) % len(PERSONALITY_ORDER)
        new_p = PERSONALITY_ORDER[idx]
        self._cfg["personality"] = new_p
        _save_cfg(self._cfg)
        lbl = PERSONALITIES[new_p][0]
        self.canvas.itemconfigure(self._pers_txt, text=lbl)
        self.show_toast(f"Kişilik modu: {lbl}")
        self._set_avatar_pose("happy", manual_secs=2.5)
        self.engine.reconnect()

    def _copy_last_reply(self) -> None:
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(self._last_vera_reply)
            self.show_toast("📋 Son yanıt panoya kopyalandı")
        except Exception:
            pass

    def _repeat_last_reply(self) -> None:
        self._set_avatar_pose("speaking", manual_secs=4.0)
        self.show_toast("🔊 Son yanıt okunuyor...")
        self.engine.speak_aloud(self._last_vera_reply)

    def _capture_and_analyze_screen(self, custom_prompt: str = "Ekranda gördüklerini kısaca incele ve önemli noktaları Türkçe açıkla.") -> None:
        self.show_toast("👁️ Ekran taranıyor...")
        self._set_avatar_pose("thinking", manual_secs=4.0)
        def _do() -> None:
            try:
                self.root.withdraw()
                self.root.update()
                time.sleep(0.18)
                shot = ImageGrab.grab()
                self.root.deiconify()
                self.root.lift()
                shot.thumbnail((1280, 720), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                shot.convert("RGB").save(buf, format="JPEG", quality=78)
                self.write_log("Sen: 👁️ [Ekran görüntüsü gönderildi]")
                self.engine.send_image(buf.getvalue(), custom_prompt)
            except Exception as exc:
                try:
                    self.root.deiconify()
                except Exception:
                    pass
                self.show_toast(f"Ekran yakalanamadı: {exc}")
        self.root.after(40, _do)

    def _clipboard_assistant(self) -> None:
        clip = self._read_clipboard_safe()
        if not clip:
            self.show_toast("📋 Panoda kopyalanmış metin yok")
            return
        short = clip[:90].replace("\n", " ")
        self.write_log(f"Sen: 📋 [Pano] {short}{'...' if len(clip) > 90 else ''}")
        self._set_avatar_pose("thinking", manual_secs=2.5)
        self.show_toast("📋 Pano metni inceleniyor...")
        self.engine.send_text(f"Kullanıcının panoya kopyaladığı şu metni kısaca özetle veya hata varsa açıkla:\n\n{clip[:2500]}")

    def set_bubble(self, text: str) -> None:
        def _apply() -> None:
            self._bubble_target = text.strip()[:175]
            self._bubble_len = 0
            self._last_bubble_ts = time.time()
        self._safe_ui(_apply)

    # ── Sağ Üst Çoklu Widget (Hava Durumu ↔ Medya ↔ Pomodoro) ────────────────
    def _build_top_multi_widget(self) -> None:
        x1, y1, x2, y2 = self.box_top_widget
        # Sağ üstte küçük geçiş okları ve 3 nokta
        prev_w = self.canvas.create_text(x2 - 56, y1 + 14, text="‹", fill=C_SUBTEXT, font=("Segoe UI", 12, "bold"))
        next_w = self.canvas.create_text(x2 - 14, y1 + 14, text="›", fill=C_SUBTEXT, font=("Segoe UI", 12, "bold"))
        self.canvas.tag_bind(prev_w, "<Button-1>", lambda _e: self._switch_top_widget(-1))
        self.canvas.tag_bind(next_w, "<Button-1>", lambda _e: self._switch_top_widget(1))

        self._w_dots: list[int] = []
        for i in range(3):
            dx = x2 - 43 + i * 9
            dot = self.canvas.create_oval(dx - 2.5, y1 + 12, dx + 2.5, y1 + 17, fill=C_GOLD if i == 0 else C_GOLD_DIM, outline="")
            self.canvas.tag_bind(dot, "<Button-1>", lambda _e, idx=i: self._set_top_widget(idx))
            self._w_dots.append(dot)

        self._render_top_widget_content()

    def _switch_top_widget(self, delta: int) -> None:
        self._set_top_widget((self._widget_idx + delta) % 3)

    def _set_top_widget(self, idx: int) -> None:
        self._widget_idx = idx % 3
        for i, d in enumerate(self._w_dots):
            self.canvas.itemconfigure(d, fill=C_GOLD_BRT if i == self._widget_idx else C_GOLD_DIM)
        self._render_top_widget_content()

    def _render_top_widget_content(self) -> None:
        self.canvas.delete("topw")
        self.canvas.delete("w_icon")
        self.canvas.delete("w_anim")
        x1, y1, x2, y2 = self.box_top_widget

        if self._widget_idx == 0:
            # 1) Hava Durumu
            self._weather_icon_center = (x1 + 50, (y1 + y2) // 2 + 4)
            self._draw_weather_icon(self._weather["icon"])
            tx = x1 + 102
            self._w_city_id = self.canvas.create_text(tx, y1 + 24, anchor="w", text=self._weather["city"], fill="#E8DAC0", font=("Segoe UI", 10), tags=("topw",))
            self._w_temp_id = self.canvas.create_text(tx, y1 + 56, anchor="w", text=self._weather["temp"], fill=C_GOLD_BRT, font=("Segoe UI Light", 26), tags=("topw",))
            self._w_desc_id = self.canvas.create_text(tx, y1 + 84, anchor="w", text=self._weather["desc"], fill=C_TEXT, font=("Segoe UI", 9), tags=("topw",))
            self._w_meta_id = self.canvas.create_text(tx, y1 + 102, anchor="w", text=f"Nem: {self._weather['humidity']}  |  Rüzgar: {self._weather['wind']}", fill=C_SUBTEXT, font=("Segoe UI", 8), tags=("topw",))
        elif self._widget_idx == 1:
            # 2) Medya / Spotify Kontrolü
            self.canvas.create_text(x1 + 16, y1 + 16, anchor="w", text="🎵 MEDYA KONTROLÜ", fill=C_GOLD_BRT, font=("Segoe UI Semibold", 9), tags=("topw",))
            self.canvas.create_text(x1 + 16, y1 + 40, anchor="w", text="Spotify / YouTube / Sistem Medyası", fill=C_SUBTEXT, font=("Segoe UI", 8), tags=("topw",))
            ctrls = [("⏮", "prev"), ("⏯", "play_pause"), ("⏭", "next"), ("🔉", "vol_down"), ("🔊", "vol_up")]
            cx = x1 + 36
            cy = y1 + 80
            for idx, (sym, act) in enumerate(ctrls):
                tag = f"med_{idx}"
                r = self._create_round_rect(cx - 20, cy - 18, cx + 20, cy + 18, r=9, fill="#1B160D", outline="#6B4A14", width=1, tags=("topw", tag))
                self.canvas.create_text(cx, cy, text=sym, fill=C_GOLD_BRT, font=("Segoe UI Emoji", 12), tags=("topw", tag))
                self.canvas.tag_bind(tag, "<Button-1>", lambda _e, a=act: self._media_click(a))
                self.canvas.tag_bind(tag, "<Enter>", lambda _e, rect=r: self.canvas.itemconfigure(rect, fill="#2E2212", outline=C_GOLD))
                self.canvas.tag_bind(tag, "<Leave>", lambda _e, rect=r: self.canvas.itemconfigure(rect, fill="#1B160D", outline="#6B4A14"))
                cx += 54
        else:
            # 3) Pomodoro Odak Sayacı
            self.canvas.create_text(x1 + 16, y1 + 16, anchor="w", text="🍅 POMODORO ODAK", fill=C_GOLD_BRT, font=("Segoe UI Semibold", 9), tags=("topw",))
            mins, secs = divmod(max(0, self._pomo_left), 60)
            self._pomo_time_id = self.canvas.create_text(x1 + 22, y1 + 64, anchor="w", text=f"{mins:02d}:{secs:02d}", fill=C_TEXT, font=("Segoe UI Light", 30), tags=("topw",))
            lbl = "⏸ Duraklat" if self._pomo_running else "▶ Başlat"
            b1 = self._create_round_rect(x2 - 144, y1 + 44, x2 - 66, y1 + 70, r=7, fill=C_GOLD, outline="", tags=("topw", "pomo_go"))
            self.canvas.create_text(x2 - 105, y1 + 57, text=lbl, fill="#090B10", font=("Segoe UI Semibold", 8), tags=("topw", "pomo_go"))
            self.canvas.tag_bind("pomo_go", "<Button-1>", lambda _e: self._toggle_pomodoro())
            self._create_round_rect(x2 - 60, y1 + 44, x2 - 14, y1 + 70, r=7, fill="#1D170E", outline="#6B4A14", width=1, tags=("topw", "pomo_rst"))
            self.canvas.create_text(x2 - 37, y1 + 57, text="↺", fill=C_GOLD_BRT, font=("Segoe UI", 10), tags=("topw", "pomo_rst"))
            self.canvas.tag_bind("pomo_rst", "<Button-1>", lambda _e: self._reset_pomodoro())
            self.canvas.create_text(x2 - 144, y1 + 88, anchor="w", text="25 dk odak · bitince sesli uyarı", fill=C_SUBTEXT, font=("Segoe UI", 8), tags=("topw",))

    def _media_click(self, action: str) -> None:
        msg = send_media_key(action)
        self.show_toast(f"🎵 {msg}")

    def start_pomodoro(self, minutes: int = 25) -> None:
        def _start() -> None:
            self._pomo_total = max(60, int(minutes) * 60)
            self._pomo_left = self._pomo_total
            self._pomo_running = True
            self._pomo_last_tick = time.time()
            self._set_top_widget(2)
            self.show_toast(f"🍅 {minutes} dakikalık Pomodoro başladı!")
        self._safe_ui(_start)

    def _toggle_pomodoro(self) -> None:
        self._pomo_running = not self._pomo_running
        self._pomo_last_tick = time.time()
        self._render_top_widget_content()

    def _reset_pomodoro(self) -> None:
        self._pomo_running = False
        self._pomo_left = self._pomo_total
        self._render_top_widget_content()

    def _draw_weather_icon(self, kind: str) -> None:
        self._weather_kind = kind
        self.canvas.delete("w_icon")
        if self._widget_idx != 0 or kind == "sun":
            return
        cx, cy = self._weather_icon_center
        for box in ((cx - 22, cy - 10, cx - 2, cy + 8), (cx - 12, cy - 20, cx + 14, cy + 6), (cx + 4, cy - 10, cx + 22, cy + 8)):
            self.canvas.create_oval(*box, outline=C_GOLD_BRT, width=2, tags=("w_icon",))
        self.canvas.create_line(cx - 14, cy + 8, cx + 14, cy + 8, fill=C_GOLD_BRT, width=2, tags=("w_icon",))

    def _animate_weather_icon(self) -> None:
        self.canvas.delete("w_anim")
        if self._widget_idx != 0:
            return
        cx, cy = self._weather_icon_center
        kind = getattr(self, "_weather_kind", "partly")
        t = self._anim_tick
        if kind == "sun":
            r = 13 + math.sin(t * 0.08) * 1.2
            self.canvas.create_oval(cx - r, cy - r, cx + r, cy + r, outline=C_GOLD_BRT, width=2, tags=("w_anim",))
            for i in range(8):
                ang = math.radians(i * 45 + t * 1.2)
                self.canvas.create_line(cx + math.cos(ang) * 18, cy + math.sin(ang) * 18, cx + math.cos(ang) * 25, cy + math.sin(ang) * 25, fill=C_GOLD, width=2, capstyle="round", tags=("w_anim",))
        elif kind in ("rain", "storm"):
            for j, dx in enumerate((-10, 0, 10)):
                off = (t * 0.9 + j * 6) % 14
                self.canvas.create_line(cx + dx, cy + 11 + off, cx + dx - 2, cy + 16 + off, fill=C_GOLD, width=2, capstyle="round", tags=("w_anim",))
        elif kind == "snow":
            for j, dx in enumerate((-10, 0, 10)):
                off = (t * 0.5 + j * 5) % 14
                x = cx + dx + math.sin(t * 0.1 + j) * 2
                self.canvas.create_oval(x - 2, cy + 12 + off, x + 2, cy + 16 + off, fill=C_GOLD_BRT, outline="", tags=("w_anim",))

    def _fetch_weather_bg(self) -> None:
        city = str(self._cfg.get("city", "İstanbul") or "İstanbul").strip()
        try:
            geo = requests.get("https://geocoding-api.open-meteo.com/v1/search", params={"name": city, "count": 1, "language": "tr", "format": "json"}, timeout=8)
            geo.raise_for_status()
            results = geo.json().get("results") or []
            if not results:
                return
            lat, lon = results[0]["latitude"], results[0]["longitude"]
            fc = requests.get("https://api.open-meteo.com/v1/forecast", params={
                "latitude": lat, "longitude": lon,
                "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code", "timezone": "auto",
            }, timeout=8)
            fc.raise_for_status()
            cur = fc.json().get("current") or {}
            desc, icon = WMO_TR.get(int(cur.get("weather_code", 0)), ("Parçalı Bulutlu", "partly"))
            self._weather = {
                "city": results[0].get("name") or city,
                "temp": f"{round(float(cur.get('temperature_2m', 17)))}°",
                "desc": desc,
                "humidity": f"{round(float(cur.get('relative_humidity_2m', 60)))}%",
                "wind": f"{round(float(cur.get('wind_speed_10m', 10)))} km/s",
                "icon": icon,
            }
            self._safe_ui(lambda: self._render_top_widget_content() if self._widget_idx == 0 else None)
        except Exception:
            pass

    # ── Ferah Sohbet Kartı (Tek Giriş Kutusu + Durum Rozeti + Hızlı Ses Seçici)
    def _build_chat_card(self) -> None:
        x1, y1, x2, y2 = self.box_chat
        self.canvas.create_text(x1 + 14, y1 + 18, anchor="w", text="V.E.R.A SOHBET", fill=C_GOLD_BRT, font=("Segoe UI Semibold", 9))

        # Tıklanabilir Durum Rozeti + Hızlı Ses Seçici (örn. 🟢 Canlı · Kore ▾)
        bx1, bx2 = x2 - 148, x2 - 38
        self._badge_rect = self._create_round_rect(bx1, y1 + 7, bx2, y1 + 27, r=8, fill="#19160E", outline="#5A4219", width=1, tags=("voice_badge",))
        self._badge_dot  = self.canvas.create_oval(bx1 + 8, y1 + 14, bx1 + 14, y1 + 20, fill=C_GREEN if self._live_connected else C_GOLD, outline="", tags=("voice_badge",))
        self._badge_txt  = self.canvas.create_text(bx1 + 20, y1 + 17, anchor="w", text=f"{self._status_label} ▾", fill=C_TEXT, font=("Segoe UI", 8), tags=("voice_badge",))
        self.canvas.tag_bind("voice_badge", "<Button-1>", self._open_quick_voice_menu)
        self.canvas.tag_bind("voice_badge", "<Enter>", lambda _e: self.canvas.itemconfigure(self._badge_rect, outline=C_GOLD_BRT))
        self.canvas.tag_bind("voice_badge", "<Leave>", lambda _e: self.canvas.itemconfigure(self._badge_rect, outline="#5A4219"))

        exp = self.canvas.create_text(x2 - 20, y1 + 17, text="▢", fill=C_SUBTEXT, font=("Segoe UI", 10))
        self.canvas.tag_bind(exp, "<Button-1>", lambda _e: self._select_tab("Sohbet"))
        self.canvas.create_line(x1 + 12, y1 + 32, x2 - 12, y1 + 32, fill=C_GOLD_LINE, width=1)

        # Çift metin kutusu kaldırıldı — tüm alan sohbet mesajlarına ait!
        self._chat_text = tk.Text(
            self.root, bg="#0F1118", fg=C_TEXT, insertbackground=C_GOLD, relief="flat", bd=0,
            highlightthickness=0, wrap="word", font=("Segoe UI", 9), padx=8, pady=6, cursor="arrow", state="disabled",
        )
        self._chat_text.tag_configure("user_lbl", foreground=C_GOLD_BRT, font=("Segoe UI Semibold", 9))
        self._chat_text.tag_configure("bot_lbl", foreground=C_GOLD, font=("Segoe UI Semibold", 9))
        self._chat_text.tag_configure("err_lbl", foreground=C_RED, font=("Segoe UI Semibold", 9))
        self._chat_text.tag_configure("body", foreground=C_TEXT, font=("Segoe UI", 9))
        self.canvas.create_window(x1 + 10, y1 + 37, anchor="nw", width=(x2 - x1) - 20, height=(y2 - y1) - 47, window=self._chat_text)

    def _open_quick_voice_menu(self, event: tk.Event) -> None:
        menu = tk.Menu(self.root, tearoff=0, bg="#14161F", fg=C_TEXT, activebackground="#2E2212", activeforeground=C_GOLD_BRT, bd=0)
        for code, desc in FEMALE_VOICES:
            mark = "● " if code == self.selected_voice else "   "
            menu.add_command(label=f"{mark}{desc}", command=lambda c=code: self._on_select_voice(c))
        menu.add_separator()
        for pk in PERSONALITY_ORDER:
            lbl = PERSONALITIES[pk][0]
            mark = "● " if pk == self.personality else "   "
            menu.add_command(label=f"{mark}Mod: {lbl}", command=lambda p=pk: self._set_personality(p))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _set_personality(self, pkey: str) -> None:
        if pkey not in PERSONALITIES:
            return
        self._cfg["personality"] = pkey
        _save_cfg(self._cfg)
        lbl = PERSONALITIES[pkey][0]
        self.canvas.itemconfigure(self._pers_txt, text=lbl)
        self.show_toast(f"Kişilik modu: {lbl}")
        self.engine.reconnect()

    def set_connection_status(self, connected: bool, label: str) -> None:
        def _apply() -> None:
            self._live_connected = connected
            self._status_label = label
            self.canvas.itemconfigure(self._badge_dot, fill=C_GREEN if connected else C_GOLD)
            self.canvas.itemconfigure(self._badge_txt, text=f"{label} ▾")
        self._safe_ui(_apply)

    def _clear_chat(self) -> None:
        self._chat_history.clear()
        self._chat_text.configure(state="normal")
        self._chat_text.delete("1.0", "end")
        self._chat_text.configure(state="disabled")
        self.show_toast("🧹 Sohbet temizlendi")

    def _append_chat_widget(self, sender: str, msg: str) -> None:
        self._chat_text.configure(state="normal")
        if sender == "Sen":
            self._chat_text.insert("end", "Sen: ", "user_lbl")
            self._chat_text.insert("end", f"{msg}\n\n", "body")
        elif sender == "ERR":
            self._chat_text.insert("end", f"⚠ {msg}\n\n", "err_lbl")
        else:
            self._chat_text.insert("end", "Vera: ", "bot_lbl")
            self._chat_text.insert("end", f"{msg}\n\n", "body")
        self._chat_text.see("end")
        self._chat_text.configure(state="disabled")

    # ── Hızlı Komutlar ───────────────────────────────────────────────────────
    def _build_quick_commands(self) -> None:
        x1, y1, x2, y2 = self.box_quick
        self.canvas.create_text(x1 + 14, y1 + 16, anchor="w", text="HIZLI KOMUTLAR", fill=C_GOLD_BRT, font=("Segoe UI Semibold", 9))
        commands = [
            ("Spotify Aç", "#1DB954", "♫", lambda: self._run_app("spotify")),
            ("YouTube Aç", "#FF2E2E", "▶", lambda: self._run_app("youtube")),
            ("Discord Aç", "#5865F2", "◈", lambda: self._run_app("discord")),
            ("Netflix Aç", "#E50914", "N", lambda: self._run_app("netflix")),
            ("Hava Durumu", C_GOLD, "☁", self._quick_weather),
            ("Not Defteri", "#94A3B8", "✎", lambda: self._run_app("notepad")),
        ]
        row_h = max(27, ((y2 - y1) - 34) // len(commands))
        for idx, (label, badge, sym, action) in enumerate(commands):
            ry1 = y1 + 28 + idx * row_h
            ry2 = ry1 + row_h - 4
            cy = (ry1 + ry2) // 2
            tag = f"qcmd_{idx}"
            rect = self._create_round_rect(x1 + 12, ry1, x2 - 12, ry2, r=7, fill="#14161F", outline="#382C18", width=1, tags=(tag,))
            self.canvas.create_oval(x1 + 20, cy - 8, x1 + 36, cy + 8, fill=badge, outline="", tags=(tag,))
            self.canvas.create_text(x1 + 28, cy, text=sym, fill="#FFFFFF", font=("Segoe UI", 8, "bold"), tags=(tag,))
            self.canvas.create_text(x1 + 46, cy, anchor="w", text=label, fill=C_TEXT, font=("Segoe UI", 9), tags=(tag,))
            self.canvas.create_text(x2 - 22, cy, text="›", fill=C_SUBTEXT, font=("Segoe UI", 12), tags=(tag,))
            self.canvas.tag_bind(tag, "<Button-1>", lambda _e, fn=action, lbl=label: self._run_quick(lbl, fn))
            self.canvas.tag_bind(tag, "<Enter>", lambda _e, r=rect: self.canvas.itemconfigure(r, fill="#241D12", outline=C_GOLD))
            self.canvas.tag_bind(tag, "<Leave>", lambda _e, r=rect: self.canvas.itemconfigure(r, fill="#14161F", outline="#382C18"))

    def _run_quick(self, label: str, fn: Callable[[], None]) -> None:
        self.write_log(f"Sen: {label}")
        self._set_avatar_pose("happy", manual_secs=2.8)
        threading.Thread(target=fn, daemon=True).start()

    def _run_app(self, app_key: str) -> None:
        self.write_log(f"VERA: {open_desktop_app(app_key)}")

    def _quick_weather(self) -> None:
        self._fetch_weather_bg()
        w = self._weather
        self.write_log(f"VERA: {w['city']} şu an {w['temp']}, {w['desc']} (Nem: {w['humidity']}, Rüzgar: {w['wind']}).")

    # ── Sadeleştirilmiş Alt Dock (PTT + Vision + Pano + Temizle + Durum Ekolayzırı)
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

        # Sol tık: Sürekli modda sustur/aç, Bas-Konuş modunda basılı tutarak konuş! Sağ tık: Mod menüsü!
        self.canvas.tag_bind("mic_btn", "<ButtonPress-1>", self._on_mic_press)
        self.canvas.tag_bind("mic_btn", "<ButtonRelease-1>", self._on_mic_release)
        self.canvas.tag_bind("mic_btn", "<Button-3>", self._open_mic_mode_menu)

        # Bas-Konuş / Sürekli Dinle hızlı geçiş rozeti
        ptt_lbl = "Bas-Konuş" if self._cfg.get("push_to_talk", False) else "Sürekli"
        self._ptt_txt = self.canvas.create_text(mx + 64, cy, text=ptt_lbl, fill=C_SUBTEXT, font=("Segoe UI", 8), tags=("ptt_pill",))
        self.canvas.tag_bind("ptt_pill", "<Button-1>", lambda _e: self._toggle_ptt_mode())

        # Tekrarsız hızlı aksiyon ikonları (Çark kaldırıldı!)
        dock_icons = [
            ("⊞", lambda: self._select_tab("Uygulamalar")),
            ("📸", self._capture_and_analyze_screen),
            ("📋", self._clipboard_assistant),
            ("🧹", self._clear_chat),
            ("⛶", self._toggle_fullscreen),
        ]
        ix = mx + 114
        for sym, fn in dock_icons:
            ic = self.canvas.create_text(ix, cy, text=sym, fill=C_GOLD, font=("Segoe UI Emoji", 13))
            self.canvas.tag_bind(ic, "<Button-1>", lambda _e, f=fn: f())
            self.canvas.tag_bind(ic, "<Enter>", lambda _e, i=ic: self.canvas.itemconfigure(i, fill="#FFFFFF"))
            self.canvas.tag_bind(ic, "<Leave>", lambda _e, i=ic: self.canvas.itemconfigure(i, fill=C_GOLD))
            ix += 38

        cmd_x1, cmd_x2 = ix + 10, x2 - 280
        self._create_round_rect(cmd_x1, cy - 20, cmd_x2, cy + 20, r=10, fill="#0D0F16", outline="#63481A", width=1.2)
        ph = "V.E.R.A'ya bir şey sor, '25 dk odaklan' veya 'not al: ...' yaz..."
        self._cmd_entry = tk.Entry(self.root, bg="#0D0F16", fg=C_TEXT, insertbackground=C_GOLD_BRT, relief="flat", bd=0, highlightthickness=0, font=("Segoe UI", 10))
        self._setup_placeholder(self._cmd_entry, ph)
        self._cmd_entry.bind("<Return>", lambda _e: self._submit_entry(self._cmd_entry, ph))
        self.canvas.create_window(cmd_x1 + 14, cy - 12, anchor="nw", width=(cmd_x2 - cmd_x1) - 56, height=24, window=self._cmd_entry)
        cmd_send = self.canvas.create_text(cmd_x2 - 22, cy, text="➤", fill=C_GOLD_BRT, font=("Segoe UI", 13))
        self.canvas.tag_bind(cmd_send, "<Button-1>", lambda _e: self._submit_entry(self._cmd_entry, ph))

        # Sağ alt: Durum göstergesi + 16-bar renk kodlu ekolayzır + enerji küresi
        self._wave_box = (cmd_x2 + 20, cy - 20, x2 - 8, cy + 24)
        self._orb_center = (x2 - 32, cy + 2)
        self._state_lbl_id = self.canvas.create_text(cmd_x2 + 24, cy - 24, anchor="w", text="● Dinliyor", fill=C_GOLD_BRT, font=("Segoe UI Semibold", 8))

    def _on_mic_press(self, _e: tk.Event) -> None:
        if self.engine.push_to_talk:
            self.muted = False
            self.engine.muted = False
            self.engine.ptt_active = True
            self.set_state("LISTENING")
            self._set_avatar_pose("listening", manual_secs=2.0)
            self.show_toast("🎙️ Konuşun (bırakınca gönderilir)...", duration=1.5)
        else:
            self._toggle_mic()

    def _on_mic_release(self, _e: tk.Event) -> None:
        if self.engine.push_to_talk and self.engine.ptt_active:
            self.engine.ptt_active = False
            self.set_state("THINKING")

    def _open_mic_mode_menu(self, event: tk.Event) -> None:
        menu = tk.Menu(self.root, tearoff=0, bg="#14161F", fg=C_TEXT, activebackground="#2E2212", activeforeground=C_GOLD_BRT, bd=0)
        menu.add_command(label=("● " if not self.engine.push_to_talk else "   ") + "Sürekli Dinle (Barge-in)", command=lambda: self._set_ptt(False))
        menu.add_command(label=("● " if self.engine.push_to_talk else "   ") + "Bas-Konuş (Push-to-Talk)", command=lambda: self._set_ptt(True))
        menu.add_separator()
        menu.add_command(label="Mikrofonu Aç / Kapat", command=self._toggle_mic)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _toggle_ptt_mode(self) -> None:
        self._set_ptt(not self.engine.push_to_talk)

    def _set_ptt(self, enabled: bool) -> None:
        self.engine.push_to_talk = bool(enabled)
        self.engine.ptt_active = False
        self._cfg["push_to_talk"] = bool(enabled)
        _save_cfg(self._cfg)
        self.canvas.itemconfigure(self._ptt_txt, text="Bas-Konuş" if enabled else "Sürekli")
        self.show_toast("🔘 Bas-Konuş modu aktif (mikrofona basılı tut)" if enabled else "🎙️ Sürekli Dinleme + Konuşmayı Bölme aktif")

    def _toggle_mic(self) -> None:
        self.muted = not self.muted
        self.engine.muted = self.muted
        if self.muted:
            self.set_state("MUTED")
            self.show_toast("🔇 Mikrofon sessize alındı")
        else:
            self.set_state("LISTENING")
            self._set_avatar_pose("listening", manual_secs=2.0)
            self.show_toast("🎙️ Mikrofon açıldı — Dinliyorum")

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
        self._set_avatar_pose("thinking", manual_secs=1.5)
        self.engine.send_text(txt)

    # ── İkincil Sekmeler (Sohbet = Derin Çalışma Alanı!) ─────────────────────
    def _close_overlay(self) -> None:
        self._deep_chat_text = None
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
        title = "DERİN ÇALIŞMA & SOHBET" if tab == "Sohbet" else tab.upper()
        tk.Label(hdr, text=title, bg="#161922", fg=C_GOLD_BRT, font=("Segoe UI Semibold", 11)).pack(side="left", padx=16)
        tk.Button(hdr, text="✕ Ana Sayfa", bg="#261E11", fg=C_GOLD_BRT, activebackground="#382B16", activeforeground="#FFFFFF",
                  relief="flat", bd=0, padx=12, pady=4, font=("Segoe UI", 9), cursor="hand2",
                  command=lambda: self._select_tab("Ana Sayfa")).pack(side="right", padx=12, pady=8)
        body = tk.Frame(frame, bg="#101219")
        body.pack(fill="both", expand=True, padx=14, pady=10)
        {
            "Komutlar": self._fill_commands_tab,
            "Sohbet": self._fill_deep_work_tab,
            "Sistem": self._fill_system_tab,
            "Uygulamalar": self._fill_apps_tab,
            "Ayarlar": self._fill_settings_tab,
        }[tab](body)

    def _fill_deep_work_tab(self, parent: tk.Frame) -> None:
        """Geniş Derin Çalışma Alanı: Arama, Kod Blokları, Dosya/Görsel Yükleme & Pano İnceleme."""
        top = tk.Frame(parent, bg="#101219")
        top.pack(fill="x", pady=(0, 8))
        search_var = tk.StringVar()
        tk.Label(top, text="🔍", bg="#101219", fg=C_SUBTEXT, font=("Segoe UI", 10)).pack(side="left")
        tk.Entry(top, textvariable=search_var, bg="#0B0D13", fg=C_TEXT, insertbackground=C_GOLD, relief="flat",
                 font=("Segoe UI", 9), width=26).pack(side="left", ipady=4, padx=(4, 10))
        tk.Button(top, text="📎 Dosya / Görsel Ekle", bg="#1F1A11", fg=C_GOLD_BRT, relief="flat", padx=10, pady=4,
                  font=("Segoe UI", 8), cursor="hand2", command=self._upload_file_to_vera).pack(side="left", padx=4)
        tk.Button(top, text="📋 Panodan İncele", bg="#1F1A11", fg=C_GOLD_BRT, relief="flat", padx=10, pady=4,
                  font=("Segoe UI", 8), cursor="hand2", command=self._clipboard_assistant).pack(side="left", padx=4)

        txt = tk.Text(parent, bg="#0B0D13", fg=C_TEXT, relief="flat", bd=0, wrap="word", font=("Segoe UI", 10), padx=12, pady=10)
        txt.tag_configure("u", foreground=C_GOLD_BRT, font=("Segoe UI Semibold", 10))
        txt.tag_configure("b", foreground=C_CYAN, font=("Segoe UI Semibold", 10))
        txt.tag_configure("code", foreground="#E2E8F0", background="#151B28", font=("Consolas", 9))
        txt.pack(fill="both", expand=True)
        self._deep_chat_text = txt

        def _render_filtered(*_a: Any) -> None:
            q = search_var.get().strip().lower()
            txt.configure(state="normal")
            txt.delete("1.0", "end")
            for s, m in self._chat_history:
                if q and q not in m.lower() and q not in s.lower():
                    continue
                txt.insert("end", f"{s}: ", "u" if s == "Sen" else "b")
                # ```kod``` bloklarını ayrı monospace stilde vurgula
                parts = re.split(r"(```[\s\S]*?```)", m)
                for part in parts:
                    if part.startswith("```") and part.endswith("```"):
                        code_body = part[3:-3].strip()
                        txt.insert("end", f"\n{code_body}\n", "code")
                    else:
                        txt.insert("end", part)
                txt.insert("end", "\n\n")
            txt.configure(state="disabled")
            txt.see("end")

        search_var.trace_add("write", _render_filtered)
        _render_filtered()

        # Alt çok satırlı derin çalışma girişi
        bot = tk.Frame(parent, bg="#101219")
        bot.pack(fill="x", pady=(8, 0))
        inp = tk.Text(bot, height=3, bg="#0B0D13", fg=C_TEXT, insertbackground=C_GOLD_BRT, relief="flat", font=("Segoe UI", 10), padx=8, pady=6)
        inp.pack(side="left", fill="x", expand=True, padx=(0, 8))

        def _send_deep() -> None:
            val = inp.get("1.0", "end").strip()
            if not val:
                return
            inp.delete("1.0", "end")
            self.write_log(f"Sen: {val}")
            self.engine.send_text(val)
            _render_filtered()

        tk.Button(bot, text="Gönder ➤", bg=C_GOLD, fg="#0A0C10", relief="flat", padx=16, pady=12,
                  font=("Segoe UI Semibold", 9), cursor="hand2", command=_send_deep).pack(side="right")

    def _upload_file_to_vera(self) -> None:
        p = filedialog.askopenfilename(title="Dosya veya Görsel Seç", filetypes=[
            ("Desteklenen Dosyalar", "*.png *.jpg *.jpeg *.webp *.txt *.py *.md *.json *.js *.html *.css"),
            ("Tüm Dosyalar", "*.*"),
        ])
        if not p:
            return
        fp = Path(p)
        ext = fp.suffix.lower()
        if ext in (".png", ".jpg", ".jpeg", ".webp"):
            try:
                im = Image.open(fp).convert("RGB")
                im.thumbnail((1280, 720), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                im.save(buf, format="JPEG", quality=82)
                self.write_log(f"Sen: 📎 [Görsel: {fp.name}]")
                self.engine.send_image(buf.getvalue(), f"Yüklenen '{fp.name}' görselini detaylı incele ve Türkçe açıkla.")
                self.show_toast(f"📎 {fp.name} gönderildi")
            except Exception as exc:
                self.show_toast(f"Görsel okunamadı: {exc}")
        else:
            try:
                content = fp.read_text(encoding="utf-8", errors="ignore")[:4000]
                self.write_log(f"Sen: 📎 [Dosya: {fp.name}]")
                self.engine.send_text(f"Yüklenen '{fp.name}' dosyasını incele ve özetle:\n\n{content}")
                self.show_toast(f"📎 {fp.name} gönderildi")
            except Exception as exc:
                self.show_toast(f"Dosya okunamadı: {exc}")

    def _fill_commands_tab(self, parent: tk.Frame) -> None:
        cmds = [
            ("🍅 25 dk Pomodoro", "25 dakikalık odaklanma başlat"),
            ("📋 Panoyu Özetle",  "__CLIP__"),
            ("👁️ Ekranımı İncele", "__VISION__"),
            ("🎵 Spotify Aç",     "Spotify aç"),
            ("◈ Discord Aç",      "Discord aç"),
            ("▶ YouTube Aç",      "YouTube aç"),
            ("🔊 Sesi Artır",     "sesi artır"),
            ("📝 Hızlı Not Al",   "not al: Bugünkü görevleri kontrol et"),
        ]
        grid = tk.Frame(parent, bg="#101219")
        grid.pack(fill="both", expand=True)
        for i, (title, prompt) in enumerate(cmds):
            r, c = divmod(i, 2)
            def _act(pr: str = prompt) -> None:
                self._select_tab("Ana Sayfa")
                if pr == "__CLIP__":
                    self._clipboard_assistant()
                elif pr == "__VISION__":
                    self._capture_and_analyze_screen()
                else:
                    self.write_log(f"Sen: {pr}")
                    self.engine.send_text(pr)
            tk.Button(grid, text=f"{title}\n{prompt if not prompt.startswith('__') else 'Tek tıkla çalıştır'}",
                      bg="#171A24", fg=C_TEXT, activebackground="#292113", activeforeground="#FFFFFF",
                      relief="flat", bd=0, padx=14, pady=12, justify="left", anchor="w", font=("Segoe UI", 10),
                      cursor="hand2", command=_act).grid(row=r, column=c, sticky="nsew", padx=6, pady=6)
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

    def _fill_system_tab(self, parent: tk.Frame) -> None:
        vm = psutil.virtual_memory()
        dk = psutil.disk_usage(os.path.abspath(os.sep))
        batt = psutil.sensors_battery()
        batt_txt = f"%{batt.percent:.0f} ({'Şarjda' if batt.power_plugged else 'Pilde'})" if batt else "Masaüstü / Pil Yok"
        for k, v in [
            ("İşlemci (CPU)", f"%{psutil.cpu_percent(interval=None):.0f} ({psutil.cpu_count(logical=True)} çekirdek)"),
            ("Bellek (RAM)",  f"%{vm.percent:.0f} ({vm.used/(1024**3):.1f} / {vm.total/(1024**3):.1f} GB)"),
            ("Grafik (GPU)",  f"%{self._gpu_pct_cache:.0f}"),
            ("Disk Alanı",    f"%{dk.percent:.0f} ({dk.used/(1024**3):.0f} / {dk.total/(1024**3):.0f} GB)"),
            ("Pil Durumu",    batt_txt),
            ("Aktif Ses / Mod", f"{self.selected_voice} · {PERSONALITIES[self.personality][0]}"),
            ("Karakter Görünümü", SKINS[self._skin]),
        ]:
            card = tk.Frame(parent, bg="#171A24", padx=14, pady=9)
            card.pack(fill="x", pady=4)
            tk.Label(card, text=k, bg="#171A24", fg=C_GOLD_BRT, font=("Segoe UI Semibold", 10)).pack(side="left")
            tk.Label(card, text=v, bg="#171A24", fg=C_TEXT, font=("Segoe UI", 10)).pack(side="right")

    def _fill_apps_tab(self, parent: tk.Frame) -> None:
        apps = [("Spotify", "spotify"), ("YouTube", "youtube"), ("Discord", "discord"), ("Netflix", "netflix"),
                ("Google Chrome", "chrome"), ("Not Defteri", "notepad"), ("Hesap Makinesi", "calc"), ("Görev Yönet.", "taskmgr")]
        grid = tk.Frame(parent, bg="#101219")
        grid.pack(fill="both", expand=True)
        for i, (name, key) in enumerate(apps):
            r, c = divmod(i, 2)
            tk.Button(grid, text=name, bg="#171A24", fg=C_TEXT, activebackground="#362814", activeforeground="#FFFFFF",
                      relief="flat", bd=0, pady=14, font=("Segoe UI Semibold", 10), cursor="hand2",
                      command=lambda n=name, k=key: self._run_quick(f"{n} Aç", lambda: self._run_app(k))
                      ).grid(row=r, column=c, sticky="nsew", padx=6, pady=6)
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

    def _fill_settings_tab(self, parent: tk.Frame) -> None:
        canvas = tk.Canvas(parent, bg="#101219", highlightthickness=0, bd=0)
        sb = tk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg="#101219")
        inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        win = canvas.create_window(0, 0, anchor="nw", window=inner)
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win, width=e.width))
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        p = inner

        def hdr(text: str) -> None:
            tk.Label(p, text=text, bg="#101219", fg=C_GOLD_BRT, font=("Segoe UI Semibold", 10)).pack(anchor="w", pady=(10, 4))

        # 1) API Anahtarı
        hdr("Gemini API Anahtarı (Bağımsız Ses & Vision)")
        row_api = tk.Frame(p, bg="#101219")
        row_api.pack(fill="x")
        api_var = tk.StringVar(value=self.api_key)
        api_ent = tk.Entry(row_api, textvariable=api_var, show="•", bg="#0B0D13", fg=C_TEXT, insertbackground=C_GOLD, relief="flat", font=("Segoe UI", 10))
        api_ent.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))
        if not self.api_key:
            api_ent.focus_set()

        def _save_api() -> None:
            self._cfg["gemini_api_key"] = api_var.get().strip()
            _save_cfg(self._cfg)
            self._build_onboarding_banner()
            self.engine.reconnect()
            self.show_toast("🔑 API anahtarı kaydedildi, bağlanıyor...")

        tk.Button(row_api, text="Kaydet & Bağlan", bg=C_GOLD, fg="#0A0C10", relief="flat", padx=12, pady=6,
                  font=("Segoe UI Semibold", 9), cursor="hand2", command=_save_api).pack(side="right")
        link = tk.Label(p, text="🔑 Ücretsiz Gemini API Anahtarı Al (aistudio.google.com/apikey)", bg="#101219", fg=C_GOLD, font=("Segoe UI", 8, "underline"), cursor="hand2")
        link.pack(anchor="w", pady=(2, 0))
        link.bind("<Button-1>", lambda _e: webbrowser.open("https://aistudio.google.com/apikey"))

        # 2) Karakter Görünümü (Siber / Gündelik Hoodie)
        hdr("Karakter Görünümü (V.E.R.A Tasvirleri)")
        skin_var = tk.StringVar(value=self._skin)
        row_skin = tk.Frame(p, bg="#101219")
        row_skin.pack(fill="x")
        for code, desc in SKINS.items():
            tk.Radiobutton(row_skin, text=desc, variable=skin_var, value=code, bg="#101219", fg=C_TEXT, selectcolor="#2A2010",
                           activebackground="#101219", activeforeground=C_GOLD_BRT, font=("Segoe UI", 9),
                           command=lambda c=code: self._on_select_skin(c)).pack(side="left", padx=(0, 16))

        # 3) Ses Profili
        hdr_v = tk.Frame(p, bg="#101219")
        hdr_v.pack(fill="x", pady=(10, 4))
        tk.Label(hdr_v, text="Ses Profili (Seçince 'Merhaba!' der)", bg="#101219", fg=C_GOLD_BRT, font=("Segoe UI Semibold", 10)).pack(side="left")
        tk.Button(hdr_v, text="🔊 Sesi Dinle", bg="#261E11", fg=C_GOLD_BRT, relief="flat", padx=10, pady=2, font=("Segoe UI", 8),
                  cursor="hand2", command=lambda: self._preview_voice(self.selected_voice)).pack(side="right")
        voice_var = tk.StringVar(value=self.selected_voice)
        for code, desc in FEMALE_VOICES:
            tk.Radiobutton(p, text=desc, variable=voice_var, value=code, bg="#101219", fg=C_TEXT, selectcolor="#2A2010",
                           activebackground="#101219", activeforeground=C_GOLD_BRT, font=("Segoe UI", 9),
                           command=lambda c=code: self._on_select_voice(c)).pack(anchor="w", pady=1)

        # 4) Ses Modu & Animasyonlar
        hdr("Mikrofon & Animasyonlar")
        ptt_var = tk.BooleanVar(value=bool(self._cfg.get("push_to_talk", False)))
        part_var = tk.BooleanVar(value=bool(self._cfg.get("particles", True)))
        idle_var = tk.BooleanVar(value=bool(self._cfg.get("idle_moves", True)))
        tk.Checkbutton(p, text="Bas-Konuş (Push-to-Talk) modu (arka plan gürültüsü önleme)", variable=ptt_var,
                       bg="#101219", fg=C_TEXT, selectcolor="#2A2010", activebackground="#101219", activeforeground=C_GOLD_BRT,
                       font=("Segoe UI", 9), command=lambda: self._set_ptt(ptt_var.get())).pack(anchor="w")
        tk.Checkbutton(p, text="Hologram, parıltı & altın parçacık efektleri", variable=part_var,
                       bg="#101219", fg=C_TEXT, selectcolor="#2A2010", activebackground="#101219", activeforeground=C_GOLD_BRT,
                       font=("Segoe UI", 9), command=lambda: self._set_flag("particles", part_var.get())).pack(anchor="w")
        tk.Checkbutton(p, text="Boştayken kendiliğinden canlı ifadeler (gülümseme, düşünme)", variable=idle_var,
                       bg="#101219", fg=C_TEXT, selectcolor="#2A2010", activebackground="#101219", activeforeground=C_GOLD_BRT,
                       font=("Segoe UI", 9), command=lambda: self._set_flag("idle_moves", idle_var.get())).pack(anchor="w")

        # 5) Şehir
        hdr("Hava Durumu Şehri")
        row_city = tk.Frame(p, bg="#101219")
        row_city.pack(fill="x")
        city_var = tk.StringVar(value=str(self._cfg.get("city", "İstanbul")))
        tk.Entry(row_city, textvariable=city_var, bg="#0B0D13", fg=C_TEXT, insertbackground=C_GOLD, relief="flat", font=("Segoe UI", 10)).pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))

        def _save_city() -> None:
            self._cfg["city"] = city_var.get().strip() or "İstanbul"
            _save_cfg(self._cfg)
            threading.Thread(target=self._fetch_weather_bg, daemon=True).start()
            self.show_toast(f"🌤️ Şehir güncellendi: {self._cfg['city']}")

        tk.Button(row_city, text="Kaydet", bg=C_GOLD, fg="#0A0C10", relief="flat", padx=14, pady=6, font=("Segoe UI Semibold", 9), cursor="hand2", command=_save_city).pack(side="right")

        # 6) Hakkında (Sadeleştirme gereği Ayarlar altına taşındı)
        hdr(f"Hakkında — V.E.R.A {APP_VERSION}")
        tk.Label(p, text="Bağımsız Kişisel Yapay Zekâ Asistanı · Gemini Live Ses + Vision + Çevrimdışı Komutlar.",
                 bg="#101219", fg=C_SUBTEXT, font=("Segoe UI", 8)).pack(anchor="w", pady=(0, 12))

    def _set_flag(self, key: str, value: bool) -> None:
        self._cfg[key] = bool(value)
        _save_cfg(self._cfg)
        if key == "particles" and not value:
            for tag in ("fx_particle", "fx_holo", "fx_spark", "fx_scan"):
                self.canvas.delete(tag)

    def _on_select_skin(self, skin: str) -> None:
        if skin == self._skin or skin not in SKINS:
            return
        self._skin = skin
        self._cfg["skin"] = skin
        _save_cfg(self._cfg)
        tab = self._active_tab
        self._close_overlay()
        self._worker._panel_layers.clear()
        self._rebuild_ui()
        self._set_avatar_pose("happy", manual_secs=4.0)
        self.show_toast(f"✨ Görünüm değiştirildi: {SKINS[skin]}")
        if tab != "Ana Sayfa":
            self._open_tab_overlay(tab)

    def _preview_voice(self, voice_code: str) -> None:
        self._set_avatar_pose("speaking", manual_secs=4.0)
        self.engine.preview_voice(voice_code)

    def _on_select_voice(self, voice_code: str) -> None:
        self._cfg["voice"] = voice_code
        _save_cfg(self._cfg)
        self.show_toast(f"🎙️ Ses değiştirildi: {voice_code}")
        self._preview_voice(voice_code)
        self.engine.reconnect()

    # ── Telemetri ────────────────────────────────────────────────────────────
    def _tick_clock_and_metrics(self) -> None:
        if self._closing:
            return
        now = datetime.datetime.now()
        self.canvas.itemconfigure(self._clock_date_id, text=f"{now.day} {MONTHS_TR[now.month]} {now.year} {DAYS_TR[now.weekday()]}")
        try:
            cpu = psutil.cpu_percent(interval=None)
            ram = psutil.virtual_memory().percent
            dsk = psutil.disk_usage(os.path.abspath(os.sep)).percent
            gpu = self._gpu_pct_cache
            for h, v in ((self._hist_cpu, cpu), (self._hist_ram, ram), (self._hist_gpu, gpu), (self._hist_dsk, dsk)):
                h.append(v)
            for k, v in (("cpu", cpu), ("ram", ram), ("gpu", gpu), ("dsk", dsk)):
                self.canvas.itemconfigure(self._sys_val_ids[k], text=f"{int(round(v))}%")
            self._redraw_sparklines()
        except Exception:
            pass
        self.root.after(1500, self._tick_clock_and_metrics)

    def _poll_gpu_bg(self) -> None:
        has_nvidia = True
        while not self._closing:
            if has_nvidia:
                try:
                    out = subprocess.check_output(["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
                                                  stderr=subprocess.DEVNULL, creationflags=0x08000000 if sys.platform == "win32" else 0,
                                                  timeout=2).decode("utf-8").strip()
                    self._gpu_pct_cache = max(0.0, min(100.0, float(out.splitlines()[0].strip())))
                except Exception:
                    has_nvidia = False
            if not has_nvidia:
                self._gpu_pct_cache = max(4.0, min(95.0, psutil.cpu_percent(interval=None) * 0.55 + random.uniform(2, 6)))
            time.sleep(2.5)

    # ── Ana Animasyon Döngüsü (~40 FPS) ──────────────────────────────────────
    def _tick_animations(self) -> None:
        if self._closing:
            return
        now_ts = time.time()
        dt = min(0.1, max(0.001, now_ts - self._last_frame_ts))
        self._last_frame_ts = now_ts
        self._anim_tick += 1
        t = self._anim_tick

        # Pomodoro geri sayımı
        if self._pomo_running and (now_ts - self._pomo_last_tick) >= 1.0:
            self._pomo_last_tick = now_ts
            self._pomo_left = max(0, self._pomo_left - 1)
            if self._widget_idx == 2 and hasattr(self, "_pomo_time_id"):
                m, s = divmod(self._pomo_left, 60)
                self.canvas.itemconfigure(self._pomo_time_id, text=f"{m:02d}:{s:02d}")
            if self._pomo_left == 0:
                self._pomo_running = False
                self._set_avatar_pose("happy", manual_secs=6.0)
                self.set_bubble("Mola vakti! Biraz su iç ve gözlerini dinlendir.")
                self.show_toast("🍅 Pomodoro tamamlandı — Mola vakti!", duration=5.0)
                self.engine.speak_aloud("Mola vakti! Harika odaklandın, biraz su iç ve gözlerini dinlendir.")
                if self._widget_idx == 2:
                    self._render_top_widget_content()

        try:
            self._process_stage_results()
            self._choose_pose()
            self._step_stage(dt)
        except Exception:
            pass

        base = 0.72 if self._state == "SPEAKING" else (0.38 if self._state == "THINKING" else 0.14)
        target = max(self._live_audio_rms, base * (0.65 + 0.35 * math.sin(t * 0.14)))
        if self._state in ("MUTED", "ERROR") or self.muted:
            target = 0.03
        self._smooth_rms += (target - self._smooth_rms) * 0.24

        home = self._active_tab == "Ana Sayfa"
        fx_on = bool(self._cfg.get("particles", True)) and home

        for tag in ("fx_holo", "fx_particle", "fx_spark", "fx_scan", "fx_border", "wave"):
            self.canvas.delete(tag)

        if fx_on:
            self._draw_hologram(t)
            self._draw_particles(t)
            self._draw_sparkles()
            self._draw_scan(now_ts)
            for tag in ("fx_scan", "fx_spark", "fx_particle", "fx_holo"):
                self.canvas.tag_raise(tag, self._blink_item)
        self._draw_border_runners(t)
        self._draw_dock_wave(t)
        self._animate_weather_icon()
        self._animate_small_details(t, now_ts)
        self._draw_toast(now_ts)

        self.root.after(24, self._tick_animations)

    def _draw_hologram(self, t: int) -> None:
        self._holo_angle = (self._holo_angle + (2.6 if self._state == "SPEAKING" else 1.0)) % 360.0
        acx, acy = self.center_aura
        r1 = 165 + self._smooth_rms * 24
        r2 = 205 + self._smooth_rms * 32
        ring_col = "#1D6F96" if self._state == "SPEAKING" else "#7A5618"
        for off in (0, 120, 240):
            self.canvas.create_arc(acx - r1, acy - r1, acx + r1, acy + r1, start=(self._holo_angle + off) % 360, extent=58,
                                   style="arc", outline=ring_col, width=1.4, tags=("fx_holo",))
        for off in (40, 220):
            self.canvas.create_arc(acx - r2, acy - r2, acx + r2, acy + r2, start=(-self._holo_angle * 0.75 + off) % 360, extent=75,
                                   style="arc", outline="#4A3612", width=1.2, tags=("fx_holo",))
        dot_col = C_CYAN_BRT if self._state == "SPEAKING" else C_GOLD_BRT
        for i, (rr, sp) in enumerate(((r1, 1.0), (r2, -0.75), (r1, 1.0))):
            ang = math.radians(self._holo_angle * sp + i * 137)
            px, py = acx + math.cos(ang) * rr, acy - math.sin(ang) * rr
            s = 2.6 + math.sin(t * 0.2 + i) * 0.8
            self.canvas.create_oval(px - s, py - s, px + s, py + s, fill=dot_col, outline="", tags=("fx_holo",))

    def _draw_particles(self, t: int) -> None:
        cx1, cx2 = self.box_sidebar[2] + 20, self.box_top_widget[0] - 20
        spd = 1.0 + self._smooth_rms * 1.6
        for p in self._particles:
            p["y"] -= p["vy"] * spd
            p["x"] += p["vx"] + math.sin(t * 0.045 + p["phase"]) * 0.35
            if p["y"] < 36:
                p["y"] = self.box_bubble[1] - 8
                p["x"] = random.uniform(cx1, cx2)
            if cx1 <= p["x"] <= cx2:
                tw = 0.65 + 0.35 * math.sin(t * p["twinkle"] + p["phase"])
                r = p["r"] * tw
                self.canvas.create_oval(p["x"] - r, p["y"] - r, p["x"] + r, p["y"] + r,
                                        fill=C_GOLD_BRT if tw > 0.82 else C_GOLD, outline="", tags=("fx_particle",))

    def _draw_sparkles(self) -> None:
        sx1, sy1, sx2, sy2 = self.box_stage
        w, h = sx2 - sx1, sy2 - sy1
        if random.random() < (0.10 if self._state == "SPEAKING" else 0.045) and len(self._sparkles) < 9:
            self._sparkles.append({"x": sx1 + w * random.uniform(0.18, 0.82), "y": sy1 + h * random.uniform(0.08, 0.85),
                                   "life": 0.0, "dur": random.uniform(0.9, 1.6), "size": random.uniform(5, 10)})
        alive = []
        for s in self._sparkles:
            s["life"] += 0.024 / s["dur"]
            if s["life"] >= 1.0:
                continue
            alive.append(s)
            k = math.sin(s["life"] * math.pi)
            L = s["size"] * k
            col = C_GOLD_BRT if k > 0.6 else (C_GOLD if k > 0.3 else C_GOLD_DIM)
            x, y = s["x"], s["y"]
            self.canvas.create_line(x - L, y, x + L, y, fill=col, width=1.5, tags=("fx_spark",))
            self.canvas.create_line(x, y - L * 1.4, x, y + L * 1.4, fill=col, width=1.5, tags=("fx_spark",))
        self._sparkles = alive

    def _draw_scan(self, now_ts: float) -> None:
        el = now_ts - self._scan_start
        if el < 0:
            return
        if el > 1.8:
            self._scan_start = now_ts + random.uniform(7.0, 11.0)
            return
        sx1, sy1, sx2, sy2 = self.box_stage
        y = sy1 + (sy2 - sy1) * (el / 1.8)
        self.canvas.create_line(sx1 + 40, y, sx2 - 40, y, fill="#8A6420", width=1, tags=("fx_scan",))

    def _draw_border_runners(self, t: int) -> None:
        panels = [(self.box_top_widget, 1.0, 0), (self.box_chat, 0.8, 300), (self.box_quick, 0.9, 120),
                  (self.box_sidebar, 0.7, 200), (self.box_system, 0.85, 60)]
        cols = (C_GOLD_BRT, C_GOLD, "#B07A1E", C_GOLD_DIM)
        for (x1, y1, x2, y2), speed, off in panels:
            w, h = x2 - x1, y2 - y1
            per = 2 * (w + h)
            for j, col in enumerate(cols):
                d = (t * 2.4 * speed + off - j * 7) % per
                if d < w:
                    px, py = x1 + d, y1
                elif d < w + h:
                    px, py = x2, y1 + (d - w)
                elif d < 2 * w + h:
                    px, py = x2 - (d - w - h), y2
                else:
                    px, py = x1, y2 - (d - 2 * w - h)
                r = 2.3 - j * 0.45
                self.canvas.create_oval(px - r, py - r, px + r, py + r, fill=col, outline="", tags=("fx_border",))

    def _draw_dock_wave(self, t: int) -> None:
        wx1, wy1, wx2, wy2 = self._wave_box
        cy = (wy1 + wy2) / 2.0 + 3
        ox, oy = self._orb_center

        # Duruma göre net renk & etiket (Dinliyor=Altın, Konuşuyor=Camgöbeği, Düşünüyor=Mor, Sessiz=Gri)
        if self.muted or self._state == "MUTED":
            col, lbl = C_GRAY, "● Sessizde"
        elif self._state == "SPEAKING":
            col, lbl = C_CYAN_BRT, "● Konuşuyor"
        elif self._state == "THINKING":
            col, lbl = C_PURPLE, "● Düşünüyor"
        else:
            col, lbl = C_GOLD_BRT, "● Dinliyor"

        self.canvas.itemconfigure(self._state_lbl_id, text=lbl, fill=col)

        self._wave_phase += 0.16 + self._smooth_rms * 0.25
        n = len(self._eq_bars)
        step = max(80, (ox - 34) - wx1) / n
        for i in range(n):
            env = math.sin((i + 0.5) / n * math.pi)
            tgt = (0.12 + 0.88 * self._smooth_rms * (0.55 + 0.45 * math.sin(self._wave_phase * 1.4 + i * 0.75))) * env
            self._eq_bars[i] += (tgt - self._eq_bars[i]) * 0.32
            bh = max(2.0, self._eq_bars[i] * 19.0)
            bx = wx1 + i * step + step * 0.5
            self.canvas.create_line(bx, cy - bh, bx, cy + bh, fill=col, width=3, capstyle="round", tags=("wave",))

        pulse = 1.0 + 0.16 * self._smooth_rms + 0.06 * math.sin(self._wave_phase)
        ri = 12 * pulse
        self.canvas.create_oval(ox - 20 * pulse, oy - 20 * pulse, ox + 20 * pulse, oy + 20 * pulse, outline="#4A3A1E", width=1.2, tags=("wave",))
        self.canvas.create_oval(ox - ri, oy - ri, ox + ri, oy + ri, fill="#151822", outline=col, width=2.2, tags=("wave",))
        self.canvas.create_arc(ox - 16 * pulse, oy - 16 * pulse, ox + 16 * pulse, oy + 16 * pulse, start=(t * 5) % 360, extent=70, style="arc", outline=col, width=1.5, tags=("wave",))

    def _animate_small_details(self, t: int, now_ts: float) -> None:
        mic_col = C_GRAY if self.muted else (C_CYAN_BRT if self._state == "SPEAKING" else C_GOLD_BRT)
        self.canvas.itemconfigure(self._mic_ring, outline=mic_col)
        mx, my = self._mic_center
        mr = 31 + self._smooth_rms * 5.0 + math.sin(t * 0.09) * 1.2
        self.canvas.coords(self._mic_outer, mx - mr, my - mr, mx + mr, my + mr)

        colon = int(now_ts * 2) % 2 == 0
        if colon != self._colon_on or t % 40 == 1:
            self._colon_on = colon
            self.canvas.itemconfigure(self._clock_time_id, text=datetime.datetime.now().strftime("%H:%M" if colon else "%H %M"))

        bx1, bx2 = self._brand_x
        pos = bx1 + ((t * 2.2) % (bx2 - bx1 + 60)) - 30
        self.canvas.coords(self._brand_shine, max(bx1, pos), 52, min(bx2, pos + 30), 52)

        if self._bubble_len < len(self._bubble_target):
            self._bubble_len = min(len(self._bubble_target), self._bubble_len + 2)
            self.canvas.itemconfigure(self._bubble_text_id, text=self._bubble_target[: self._bubble_len] + "▍")
        elif t % 20 == 0:
            self.canvas.itemconfigure(self._bubble_text_id, text=self._bubble_target)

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
        lvl = max(0.0, min(1.0, float(level)))
        self._live_audio_rms = lvl
        if lvl > 0.06 and self._state == "LISTENING":
            self._last_voice_ts = time.time()

    def write_log(self, message: str) -> None:
        text = str(message or "").strip()
        if not text:
            return
        # Teknik sistem mesajları sohbeti kirletmez — kısa toast olarak gösterilir!
        if text.startswith("SYS:"):
            self.show_toast(text[4:].strip())
            return
        if text.startswith("Sen:") or text.startswith("Siz:"):
            sender, body = "Sen", text.split(":", 1)[1].strip()
        elif text.startswith("VERA:") or text.startswith("Vera:"):
            sender, body = "Vera", text.split(":", 1)[1].strip()
            self._last_vera_reply = body
            self.set_bubble(body)
        elif text.startswith("ERR:"):
            sender, body = "ERR", text[4:].strip()
        else:
            sender, body = "Vera", text
            self._last_vera_reply = body
            self.set_bubble(body)

        self._chat_history.append((sender, body))
        if len(self._chat_history) > 160:
            self._chat_history = self._chat_history[-160:]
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
