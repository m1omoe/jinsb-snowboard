# SnowBoard for jinsb

Unofficial port of SnowBoard's icon theming to [34306/jinsb](https://github.com/34306/jinsb)
(iOS 27.0-27.2.1 SpringBoard tweak manager), as a JavaScript tweak package.
Not affiliated with SparkDev (SnowBoard) or 34306 (jinsb).

Status: **v0.2.0 - full Smartisan Replay theme (2,355 icons) split into
27 packages** because jinsb caps each package at 2 MB. Install and enable
every part (`SnowBoard 全量 1/27` ... `27/27`); part 1 carries the common
icons and updates the old single-package v0.1.0. Alternate-icon variants
(Variant2-7 in the deb) are not included. Not yet device-verified end to
end. The script logic is
syntax-checked and mock-tested locally; which icon-model selectors exist on
iOS 27.0.1 and whether the override path sticks can only be confirmed from
the jinsb log on a real phone. The script logs every hook it registers
(`ok` / `missing`), the first model-image hits, and each sweep's themed
count - send that log back to iterate.

## How it works

Following the SnowBoard Lite themer's rung-1 path (Cyanide):

1. Hooks the icon model's image generation
   (`makeIconImageWithInfo:traitCollection:context:options:` and the
   `iconImageWithInfo:...` variants on `SBApplicationIcon` / `SBLeafIcon` /
   `SBIcon`) and returns the themed `UIImage` for known bundle ids.
2. Sweeps visible `SBIconView`s (jinsb caps `views()` at 64) and pushes the
   image via `setOverrideImage:` plus the flat-contents path (light
   appearance, `showsSquareCorners`, `updateImageContentsWithImage:...`),
   seeding `SBHIconImageCache` so layout passes do not revert it.
3. A debounced sweep after `SBIconView setIcon:` covers newly created icon
   views; a periodic repair sweep (pref, default 10s) covers contents reset
   by app launch/resume.

Clock and Calendar stay live by default; a pref themes them statically.

## Themes

jinsb packages are capped at 2 MB and there is no theme importer, so a theme
is embedded in the package as bundle-id -> base64 PNG. Icons are baked at
180px (60pt @3x), rounded at 22.5% and palette-quantised at build time.
The bundled build embeds the Smartisan Replay slim set (107 icons, theme by
Chclt, via smartisan-re/smartisan-replay-ios-jailbreak) at 824 KB total.

Build your own from any SnowBoard theme zip / `.theme` folder / IconBundles
folder:

    python3 tools/build_theme.py MyTheme.zip --name "My Theme" --out source

The build fails loudly if the package would exceed jinsb's 2 MB cap; slim
the icon set or pass `--size 144`. Full multi-thousand-icon themes do not
fit - that is a jinsb package limit, not a script limit.

## Install

Host the `source/` folder on any web server (GitHub Pages or a raw GitHub
repo both work) and add its address in jinsb's Sources tab, e.g.

    https://raw.githubusercontent.com/<you>/jinsb-snowboard/main/source/

then install SnowBoard and enable it. To roll back, disable or uninstall
the tweak in jinsb; images seeded into `SBHIconImageCache` can survive
until the next respring.

## Not ported

Theme importer UI, multiple stacked themes, IconServices seeding
(notification icons), badge/mask/calendar-date/clock-hand theming,
folder-icon theming, dark/tinted icon variants (the same image is returned
for every appearance).
