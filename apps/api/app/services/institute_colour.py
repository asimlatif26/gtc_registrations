"""Card colour suggestions from a logo (INSTITUTES_AND_FOCAL_PERSONS.md §6).

1. Lab k-means (k=5) over opaque pixels, ignoring near-white, near-black and near-grey.
2. Rank clusters by share x chroma.
3. Darken each (lower L*, keep hue) until white text reaches WCAG contrast 4.5:1.
4. CIEDE2000 against other active institutes; warn when dE < 15.
The admin confirms the final colour."""

from __future__ import annotations

import io
from dataclasses import asdict, dataclass, field

import numpy as np
from PIL import Image
from skimage.color import deltaE_ciede2000, lab2rgb, rgb2lab

K = 5
MIN_CONTRAST = 4.5
DELTA_E_WARN = 15.0
SAMPLE_PX = 160  # analyse a downscaled copy
L_WHITE, L_BLACK = 92.0, 12.0
MIN_CHROMA = 12.0  # below this a cluster is treated as grey
MIN_SHARE = 0.03
FALLBACK_HEX = "#1F5F3A"  # GUESS: conference green, used when a logo has no usable colour


@dataclass
class Swatch:
    hex: str  # card colour (already darkened for contrast)
    source_hex: str  # colour as found in the logo
    share: float
    chroma: float
    contrast_white: float
    darkened: bool
    similar_to: list[dict] = field(default_factory=list)  # [{institute, hex, delta_e}]


def hex_to_rgb01(h: str) -> np.ndarray:
    h = h.lstrip("#")
    return np.array([int(h[i : i + 2], 16) for i in (0, 2, 4)], dtype=float) / 255.0


def rgb01_to_hex(rgb: np.ndarray) -> str:
    r, g, b = (np.clip(np.round(np.asarray(rgb) * 255), 0, 255)).astype(int)
    return f"#{r:02X}{g:02X}{b:02X}"


def relative_luminance(rgb01: np.ndarray) -> float:
    c = np.asarray(rgb01, dtype=float)
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return float(0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2])


def contrast_with_white(rgb01: np.ndarray) -> float:
    return 1.05 / (relative_luminance(rgb01) + 0.05)


def _lab_to_rgb01(lab: np.ndarray) -> np.ndarray:
    return np.clip(lab2rgb(np.asarray(lab, dtype=float).reshape(1, 1, 3)).reshape(3), 0, 1)


def darken_for_white_text(rgb01: np.ndarray) -> tuple[np.ndarray, bool]:
    """Lower L* in small steps (hue/chroma kept, gamut-clipped) until contrast with white >= 4.5."""
    if contrast_with_white(rgb01) >= MIN_CONTRAST:
        return rgb01, False
    lab = rgb2lab(np.asarray(rgb01, dtype=float).reshape(1, 1, 3)).reshape(3)
    L = lab[0]
    while L > 0:
        L -= 0.5
        cand = _lab_to_rgb01(np.array([L, lab[1], lab[2]]))
        if contrast_with_white(cand) >= MIN_CONTRAST:
            return cand, True
    return np.zeros(3), True


def _kmeans(x: np.ndarray, k: int, iters: int = 30, seed: int = 7) -> tuple[np.ndarray, np.ndarray]:
    """Deterministic k-means++ in Lab space."""
    rng = np.random.default_rng(seed)
    k = min(k, len(x))
    centres = [x[rng.integers(len(x))]]
    for _ in range(1, k):
        d2 = np.min(((x[:, None, :] - np.array(centres)[None]) ** 2).sum(-1), axis=1)
        if d2.sum() == 0:
            break
        centres.append(x[rng.choice(len(x), p=d2 / d2.sum())])
    c = np.array(centres)
    for _ in range(iters):
        labels = ((x[:, None, :] - c[None]) ** 2).sum(-1).argmin(1)
        new = np.array([x[labels == i].mean(0) if np.any(labels == i) else c[i] for i in range(len(c))])
        if np.allclose(new, c, atol=1e-3):
            break
        c = new
    labels = ((x[:, None, :] - c[None]) ** 2).sum(-1).argmin(1)
    return c, labels


