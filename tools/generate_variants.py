#!/usr/bin/env python3
"""
Render every channel variant of the Polkadot app icon from one source mark.

The design language is data, not artwork: `CHANNELS` below is the whole system.
Everything else here is mechanical composition, so a new channel is a new row in
that table and nothing else. Re-run this script to regenerate `variants/`.

Requires: ImageMagick (`convert`, for SVG rasterisation), Pillow and fontTools.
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

# Geist Sans is the typeface polkadot.com/brand sets everything in. Internal builds
# use it for their one letter. Point GEIST_FONT at a static ExtraBold TTF.
GEIST = Path(os.environ.get("GEIST_FONT") or Path.home() / "Library/Fonts/Geist-ExtraBold.ttf")

BLACK, WHITE = "#000000", "#FFFFFF"

# polkadot.com/brand. Its navy (#102133) is left out because it reads as the black
# production tile, and its gray (#E0E1DE) is only a gradient stop because it reads
# as the white devnet one.
PINK, ORANGE, YELLOW, GRAY, BLUE = "#F2517A", "#FF7600", "#FFF044", "#E0E1DE", "#3D82F1"
BRAND_GRADIENT = (PINK, ORANGE, YELLOW, GRAY, BLUE)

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
# Internal builds carry one letter instead of three, so it can be read at launcher size.
LETTER_H_OF_MARK = 0.355
LETTER_BAND_OF_MARK = LETTER_H_OF_MARK * 0.8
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
    tile: str  # background fill; the middle stop when `gradient` is set
    label: str | None  # text in the logo's center hole; None = production
    network: str
    used_by: str
    ios_suffix: str | None = None
    android_variant: str | None = None
    gradient: tuple[str, ...] | None = None  # left-to-right stops, evenly spaced
    mark: str | None = None  # derived when unset, see __post_init__

    @property
    def internal(self) -> bool:
        return self.tile not in (BLACK, WHITE)

    @property
    def min_contrast(self) -> float:
        # 3:1 is the WCAG floor for graphics and large text, which one letter is.
        return 3.0 if self.internal else 4.5

    def __post_init__(self) -> None:
        if self.mark is not None:
            return
        # White is the brand lockup, so it is the default; drop to black only when
        # white cannot clear 4.5:1 on this tile. Picking "whichever contrasts most"
        # instead would put a black mark on Polkadot pink (4.62:1 vs 4.55:1) and
        # flip the existing grey debug icon, both of which read as off-brand.
        self.mark = WHITE if contrast(self.tile, WHITE) >= 4.5 else BLACK


# ---------------------------------------------------------------- the system --
# Three rules:
#   1. A BLACK or WHITE tile is a public build. Black = real Polkadot, white = a
#      test net.
#   2. A COLOURED tile is an internal build. Every internal build has its own
#      polkadot.com/brand color, so no two of them look alike at launcher size.
#   3. The LABEL, set in the mark's hollow center, says which build it is: a
#      three-letter channel on a public build, one letter on an internal one.
#      Production has no label, so the plain black icon means exactly one thing:
#      a release build on mainnet.
# The mark itself never changes shape, size or position — only black or white.
CHANNELS = [
    Channel("production", BLACK, None, "Polkadot mainnet",
            "Parity release builds", ios_suffix="", android_variant="release"),
    # Devnet runs on Paseo — they are the same network, not two. One channel.
    Channel("devnet", WHITE, "DEV", "Products Devnet (runs on Paseo)",
            "PCF public DEV builds", ios_suffix="Dev", android_variant="dev"),
    Channel("nightly", BLUE, "N", "test network", "Parity nightly builds",
            ios_suffix="Nightly", android_variant="nightly", mark=WHITE),
    Channel("safetynet", YELLOW, "S", "test network",
            "Parity Safetynet builds: nightly network, release features",
            ios_suffix="Safetynet", android_variant="safetynet"),
    Channel("debug", ORANGE, "D", "test network", "Parity debug builds made by CI",
            ios_suffix="Debug", android_variant="debugCi"),
    Channel("local", YELLOW, "L", "whatever the developer points it at",
            "debug builds made on a developer machine", ios_suffix="Local",
            android_variant="debugLocal", gradient=BRAND_GRADIENT, mark=BLACK),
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


def rounded_tile(size: int, ch: Channel) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, size - 1, size - 1), radius=int(size * CORNER_R), fill=255
    )
    if ch.gradient:
        row = Image.new("RGB", (len(ch.gradient), 1))
        row.putdata([_rgb(c) for c in ch.gradient])
        # Extending past the ends by half a stop makes the first and last stop land on the edges.
        half = 0.5
        fill = row.resize((size, size), Image.BILINEAR, box=(half, 0, len(ch.gradient) - half, 1))
    else:
        fill = Image.new("RGB", (size, size), ch.tile)
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    img.paste(fill, (0, 0), mask)
    return img


def _rgb(hex_color: str) -> tuple[int, ...]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def compose(ch: Channel, size: int, *, tile: bool = True, mark_scale: float = MARK_H) -> Image.Image:
    """Render one icon. `tile=False` gives a transparent-background foreground
    layer, which is what Android adaptive icons and iOS .icon bundles want."""
    s = size * SS
    img = rounded_tile(s, ch) if tile else Image.new("RGBA", (s, s), (0, 0, 0, 0))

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


def label_box(placed: Image.Image, band_of_mark: float) -> tuple[int, int, int, int]:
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
    h = max(2, int(mark_h * band_of_mark))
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
    face = GEIST if ch.internal else FONT
    height, band = (
        (LETTER_H_OF_MARK, LETTER_BAND_OF_MARK) if ch.internal else (LABEL_H_OF_MARK, LABEL_BAND_OF_MARK)
    )
    if not face.exists():
        raise SystemExit(f"missing brand font: {face}")
    x0, x1, y0, y1 = label_box(placed, band)
    box_w, box_h = (x1 - x0) * 0.88, (y1 - y0) * 0.92

    _, my0, _, my1 = placed.getbbox()
    size_pt = max(5, int((my1 - my0) * height))
    while size_pt > 4:
        font = ImageFont.truetype(str(face), size_pt)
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
        f'    <background android:drawable="@{"drawable" if ch.gradient else "color"}/ic_launcher_background"/>\n'
        '    <foreground android:drawable="@mipmap/ic_launcher_foreground"/>\n'
        '</adaptive-icon>\n'
    )
    (anydpi / "ic_launcher.xml").write_text(adaptive)
    (anydpi / "ic_launcher_round.xml").write_text(adaptive)

    if ch.gradient:
        (dest / "drawable").mkdir(parents=True, exist_ok=True)
        (dest / "drawable/ic_launcher_background.xml").write_text(_gradient_drawable(ch.gradient))
        return

    values = dest / "values"
    values.mkdir(parents=True, exist_ok=True)
    (values / "ic_launcher_background.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n'
        f'    <color name="ic_launcher_background">{ch.tile}</color>\n</resources>\n'
    )


def _offsets(stops: tuple[str, ...]) -> list[tuple[float, str]]:
    return [(i / (len(stops) - 1), c) for i, c in enumerate(stops)]


def _gradient_drawable(stops: tuple[str, ...]) -> str:
    """Runs across the middle 72dp of the 108dp canvas, the part a launcher shows."""
    items = "".join(
        f'                <item android:color="{c}" android:offset="{o:g}"/>\n' for o, c in _offsets(stops)
    )
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<vector xmlns:android="http://schemas.android.com/apk/res/android"\n'
        '    xmlns:aapt="http://schemas.android.com/aapt"\n'
        '    android:width="108dp"\n    android:height="108dp"\n'
        '    android:viewportWidth="108"\n    android:viewportHeight="108">\n'
        '    <path android:pathData="M0,0h108v108h-108z">\n'
        '        <aapt:attr name="android:fillColor">\n'
        '            <gradient\n                android:startX="18"\n                android:startY="0"\n'
        '                android:endX="90"\n                android:endY="0"\n'
        '                android:type="linear">\n'
        f'{items}'
        '            </gradient>\n        </aapt:attr>\n    </path>\n</vector>\n'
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
            # Tinted mode draws every icon on a dark tile, so a black mark would vanish.
            {"appearance": "tinted", "value": {"solid": _solid(WHITE)}},
        ],
    }]
    if ch.label:
        label_svg = bundle / f"Assets/label{ch.label}.svg"
        label_svg.write_text(_label_svg(ch))
        layers.append({
            "blend-mode": "normal", "glass": False, "hidden": False,
            "image-name": label_svg.name, "name": f"label{ch.label}",
            "fill-specializations": layers[0]["fill-specializations"],
        })

    groups = [{"blur-material": None, "hidden": False, "layers": layers,
               "lighting": "individual", "shadow": {"kind": "neutral", "opacity": 0.5}}]
    if ch.gradient:
        (bundle / "Assets/background.svg").write_text(_gradient_svg(ch.gradient))
        groups.append({
            "layers": [{
                "glass": False, "image-name": "background.svg", "name": "background",
                "hidden-specializations": [{"value": False}, {"appearance": "tinted", "value": True}],
            }],
            "shadow": {"kind": "none", "opacity": 0.5},
        })

    (bundle / "icon.json").write_text(json.dumps({
        # Without the dark entry, iOS swaps the tile for a dark one and a black mark vanishes.
        "fill-specializations": [
            {"value": {"solid": _solid(ch.tile)}},
            {"appearance": "dark", "value": {"solid": _solid(ch.tile)}},
        ],
        "groups": groups,
        "supported-platforms": {"circles": ["watchOS"], "squares": "shared"},
    }, indent=2) + "\n")


def _solid(hex_color: str) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return f"srgb:{r:.5f},{g:.5f},{b:.5f},1.00000"


def _gradient_svg(stops: tuple[str, ...]) -> str:
    items = "".join(f'<stop offset="{o:g}" stop-color="{c}"/>' for o, c in _offsets(stops))
    return (
        '<svg width="1024" height="1024" viewBox="0 0 1024 1024" fill="none" '
        'xmlns="http://www.w3.org/2000/svg">\n'
        '<defs><linearGradient id="g" x1="0" y1="0" x2="1024" y2="0" '
        f'gradientUnits="userSpaceOnUse">{items}</linearGradient></defs>\n'
        '<rect width="1024" height="1024" fill="url(#g)"/>\n</svg>\n'
    )


def _letter_svg(ch: Channel) -> str:
    """The internal-build letter as an outline, centered on the mark's hollow middle.
    The clients ship this artwork, so it must not depend on an installed font."""
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen
    from fontTools.ttLib import TTFont

    font = TTFont(GEIST)
    glyphs = font.getGlyphSet()
    glyph = glyphs[font.getBestCmap()[ord(ch.label)]]
    bounds = BoundsPen(glyphs)
    glyph.draw(bounds)
    x0, y0, x1, y1 = bounds.bounds
    # 580 is the hollow middle of antologo.svg (820 wide) centered on the 1024 canvas.
    scale, cx, cy = 279.2 / font["head"].unitsPerEm, 580, 512
    pen = SVGPathPen(glyphs, ntos=lambda v: f"{v:.2f}".rstrip("0").rstrip("."))
    glyph.draw(TransformPen(pen, (scale, 0, 0, -scale, cx - scale * (x0 + x1) / 2, cy + scale * (y0 + y1) / 2)))
    return (
        '<svg width="1024" height="1024" viewBox="0 0 1024 1024" fill="none" '
        f'xmlns="http://www.w3.org/2000/svg">\n<path d="{pen.getCommands()}" fill="white"/>\n</svg>\n'
    )


def _label_svg(ch: Channel) -> str:
    """A three-letter label is SVG text. Xcode renders it with the system face; the
    PNG path uses Unbounded. Convert to outlines if exact parity matters."""
    if ch.internal:
        return _letter_svg(ch)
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
        if ratio < ch.min_contrast:
            failures.append(f"{ch.key}: mark/tile only {ratio:.1f}:1")
        print(f"{ch.key:<12} {ch.tile:<9} {ch.mark:<9} {ratio:>8.1f}:1  "
              f"{ch.label or '—':<6} {ch.network}")

    labels = [c.label for c in CHANNELS if c.label]
    if len(labels) != len(set(labels)):
        failures.append("duplicate channel labels")
    if sum(1 for c in CHANNELS if c.label is None) != 1:
        failures.append("exactly one channel (production) must be unlabelled")

    # Two builds that share a tile cannot be told apart at launcher size.
    fills = [c.gradient or c.tile for c in CHANNELS]
    if len(fills) != len(set(fills)):
        failures.append("two channels share a tile")
    solid = [c for c in CHANNELS if not c.gradient]
    for a, b in [(c, o) for c in solid for o in solid if c.key < o.key]:
        if delta_e(a.tile, b.tile) <= 25:
            failures.append(f"{a.key} and {b.key} tiles are too close to tell apart")
    for ch in CHANNELS:
        if ch.internal and len(ch.label or "") != 1:
            failures.append(f"{ch.key}: an internal build carries exactly one letter")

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
