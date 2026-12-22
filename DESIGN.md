# Icon design language

A user should be able to tell, from the icon alone, whether the app in front of
them is talking to the real Polkadot network. A developer with every build
installed should be able to tell them apart on a home screen. Everything below
serves those two.

## Three rules

**1. A black or white tile is a public build, and says which network.**

| Tile | Meaning |
| --- | --- |
| Black | Real Polkadot. Your funds, your identity, your reputation. |
| White | A test network. Nothing here is real. |

**2. A coloured tile is an internal build.** Each internal build has its own
colour from [polkadot.com/brand](https://polkadot.com/brand/), so no two of them
look alike at launcher size. A user who installs only public builds never sees
one.

**3. The label says which build it is.** It is set in the mark's hollow centre:
three letters on a public build, one large letter on an internal one, because one
letter can still be read at 48px. Production has no label — so a plain black icon
means exactly one thing: a release build on mainnet.

The Polkadot mark itself never changes: same artwork, same size, same position,
in every variant. It is only ever black or white, as the brand page asks. White is
the default, and black replaces it where white fails 4.5:1 against the tile.
Nightly sets white explicitly: white on brand blue is 3.7:1, above the 3:1 floor
for graphics and large text, and it keeps nightly apart from the black-marked
builds without relying on colour.

## The channels

| Channel | Tile | Mark | Label | Launcher name | Shipped by |
| --- | --- | --- | --- | --- | --- |
| `production` | black | white | — | Polkadot | release builds |
| `devnet` | white | black | `DEV` | Polkadot | PCF public DEV builds, on the Products Devnet (runs on Paseo) |
| `nightly` | blue `#3D82F1` | white | `N` | Nightly Parity | Parity nightly builds |
| `safetynet` | yellow `#FFF044` | black | `S` | Safetynet | Parity Safetynet builds: the nightly network with the release feature set |
| `debug` | orange `#FF7600` | black | `D` | Debug Parity | Parity debug builds made by CI |
| `local` | brand gradient | black | `L` | Local | debug builds made on a developer machine |

The launcher name puts the build first, because a launcher cuts a long name off at
the end: "Polkadot (Nightly)" shows as "Polkadot (N…".

Brand pink `#F2517A` is free for the next internal build. Brand navy is not used
because it reads as the black tile, and brand grey because it reads as the white one.

Devnet runs on Paseo — they are one network, not two, so there is one channel for
them and no separate `PAS` variant.

## Geometry

All fractions of the tile edge, so the system is resolution-independent.

| Constant | Value | Note |
| --- | --- | --- |
| Mark height | `402/512` (78.5%) | measured off the shipped production icon, so `production` here is a faithful rebuild rather than a redraw |
| Corner radius | 22.5% | |
| Label height | 11.5% | three letters, Unbounded Bold; shrinks automatically if the label does not fit |
| Letter height | 35.5% of the mark | one letter, Geist ExtraBold |
| Android foreground | 55% | keeps the mark inside the 66dp guaranteed-visible circle of the 108dp adaptive canvas |

The label is **not** centred on the tile. It is centred on the mark's hollow
middle, which sits about 7% right of centre — the generator measures the widest
run of empty columns across the middle band and places the label there. Centring
on the tile instead collides with the left-hand petals. This is also where the
existing dev icon puts its wordmark; the offset is the logo's real optical gap,
not a nudge.

## What this cannot express

**Runtime network switching.** The official Parity app has a "Products Devnet"
selector, so a black-tile build can be pointed at a test network while still
showing the production icon. The icon is baked at build time and cannot follow
that. It answers *which build am I running*, not *which network is it currently
on*. Where the network is switchable at runtime, the app has to say so in the UI —
the icon will not.

**Colour, where the system removes it.** iOS tinted and clear icons are drawn in
one colour. The letter is what tells the internal builds apart there.

## Regenerating

```
python3 tools/generate_variants.py           # writes variants/
python3 tools/generate_variants.py --check   # verify contrast + rules, write nothing
```

`--check` fails the run if a mark drops below its contrast floor (4.5:1 on a public
build, 3:1 on an internal one), if two channels share a tile or a label, if two
tiles are too close to tell apart, if an internal build does not carry exactly one
letter, or if more than one channel is unlabelled.

Adding a channel means adding one `Channel(...)` row to `CHANNELS` in
`tools/generate_variants.py`. Nothing else in the script is channel-aware.

Requires ImageMagick (SVG rasterisation), Pillow and fontTools. The three-letter
label is set in Unbounded Bold, read from the iOS client's font directory or from
`BRAND_FONT`. The one-letter label is set in Geist ExtraBold, read from
`~/Library/Fonts/Geist-ExtraBold.ttf` or from `GEIST_FONT`.

## Output

Per channel, under `variants/<channel>/`:

- `png/` — 1024, 512, 256, 128, 64
- `android/` — `mipmap-*/ic_launcher_foreground.webp` (adaptive) and
  `ic_launcher.webp` (legacy) at all five densities, the `mipmap-anydpi-v26`
  adaptive XML, and `values/ic_launcher_background.xml` (`drawable/` for the gradient)
- `desktop/` — `icon.png` at 1024 and a multi-size `icon.ico`. No `.icns`:
  electron-builder derives macOS icons from the 1024px PNG, and ImageMagick on
  Linux cannot write the format anyway
- `ios/AppIcon<Suffix>.icon/` — Icon Composer bundle (layer spec + SVG art),
  matching how the shipped `AppIcon.icon` is authored

`variants/contact-sheet.png` shows all six at 256px and again at 48px.

## Wiring

The PCF DEV builds on all three clients are wired to `devnet`, and the release
builds to `production`. The internal builds are Parity's, and are wired in
[trinity-user-agents](https://github.com/paritytech/trinity-user-agents) (nightly,
debug and local on both mobile clients, Safetynet on iOS) and in
[polkadot-android-community](https://github.com/paritytech/polkadot-android-community)
(Safetynet on Android). The Android clients carry the same artwork as vector
drawables instead of the rasters here.
