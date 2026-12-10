"""
V.E.R.A — Canlı Sahne (Living Stage) Animasyon Motoru

Karakteri arka plandan ayrı bir "sahne" katmanında canlandırır:
  • Nefes alma + hafif sallanma (alt kenara sabitlenmiş affine dönüşüm, dikişsiz)
  • Göz kırpma (açık / kapalı göz farkından otomatik bulunan yumuşak göz yaması)
  • Pozlar arası yumuşak crossfade
Ağır PIL işleri arka plan iş parçacığında yapılır; Tk PhotoImage dönüşümü ana
iş parçacığında küçük zaman dilimlerine bölünerek yapılır (takılma olmaz).
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageOps

POSES = ("idle", "speaking", "thinking", "happy", "listening")

SKINS = {
    "cyber":  "Siber Takım (Altın-Siyah)",
    "casual": "Gündelik Hoodie",
}

BREATH_FRAMES = 20


def fit_pose(path: Path, w: int, h: int) -> Image.Image:
    """Poz görselini pencere boyutuna oturtur ve netleştirir (RGBA)."""
    src = Image.open(path).convert("RGBA")
    img = ImageOps.fit(src, (w, h), method=Image.Resampling.LANCZOS, centering=(0.5, 0.36))
    img = ImageEnhance.Sharpness(img).enhance(1.18)
    img = ImageEnhance.Contrast(img).enhance(1.04)
    return img


def make_vignette(w: int, h: int, left_w: int, right_w: int, bottom_h: int = 140) -> Image.Image:
    vig = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vig)
    for x in range(left_w):
        vd.line([(x, 0), (x, h)], fill=(6, 7, 11, int(155 * (1.0 - x / max(1, left_w)))))
    for x in range(right_w):
        vd.line([(w - 1 - x, 0), (w - 1 - x, h)], fill=(6, 7, 11, int(165 * (1.0 - x / max(1, right_w)))))
    for y in range(bottom_h):
        vd.line([(0, h - 1 - y), (w, h - 1 - y)], fill=(6, 7, 11, int(205 * (1.0 - y / bottom_h))))
    return vig


def compute_blink_patch(
    open_fit: Image.Image, blink_fit: Image.Image, w: int, h: int
) -> tuple[Image.Image, Image.Image, tuple[int, int]] | None:
    """
    Açık ve kapalı göz görselleri arasındaki farktan göz bölgesini otomatik bulur.
    Dönüş: (tam kapalı yama RGBA, yarı kapalı yama RGBA, (x1, y1)) veya None.
    """
    rx1, rx2 = int(w * 0.28), int(w * 0.72)
    ry1, ry2 = int(h * 0.06), int(h * 0.58)
    a = open_fit.crop((rx1, ry1, rx2, ry2)).convert("RGB")
    b = blink_fit.crop((rx1, ry1, rx2, ry2)).convert("RGB")
    diff = ImageChops.difference(a, b).convert("L")
    mask = diff.point(lambda v: 255 if v > 38 else 0)
    mask = mask.filter(ImageFilter.MedianFilter(5))
    bbox = mask.getbbox()
    if not bbox:
        return None
    bw, bh = bbox[2] - bbox[0], bbox[3] - bbox[1]
    # Görsel kaymışsa (fark her yerdeyse) göz kırpmayı güvenli şekilde kapat
    if bw > (rx2 - rx1) * 0.55 or bh > (ry2 - ry1) * 0.45 or bw < 12 or bh < 4:
        return None

    pad = 16
    x1 = max(0, bbox[0] - pad)
    y1 = max(0, bbox[1] - pad)
    x2 = min(rx2 - rx1, bbox[2] + pad)
    y2 = min(ry2 - ry1, bbox[3] + pad)

    soft = mask.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.GaussianBlur(6))
    alpha = soft.crop((x1, y1, x2, y2))
    patch = blink_fit.crop((rx1 + x1, ry1 + y1, rx1 + x2, ry1 + y2)).convert("RGBA")
    patch.putalpha(alpha)
    half = patch.copy()
    half.putalpha(alpha.point(lambda v: int(v * 0.55)))
    return patch, half, (rx1 + x1, ry1 + y1)


def breath_params(t: float) -> tuple[float, float]:
    """Döngü fazına göre (ölçek, sallanma) değerleri. t ∈ [0, 1)."""
    s = 1.0 + 0.012 * (1.0 - math.cos(2 * math.pi * t)) / 2.0
    k = 0.0062 * math.sin(2 * math.pi * t)
    return s, k


def _edge_mask(w: int, h: int, feather: int = 38) -> Image.Image:
    m = Image.new("L", (w, h), 255)
    d = ImageDraw.Draw(m)
    for i in range(feather):
        v = int(255 * i / feather)
        d.line([(i, 0), (i, h)], fill=v)
        d.line([(w - 1 - i, 0), (w - 1 - i, h)], fill=v)
    top = Image.new("L", (w, h), 255)
    td = ImageDraw.Draw(top)
    for i in range(feather):
        td.line([(0, i), (w, i)], fill=int(255 * i / feather))
    return ImageChops.multiply(m, top)


def build_breath_frames(stage_src: Image.Image, n: int = BREATH_FRAMES) -> list[Image.Image]:
    """Alt-orta noktaya sabitlenmiş nefes/sallanma kareleri üretir (dikişsiz)."""
    src = stage_src.convert("RGB")
    w, h = src.size
    ax, ay = w / 2.0, float(h)
    mask = _edge_mask(w, h)
    frames: list[Image.Image] = []
    for i in range(n):
        s, k = breath_params(i / n)
        a = 1.0 / s
        b = k / s
        c = ax - ax / s - k * ay / s
        e = 1.0 / s
        f = ay - ay / s
        moved = src.transform((w, h), Image.Transform.AFFINE, (a, b, c, 0.0, e, f), resample=Image.Resampling.BICUBIC)
        frames.append(Image.composite(moved, src, mask))
    return frames


def map_point(x: float, y: float, w: int, h: int, t: float) -> tuple[float, float]:
    """Sahne içindeki bir noktanın nefes dönüşümü sonrası konumu."""
    s, k = breath_params(t)
    ax, ay = w / 2.0, float(h)
    y_out = ay + s * (y - ay)
    x_out = ax + s * (x - ax) + k * (ay - y_out)
    return x_out, y_out
