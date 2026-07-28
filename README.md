# polkadot-app-brand-assets

Collected app icons and product logos for the PCF Polkadot App suite, copied
verbatim from the repos that ship them. This repo is a **read-only mirror for
design work** — nothing builds from it. The source repos remain authoritative;
if you change an icon, change it there and re-sync here.

**[DESIGN.md](DESIGN.md) is the design language** for build/network variants:
black tile = real Polkadot, white tile = a test network, three-letter label for
the build channel. `variants/` holds the generated, platform-ready output for
every channel; regenerate with `python3 tools/generate_variants.py`.

Note that all three clients currently ship the **production** icon on their
public DEV build — see the wiring table at the end of DESIGN.md.

## Layout

```
DESIGN.md          the variant design language
tools/             generator — CHANNELS table is the whole system
variants/          generated per-channel output (png, android, ios, desktop)
clients/
  android/prod/    launcher icon for release/nightly builds  (app/src/main/res)
  android/dev/     launcher icon for debug/.dev builds       (app/src/debug/res)
  ios/             Icon Composer bundles (AppIcon + AppIconDev)
  desktop/         Electron app icons + in-app favicons
products/
  <app>/icon.png   the square icon each product publishes in its
                   polkadot-app-deploy manifest (uploaded to Bulletin, shown in
                   the Browse directory and on the app's install card)
```

## Provenance

All paths below are relative to `~/Projects/PCF/<repo>`. Commits are the
checkout the assets were taken from.

### Clients

| Asset set | Source repo | Commit | Source path |
| --- | --- | --- | --- |
| `clients/android/prod` | `polkadot-android-community` | `869da89` | `app/src/main/res/{mipmap-*,drawable,values}` |
| `clients/android/dev` | `polkadot-android-community` | `869da89` | `app/src/debug/res/{mipmap-*,drawable}` |
| `clients/ios/AppIcon.icon` | `polkadot-ios-community` | `b5380d7` | `polkadot-app/AppIcon.icon` |
| `clients/ios/AppIconDev.icon` | `polkadot-ios-community` | `b5380d7` | `polkadot-app/AppIconDev.icon` |
| `clients/desktop/{icon.png,icon.ico,icns.icns}` | `polkadot-desktop-community` | `ecc3309` | `main/resources/icons/` |
| `clients/desktop/favicon*.png` | `polkadot-desktop-community` | `ecc3309` | `src/` |

### Products

| App | Display name | Source repo | Commit | Source path | Size |
| --- | --- | --- | --- | --- | --- |
| `browse` | Browse | `browse` | `8c889c6` | `app/icon.png` | 512×512 |
| `localdot` | LocalDOT | `localdot-community` | `322b521` | `apps/web/icon.png` | 400×400 |
| `w3spay` | W3S Receipts | `w3spay` | `06af6d8` | `icon.png` | 1024×1024 |
| `w3spay-admin` | W3sPay Admin | `w3spay-admin` | `f3dd45b` | `icon.png` | 1024×1024 |
| `w3s-payment-processor` | W3sPay Payment Processor | `w3s-payment-processor` | `acf7da2` | `icon.png` | 512×512 |
| `surveys` | Surveys | `simple-survey` | `7dab87c` | `assets/icon.png` | 512×512 |
| `feedback-board` | Feedback Board | `feedback-board` | `4a31130` | `assets/icon.png` | 512×512 |
| `playground` | playground.dot | `playground-app-community` | `3c6cdb3` | `assets/icon.png` | 128×128 |
| `festival-attendee` | Web3 Summit App | `festival` | `c1fc364` | `packages/attendee/public/icon.png` | 512×512 |
| `festival-admin` | Web3 Summit Admin | `festival` | `c1fc364` | `packages/admin/public/icon.png` | 512×512 |
| `t3rminal` | t3rminal | `t3rminal` | `9c077f7` | `icon.png` | 400×400 |

## Notes and gaps

Things a designer picking this up should know. None of these were changed here —
they are reported as found.

- **Two products have no icon at all.** `game-results-webview` and
  `pocket-collectibles-webview` both declare `icon: { path: "./assets/icon.png" }`
  in their `polkadot-app-deploy.config.ts`, but the file does not exist — the
  config comments in both repos say `NEEDS ICON FROM USER`. Manifest publish
  fails loudly until a square PNG is dropped there.
- **`t3rminal` and `localdot` ship the identical file** (same md5). It is the
  generic white-on-black Polkadot mark, not a per-app logo — effectively a
  placeholder in both.
- **`playground` is only 128×128**, well below the 512–1024 the other products
  use. It will look soft on the install card.
- **No icon and no deploy manifest** for `mercado-community`,
  `Rock-Paper-Scissors`, `playground-app-template`, `playground-tutorial`, or the
  DotNS UI. These have no `polkadot-app-deploy.config.*`, so they publish a
  legacy contenthash only — no icon, display name, or `app.<domain>.dot` subname.
- **Android prod vs dev are structurally different.** Prod's adaptive icon is a
  vector foreground (`drawable/ic_launcher_foreground.xml`) over a flat
  `#000000` colour; its rasters are the legacy pre-API-26 `ic_launcher.webp` /
  `ic_launcher_round.webp`. Dev's adaptive icon is a raster foreground
  (`mipmap-*/ic_launcher_foreground.webp`, the Polkadot mark with a "Dev" badge)
  over `drawable/ic_launcher_background.xml` — which is still the **stock Android
  Studio green grid placeholder** (`#3DDC84`). It is mostly hidden behind the
  foreground's own black tile, but it is template leftover, not brand.
- **iOS icons are Icon Composer `.icon` bundles**, not `.appiconset` — each is an
  `icon.json` layer spec plus SVG source art (`antologo.svg`; the dev variant
  adds `devlogo 2.svg`). There are no rendered PNGs to copy; Xcode composes them
  at build time.

## Re-syncing

There is no automation. To refresh, re-copy from the source paths in the tables
above and update the commit column.

## License and attribution

Licensed under **GPL-3.0** — see [LICENSE](LICENSE).

The artwork in `clients/` and `products/` was not created here. It is copied
verbatim from the repos listed in the provenance tables above, all of which are
public and ship a GPL-3.0 licence, and it originates with **Parity
Technologies**. This repo redistributes it under the same terms it arrived
under. `tools/`, `DESIGN.md` and the generated `variants/` are the work of the
Polkadot Community Foundation.

**Trademarks are not covered.** GPL-3.0 grants copyright permissions, not
trademark rights. The Polkadot name and mark are trademarks of their owner;
nothing here grants permission to use them as a brand identifier. These assets
exist so builds within the Polkadot app family can identify themselves
consistently — not as a general-purpose trademark licence.

Unbounded (the label typeface) is not vendored here. The generator reads it from
the iOS client's font directory, or from `BRAND_FONT` if set.
