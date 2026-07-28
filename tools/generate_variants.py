#!/usr/bin/env python3
"""
Render every channel variant of the Polkadot app icon from one source mark.

The design language is data, not artwork: `CHANNELS` below is the whole system.
Everything else here is mechanical composition, so a new channel is a new row in
that table and nothing else. Re-run this script to regenerate `variants/`.

Requires: ImageMagick (`convert`, for SVG rasterisation) and Pillow.
Usage:    python3 tools/generate_variants.py [--check]
          --check renders and verifies contrast without writing files.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parent.parent
MARK_SVG = REPO / "clients/ios/AppIcon.icon/Assets/antologo.svg"
OUT = REPO / "variants"

# Unbounded Bold is the Polkadot brand display face. It is not vendored here — the
# iOS client already ships it, so point at that checkout, or override with
# BRAND_FONT=/path/to/Unbounded-Bold.ttf.
FONT = Path(
    os.environ.get("BRAND_FONT")
    or Path.home() / "Projects/PCF/polkadot-ios-community/Packages/PolkadotUI"
    "/Sources/Typography/Fonts/Unbounded-Bold.ttf"
)

BLACK, WHITE = "#000000", "#FFFFFF"

# Geometry, all as a fraction of the tile edge. MARK_H matches the shipped
# production icon exactly (402/512 measured off desktop favicon.png), so the
# production variant this script emits is a pixel-faithful rebuild of the
# existing one rather than a redraw.
MARK_H = 402 / 512
CORNER_R = 0.225
# Label metrics are fractions of the MARK height, not the tile edge. The mark is
# scaled differently per output (78.5% on a full tile, 55% on an Android adaptive
# foreground); tying the label to the tile instead made it oversized and pushed it
# outside the artwork on the smaller renders.
LABEL_H_OF_MARK = 0.115 / MARK_H
LABEL_BAND_OF_MARK = LABEL_H_OF_MARK * 1.3
SS = 4  # supersampling factor


def _srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return 0.2126 * _srgb_to_linear(r) + 0.7152 * _srgb_to_linear(g) + 0.0722 * _srgb_to_linear(b)


def contrast(a: str, b: str) -> float:
    """WCAG contrast ratio between two hex colours."""
    la, lb = luminance(a), luminance(b)
    lo, hi = sorted((la, lb))
    return (hi + 0.05) / (lo + 0.05)


def _to_lab(hex_color: str) -> tuple[float, float, float]:
    h = hex_color.lstrip("#")
    r, g, b = (_srgb_to_linear(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4))
    # sRGB D65 -> XYZ, then XYZ -> CIELAB
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883
    f = lambda t: t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116  # noqa: E731
    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def delta_e(a: str, b: str) -> float:
    """CIE76 colour difference. Rough reading: >25 is unmistakably a different
    colour at a glance, which is the bar a launcher icon has to clear."""
    la, aa, ba = _to_lab(a)
    lb, ab, bb = _to_lab(b)
    return ((la - lb) ** 2 + (aa - ab) ** 2 + (ba - bb) ** 2) ** 0.5


@dataclass
class Channel:
    key: str
    tile: str  # background fill
    label: str | None  # 3-letter mark in the logo's centre hole; None = production
    network: str
    used_by: str
    ios_suffix: str | None = None
    android_variant: str | None = None
    mark: str = field(init=False)  # derived: whichever of black/white contrasts better

    def __post_init__(self) -> None:
        # White is the brand lockup, so it is the default; drop to black only when
        # white cannot clear 4.5:1 on this tile. Picking "whichever contrasts most"
        # instead would put a black mark on Polkadot pink (4.62:1 vs 4.55:1) and
        # flip the existing grey debug icon, both of which read as off-brand.
        self.mark = WHITE if contrast(self.tile, WHITE) >= 4.5 else BLACK


# ---------------------------------------------------------------- the system --
# Two rules, no colour:
#   1. The TILE says which network.  Black = real Polkadot. White = a test net.
#   2. The LABEL says which build channel, set in the mark's hollow centre.
#      Production has no label, so the plain black icon means exactly one thing:
#      a release build on mainnet.
# The mark itself never changes shape, size or position — only its colour flips,
# and that is derived, not chosen (see Channel.__post_init__).
CHANNELS = [
    Channel("production", BLACK, None, "Polkadot mainnet",
            "Parity release builds", ios_suffix="", android_variant="release"),
    Channel("nightly", BLACK, "NGT", "Polkadot mainnet",
            "Parity nightly builds", ios_suffix="Nightly", android_variant="nightly"),
    # Devnet runs on Paseo — they are the same network, not two. One channel.
    Channel("devnet", WHITE, "DEV", "Products Devnet (runs on Paseo)",
            "PCF public DEV builds", ios_suffix="Dev", android_variant="dev"),
    Channel("debug", WHITE, "DBG", "whatever the developer points it at",
            "local debug builds", ios_suffix="Debug", android_variant="debug"),
]

ANDROID_DENSITIES = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
PNG_SIZES = [1024, 512, 256, 128, 64]


# -------------------------------------------------------------- composition --
_MARK_CACHE: dict[int, Image.Image] = {}


def load_mark(px: int) -> Image.Image:
    """Rasterise the source SVG and trim to its bounding box. Returns an L mask."""
    if px in _MARK_CACHE:
        return _MARK_CACHE[px]
    tmp = OUT / ".mark.png"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["convert", "-background", "none", "-density", "1200", str(MARK_SVG),
         "-resize", f"{px}x{px}", "-trim", "+repage", str(tmp)],
        check=True, capture_output=True,
    )
    mark = Image.open(tmp).convert("RGBA")
    tmp.unlink()
    _MARK_CACHE[px] = mark.getchannel("A")
    return _MARK_CACHE[px]


def rounded_tile(size: int, fill: str) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(img).rounded_rectangle(
        (0, 0, size - 1, size - 1), radius=int(size * CORNER_R), fill=fill
    )
    return img


def compose(ch: Channel, size: int, *, tile: bool = True, mark_scale: float = MARK_H) -> Image.Image:
    """Render one icon. `tile=False` gives a transparent-background foreground
    layer, which is what Android adaptive icons and iOS .icon bundles want."""
    s = size * SS
    img = rounded_tile(s, ch.tile) if tile else Image.new("RGBA", (s, s), (0, 0, 0, 0))

    mask = load_mark(int(s * mark_scale * 1.2))
    target_h = int(s * mark_scale)
    target_w = round(mask.width * target_h / mask.height)
    mask = mask.resize((target_w, target_h), Image.LANCZOS)

    placed = Image.new("L", (s, s), 0)
    placed.paste(mask, ((s - target_w) // 2, (s - target_h) // 2))

    layer = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    layer.paste(Image.new("RGBA", (s, s), ch.mark), (0, 0), placed)
    img = Image.alpha_composite(img, layer)

    if ch.label:
        img = draw_label(img, ch, s, placed)

    return img.resize((size, size), Image.LANCZOS)


def label_box(placed: Image.Image, s: int) -> tuple[int, int, int, int]:
    """Find the mark's hollow centre: the widest horizontal run of fully empty
    columns in a band across the middle. Measured rather than hard-coded, so the
    label follows the artwork if the mark is ever redrawn. For the current mark
    this lands ~7% right of the mark's centre, which is where the existing dev
    icon puts its wordmark — the offset is the logo's real optical gap.

    The search is confined to the mark's own bounding box. Scanning the full tile
    width instead finds the empty margin *beside* the mark whenever the mark does
    not fill the canvas — which is exactly what happens on Android adaptive
    foregrounds (mark at 55%), and put the label outside the logo entirely."""
    bx0, by0, bx1, by1 = placed.getbbox()
    mark_h = by1 - by0
    h = max(2, int(mark_h * LABEL_BAND_OF_MARK))
    cy = (by0 + by1) // 2
    y0, y1 = cy - h // 2, cy + h // 2

    w = bx1 - bx0
    band = placed.crop((bx0, y0, bx1, y1))
    cols = band.resize((w, 1), Image.BOX).load()  # a column is free if it averages empty
    best = cur = end = 0
    for x in range(w):
        cur = cur + 1 if cols[x, 0] < 4 else 0
        if cur > best:
            best, end = cur, x
    return bx0 + end - best + 1, bx0 + end, y0, y1


def draw_label(img: Image.Image, ch: Channel, s: int, placed: Image.Image) -> Image.Image:
    """Set the channel label in the mark's hollow centre, in the mark colour —
    the convention the existing dev icon already established."""
    if not FONT.exists():
        raise SystemExit(f"missing brand font: {FONT}")
    x0, x1, y0, y1 = label_box(placed, s)
    box_w, box_h = (x1 - x0) * 0.88, (y1 - y0) * 0.92

    _, my0, _, my1 = placed.getbbox()
    size_pt = max(5, int((my1 - my0) * LABEL_H_OF_MARK))
    while size_pt > 4:
        font = ImageFont.truetype(str(FONT), size_pt)
        b = ImageDraw.Draw(img).textbbox((0, 0), ch.label, font=font)
        if (b[2] - b[0]) <= box_w and (b[3] - b[1]) <= box_h:
            break
        size_pt -= max(1, size_pt // 40)

    d = ImageDraw.Draw(img)
    b = d.textbbox((0, 0), ch.label, font=font)
    d.text(
        ((x0 + x1) // 2 - (b[2] - b[0]) // 2 - b[0], (y0 + y1) // 2 - (b[3] - b[1]) // 2 - b[1]),
        ch.label, font=font, fill=ch.mark,
    )
    return img


# ----------------------------------------------------------------- emitters --
def emit_png_set(ch: Channel, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    master = compose(ch, 1024)
    for size in PNG_SIZES:
        out = master if size == 1024 else master.resize((size, size), Image.LANCZOS)
        out.save(dest / f"icon-{size}.png")


def emit_android(ch: Channel, dest: Path) -> None:
    """Adaptive icon: flat colour background + mark-only foreground. The mark is
    scaled to 0.55 of the 108dp canvas so it stays inside the 66dp guaranteed-
    visible circle after the launcher applies its mask."""
    if ch.android_variant is None:
        return
    for density, px in ANDROID_DENSITIES.items():
        d = dest / f"mipmap-{density}"
        d.mkdir(parents=True, exist_ok=True)
        canvas = int(px * 108 / 48)
        compose(ch, canvas, tile=False, mark_scale=0.55).save(
            d / "ic_launcher_foreground.webp", "WEBP", lossless=True
        )
        # Legacy pre-API-26 launcher icon, full tile.
        compose(ch, px).save(d / "ic_launcher.webp", "WEBP", lossless=True)

    anydpi = dest / "mipmap-anydpi-v26"
    anydpi.mkdir(parents=True, exist_ok=True)
    adaptive = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
        '    <background android:drawable="@color/ic_launcher_background"/>\n'
        '    <foreground android:drawable="@mipmap/ic_launcher_foreground"/>\n'
        '</adaptive-icon>\n'
    )
    (anydpi / "ic_launcher.xml").write_text(adaptive)
    (anydpi / "ic_launcher_round.xml").write_text(adaptive)

    values = dest / "values"
    values.mkdir(parents=True, exist_ok=True)
    (values / "ic_launcher_background.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n'
        f'    <color name="ic_launcher_background">{ch.tile}</color>\n</resources>\n'
    )


def emit_desktop(ch: Channel, dest: Path) -> None:
    """electron-builder derives .icns/.ico from a 1024px PNG, so that plus an
    explicit .ico (Windows needs the embedded sizes) is the whole deliverable."""
    dest.mkdir(parents=True, exist_ok=True)
    master = compose(ch, 1024)
    master.save(dest / "icon.png")
    master.resize((256, 256), Image.LANCZOS).save(
        dest / "icon.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    )


def emit_ios(ch: Channel, dest: Path) -> None:
    """Icon Composer bundle: layer spec + SVG source art, matching how the
    existing AppIcon.icon / AppIconDev.icon are authored."""
    if ch.ios_suffix is None:
        return
    bundle = dest / f"AppIcon{ch.ios_suffix}.icon"
    (bundle / "Assets").mkdir(parents=True, exist_ok=True)
    shutil.copy(MARK_SVG, bundle / "Assets/antologo.svg")

    layers = [{
        "blend-mode": "normal", "glass": True, "hidden": False,
        "image-name": "antologo.svg", "name": "antologo",
        "fill-specializations": [
            {"value": {"solid": _solid(ch.mark)}},
            {"appearance": "dark", "value": {"solid": _solid(ch.mark)}},
            {"appearance": "tinted", "value": {"solid": _solid(ch.mark)}},
        ],
    }]
    if ch.label:
        label_svg = bundle / f"Assets/label{ch.label}.svg"
        label_svg.write_text(_label_svg(ch))
        layers.append({
            "blend-mode": "normal", "glass": False, "hidden": False,
            "image-name": label_svg.name, "name": f"label{ch.label}",
        })

    (bundle / "icon.json").write_text(json.dumps({
        "fill": {"solid": _solid(ch.tile)},
        "groups": [{"blur-material": None, "hidden": False, "layers": layers,
                    "lighting": "individual", "shadow": {"kind": "neutral", "opacity": 0.5}}],
        "supported-platforms": {"circles": ["watchOS"], "squares": "shared"},
    }, indent=2) + "\n")


def _solid(hex_color: str) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return f"srgb:{r:.5f},{g:.5f},{b:.5f},1.00000"


def _label_svg(ch: Channel) -> str:
    """Label as SVG text. Xcode renders it with the system face; the PNG path
    uses Unbounded. Convert to outlines if exact parity matters."""
    return (
        '<svg width="1024" height="1024" viewBox="0 0 1024 1024" '
        'xmlns="http://www.w3.org/2000/svg">\n'
        f'<text x="512" y="512" fill="{ch.mark}" font-family="Unbounded, sans-serif" '
        f'font-weight="700" font-size="{int(1024 * MARK_H * LABEL_H_OF_MARK * 1.4)}" '
        'text-anchor="middle" dominant-baseline="central">'
        f'{ch.label}</text>\n</svg>\n'
    )


def contact_sheet(dest: Path) -> None:
    """Every variant side by side at 256px and again at 48px — the launcher size
    where the label stops being readable and only the tile still speaks."""
    pad, cell, small = 28, 256, 48
    w = len(CHANNELS) * (cell + pad) + pad
    sheet = Image.new("RGBA", (w, cell + small + 3 * pad), "#8A8A8A")
    for i, ch in enumerate(CHANNELS):
        x = pad + i * (cell + pad)
        big = compose(ch, cell)
        sheet.paste(big, (x, pad), big)
        tiny = compose(ch, small)
        sheet.paste(tiny, (x + (cell - small) // 2, cell + 2 * pad), tiny)
    sheet.save(dest / "contact-sheet.png")


# --------------------------------------------------------------------- main --
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="verify contrast only, write nothing")
    args = ap.parse_args()

    print(f"{'channel':<12} {'tile':<9} {'mark':<9} {'contrast':>9}  {'label':<6} network")
    failures = []
    for ch in CHANNELS:
        ratio = contrast(ch.tile, ch.mark)
        if ratio < 4.5:
            failures.append(f"{ch.key}: mark/tile only {ratio:.1f}:1")
        print(f"{ch.key:<12} {ch.tile:<9} {ch.mark:<9} {ratio:>8.1f}:1  "
              f"{ch.label or '—':<6} {ch.network}")

    labels = [c.label for c in CHANNELS if c.label]
    if len(labels) != len(set(labels)):
        failures.append("duplicate channel labels")
    if sum(1 for c in CHANNELS if c.label is None) != 1:
        failures.append("exactly one channel (production) must be unlabelled")

    # Two tiles carry the network split; anything else means the table drifted
    # away from the black/white system this repo documents.
    tiles = {c.tile for c in CHANNELS}
    if tiles != {BLACK, WHITE}:
        failures.append(f"system is black/white only, found tiles: {sorted(tiles)}")

    for a, b in [(c, o) for c in CHANNELS for o in CHANNELS if c.key < o.key]:
        if a.tile == b.tile and a.label and b.label:
            # Same tile => same network. They are told apart by label alone, which
            # is unreadable below ~128px. Not an error, but say so out loud.
            print(f"  note: {a.key} and {b.key} share a tile — distinguishable only "
                  f"by label ({a.label}/{b.label}) above ~128px")

    if failures:
        print("\n" + "\n".join(f"FAIL {f}" for f in failures), file=sys.stderr)
        return 1
    if args.check:
        return 0

    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)

    for ch in CHANNELS:
        base = OUT / ch.key
        emit_png_set(ch, base / "png")
        emit_android(ch, base / "android")
        emit_desktop(ch, base / "desktop")
        emit_ios(ch, base / "ios")
        print(f"  wrote {base.relative_to(REPO)}")

    contact_sheet(OUT)
    print(f"  wrote {(OUT / 'contact-sheet.png').relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