def delta_e(hex_a: str, hex_b: str) -> float:
    a = rgb2lab(hex_to_rgb01(hex_a).reshape(1, 1, 3))
    b = rgb2lab(hex_to_rgb01(hex_b).reshape(1, 1, 3))
    return float(deltaE_ciede2000(a, b).reshape(()))


def similar_institutes(hex_colour: str, others: list[tuple[str, str]]) -> list[dict]:
    """others: [(institute short name, colour hex)] for active institutes. Returns those with dE < 15."""
    out = []
    for name, h in others:
        if not h:
            continue
        de = delta_e(hex_colour, h)
        if de < DELTA_E_WARN:
            out.append({"institute": name, "hex": h, "delta_e": round(de, 1)})
    return sorted(out, key=lambda d: d["delta_e"])


def suggest_colours(logo_png: bytes, others: list[tuple[str, str]] | None = None, max_swatches: int = 4) -> dict:
    img = Image.open(io.BytesIO(logo_png)).convert("RGBA")
    img.thumbnail((SAMPLE_PX, SAMPLE_PX))
    px = np.asarray(img, dtype=float) / 255.0
    rgb, a = px[..., :3].reshape(-1, 3), px[..., 3].reshape(-1)
    rgb = rgb[a > 0.5]
    swatches: list[Swatch] = []
    if len(rgb):
        lab = rgb2lab(rgb.reshape(-1, 1, 3)).reshape(-1, 3)
        chroma = np.hypot(lab[:, 1], lab[:, 2])
        keep = (lab[:, 0] < L_WHITE) & (lab[:, 0] > L_BLACK) & (chroma >= MIN_CHROMA)
        lab = lab[keep]
        if len(lab) >= K:
            centres, labels = _kmeans(lab, K)
            total = len(rgb)  # share of the whole visible logo, not just the coloured part
            for i, c in enumerate(centres):
                share = float(np.sum(labels == i)) / total
                ch = float(np.hypot(c[1], c[2]))
                if share < MIN_SHARE or ch < MIN_CHROMA:
                    continue
                src = _lab_to_rgb01(c)
                card, darkened = darken_for_white_text(src)
                swatches.append(
                    Swatch(
                        hex=rgb01_to_hex(card),
                        source_hex=rgb01_to_hex(src),
                        share=round(share, 3),
                        chroma=round(ch, 1),
                        contrast_white=round(contrast_with_white(card), 2),
                        darkened=darkened,
                    )
                )
    swatches.sort(key=lambda s: s.share * s.chroma, reverse=True)
    # Merge near-duplicates after darkening.
    unique: list[Swatch] = []
    for s in swatches:
        if all(delta_e(s.hex, u.hex) >= 5 for u in unique):
            unique.append(s)
    unique = unique[:max_swatches]
    used_fallback = not unique
    if used_fallback:
        rgb_fb = hex_to_rgb01(FALLBACK_HEX)
        unique = [
            Swatch(
                hex=FALLBACK_HEX,
                source_hex=FALLBACK_HEX,
                share=0.0,
                chroma=0.0,
                contrast_white=round(contrast_with_white(rgb_fb), 2),
                darkened=False,
            )
        ]
    for s in unique:
        s.similar_to = similar_institutes(s.hex, others or [])
    return {"swatches": [asdict(s) for s in unique], "recommended": unique[0].hex, "fallback": used_fallback}


def check_colour(hex_colour: str, others: list[tuple[str, str]]) -> dict:
    """For an admin-picked colour: contrast + similarity, and the darkened alternative if contrast fails."""
    rgb = hex_to_rgb01(hex_colour)
    fixed, darkened = darken_for_white_text(rgb)
    return {
        "hex": hex_colour.upper(),
        "contrast_white": round(contrast_with_white(rgb), 2),
        "passes_contrast": not darkened,
        "suggested_fix": rgb01_to_hex(fixed) if darkened else None,
        "similar_to": similar_institutes(hex_colour, others),
    }
