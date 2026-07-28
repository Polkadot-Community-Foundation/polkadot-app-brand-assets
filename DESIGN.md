# Icon design language

A user should be able to tell, from the icon alone, whether the app in front of
them is talking to the real Polkadot network. That is the whole job. Everything
below serves it.

## Two rules

**1. The tile says which network.**

| Tile | Meaning |
| --- | --- |
| Black | Real Polkadot. Your funds, your identity, your reputation. |
| White | A test network. Nothing here is real. |

**2. The label says which build channel.** Three letters, set in the mark's
hollow centre. Production has no label — so a plain black icon means exactly one
thing: a release build on mainnet. Every other icon carries a mark of some kind.

The Polkadot mark itself never changes: same artwork, same size, same position,
in every variant. Only its colour flips, and that is derived, not chosen — the
mark takes white unless white fails 4.5:1 against the tile, in which case it
takes black. On a two-colour system that resolves to white-on-black and
black-on-white, both at 21:1.

## The channels

| Channel | Tile | Mark | Label | Network | Shipped by |
| --- | --- | --- | --- | --- | --- |
| `production` | black | white | — | Polkadot mainnet | Parity release builds |
| `nightly` | black | white | `NGT` | Polkadot mainnet | Parity nightly builds |
| `devnet` | white | black | `DEV` | Products Devnet (runs on Paseo) | PCF public DEV builds |
| `debug` | white | black | `DBG` | whatever the developer points it at | local debug builds |

Devnet runs on Paseo — they are one network, not two, so there is one channel for
them and no separate `PAS` variant.

## Geometry

All fractions of the tile edge, so the system is resolution-independent.

| Constant | Value | Note |
| --- | --- | --- |
| Mark height | `402/512` (78.5%) | measured off the shipped production icon, so `production` here is a faithful rebuild rather than a redraw |
| Corner radius | 22.5% | |
| Label cap height | 11.5% | shrinks automatically if the label does not fit |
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

**Channels sharing a tile, at launcher size.** `devnet` and `debug` share a white
tile (and `production`/`nightly` a black one), differing only by label — which
stops being readable somewhere below 128px. At 48px each pair is one icon. That
is a deliberate trade for staying monochrome: the distinction that matters at a
glance — real network or not — is carried by the tile and survives at any size.
If channel-level distinction at launcher size is ever needed, give them separate
tile colours; the generator is a table and that is a one-line change.

## Regenerating

```
python3 tools/generate_variants.py           # writes variants/
python3 tools/generate_variants.py --check   # verify contrast + rules, write nothing
```

`--check` fails the run if a mark drops below 4.5:1, if two channels share a
label, if more than one channel is unlabelled, or if a tile other than black or
white creeps into the table. It also prints a note for every pair of channels
that share a tile, so the small-size collision above is stated out loud rather
than discovered later.

Adding a channel means adding one `Channel(...)` row to `CHANNELS` in
`tools/generate_variants.py`. Nothing else in the script is channel-aware.

Requires ImageMagick (SVG rasterisation) and Pillow. The label is set in
Unbounded Bold, read from the iOS client's font directory.

## Output

Per channel, under `variants/<channel>/`:

- `png/` — 1024, 512, 256, 128, 64
- `android/` — `mipmap-*/ic_launcher_foreground.webp` (adaptive) and
  `ic_launcher.webp` (legacy) at all five densities, the `mipmap-anydpi-v26`
  adaptive XML, and `values/ic_launcher_background.xml`
- `desktop/` — `icon.png` at 1024 and a multi-size `icon.ico`. No `.icns`:
  electron-builder derives macOS icons from the 1024px PNG, and ImageMagick on
  Linux cannot write the format anyway
- `ios/AppIcon<Suffix>.icon/` — Icon Composer bundle (layer spec + SVG art),
  matching how the shipped `AppIcon.icon` is authored

`variants/contact-sheet.png` shows all five at 256px and again at 48px.

## Wiring required

Generating the icons is not enough — **all three clients currently ship the
production icon on their public DEV build.** The existing dev art is wired to
Parity's internal debug variants; the PCF `io.pcf.*` builds were added later
without icon wiring.

| Client | Why the DEV build shows the prod icon | Fix |
| --- | --- | --- |
| iOS | `project.pbxproj` resolves `AppIcon$(ICON_SUFFIX)`. `ICON_SUFFIX = Dev` is set in `polkadot-app.debug.xcconfig` and `.devci.xcconfig` — but **not** in `polkadot-app.dev.xcconfig`, the config carrying `BUNDLE = io.pcf.polkadotapp`. It falls back to empty, resolving to `AppIcon`. | Add `ICON_SUFFIX = Dev` to `polkadot-app.dev.xcconfig` (and `Nightly` to the nightly config). |
| Android | Build types `dev` (`io.pcf.polkadotapp.dev`) and `nightly` have no `res/mipmap-*` of their own, so both inherit `app/src/main/res` — the production icon. Only `app/src/debug/res` carries the badged one. | Drop `variants/devnet/android/` into `app/src/dev/res/`, `variants/nightly/android/` into `app/src/nightly/res/`. |
| Desktop | `electron-builder.js` hardcodes `${folders.resources}/icons/icon.png`, with no channel branch — even though `config/index.js` already branches on `BUILD_CHANNEL === 'dev'` for `title` and `appId`, and `release.yaml` sets `BUILD_CHANNEL: dev`. | Branch the icon path on `BUILD_CHANNEL` the same way `title`/`appId` already do. |

One more on desktop: `src/features/app-shell/ui/Favicon.tsx` selects the dev
favicon via `isDev()`, which is `import.meta.env.MODE === 'development'`. The
release workflow builds with `npm run build` (production mode), so the shipped
DEV build never uses `favicon.dev.png` either. That check should read
`BUILD_CHANNEL`, not the Vite mode.

Also worth clearing while in there: `app/src/debug/res/drawable/ic_launcher_background.xml`
in the Android client is still the stock Android Studio green-grid placeholder
(`#3DDC84`), not brand.
