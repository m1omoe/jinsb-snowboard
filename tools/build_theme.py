#!/usr/bin/env python3
"""Build a SnowBoard-for-jinsb package from a SnowBoard theme.

Input:  a SnowBoard theme .zip, a .theme folder, or a folder of
        <bundle-id>.png / <bundle-id>-large.png icons (IconBundles layout).
Output: a jinsb source folder:
          <out>/repo.json
          <out>/packages/<id>-<version>.json   (script with theme embedded)
          <out>/icon.png                       (copied if present beside this tool's ../source)

jinsb refuses packages over 2 MB, so icons are resized (default 180px =
60pt @3x), rounded (22.5% radius, matching SnowBoard Lite), palette
quantised and base64-embedded. If the result is still too big the build
fails and says so instead of emitting a package jinsb will reject:
slim the icon set or pass --size 144.

Usage:
  build_theme.py THEME.zip --name "Smartisan Replay" --out ../source
"""
import argparse
import base64
import hashlib
import io
import json
import os
import re
import sys
import zipfile

from PIL import Image, ImageDraw

MAX_PACKAGE = 2 * 1024 * 1024
BUNDLE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.-]*\.[A-Za-z0-9.-]+$")


def bundle_id(filename):
    name = os.path.basename(filename)
    if not name.lower().endswith(".png"):
        return None
    stem = name[:-4]
    stem = re.sub(r"-(large|small)$", "", stem)
    stem = re.sub(r"@[123]x(~iphone|~ipad)?$", "", stem)
    stem = re.sub(r"(~iphone|~ipad)$", "", stem)
    return stem if BUNDLE_RE.match(stem) else None


def collect(path):
    """Return {bundle_id: png_bytes}, keeping the largest variant per bundle."""
    icons = {}

    def add(name, data):
        bid = bundle_id(name)
        if bid and (bid not in icons or len(data) > len(icons[bid])):
            icons[bid] = data

    if os.path.isfile(path) and path.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            for info in z.infolist():
                if "IconBundles/" in info.filename:
                    add(info.filename, z.read(info.filename))
    elif os.path.isdir(path):
        for root, _dirs, files in os.walk(path):
            if "IconBundles" not in root and os.path.basename(root) != os.path.basename(path.rstrip("/")):
                # still scan: a bare folder of icons is a valid input
                pass
            for f in files:
                if "Bundles" in root and "IconBundles" not in root:
                    continue  # masks / SpringBoard assets are not icons
                with open(os.path.join(root, f), "rb") as fh:
                    add(f, fh.read())
    else:
        sys.exit(f"not a theme zip or folder: {path}")
    return icons


def bake(png_bytes, size):
    im = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    im = im.resize((size, size), Image.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, size - 1, size - 1], radius=round(size * 0.225), fill=255)
    alpha = im.getchannel("A")
    im.putalpha(Image.composite(alpha, Image.new("L", (size, size), 0), mask))
    im = im.quantize(colors=256, method=Image.FASTOCTREE)
    out = io.BytesIO()
    im.save(out, "PNG", optimize=True)
    return out.getvalue()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("theme")
    ap.add_argument("--name", required=True, help="theme display name")
    ap.add_argument("--out", required=True, help="jinsb source folder to write")
    ap.add_argument("--id", default="com.m1omoe.snowboard.jinsb")
    ap.add_argument("--version", default="0.1.0")
    ap.add_argument("--author", default="m1omoe")
    ap.add_argument("--size", type=int, default=180)
    args = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    template = open(os.path.join(here, "..", "tweaks", "SnowBoard", "tweak.js")).read()

    raw = collect(args.theme)
    if not raw:
        sys.exit("no IconBundles icons found in input")
    theme = {}
    for bid in sorted(raw):
        theme[bid] = base64.b64encode(bake(raw[bid], args.size)).decode()
    print(f"{len(theme)} icons baked at {args.size}px")

    script = template.replace("/*__THEME_NAME__*/", args.name)
    script = script.replace("/*__THEME__*/{}", json.dumps(theme, separators=(",", ":")))
    assert "/*__THEME" not in script

    description = (f"SnowBoard icon theming for jinsb, with the {args.name} theme "
                   f"({len(theme)} icons) embedded. Unofficial port.")
    package = {
        "id": args.id,
        "name": "SnowBoard",
        "version": args.version,
        "author": args.author,
        "description": description,
        "section": "Home Screen",
        "prefs": [
            {"title": f"Theme: {args.name} ({len(theme)} icons)", "kind": "note"},
            {"key": "clockCalendar", "title": "Theme Clock & Calendar (static)",
             "kind": "switch", "default": False},
            {"key": "repaintSeconds", "title": "Repair sweep (seconds, 0 = off)",
             "kind": "slider", "default": 10, "min": 0, "max": 30, "step": 5},
        ],
        "script": script,
    }
    data = json.dumps(package, ensure_ascii=False, indent=1).encode()
    if len(data) > MAX_PACKAGE:
        sys.exit(f"package is {len(data)} bytes, over jinsb's {MAX_PACKAGE} cap; "
                 f"slim the icon set or use --size 144")
    print(f"package {len(data)} bytes (cap {MAX_PACKAGE})")

    pkg_dir = os.path.join(args.out, "packages")
    os.makedirs(pkg_dir, exist_ok=True)
    rel = f"packages/{args.id}-{args.version}.json"
    with open(os.path.join(args.out, rel), "wb") as fh:
        fh.write(data)
    repo = {
        "name": "SnowBoard for jinsb",
        "description": description,
        "packages": [{
            "id": args.id, "name": "SnowBoard", "version": args.version,
            "author": args.author, "description": description,
            "section": "Home Screen", "file": rel,
            "sha256": hashlib.sha256(data).hexdigest(),
        }],
        "iconData": base64.b64encode(open(os.path.join(here, "..", "source", "icon.png"), "rb").read()).decode() if os.path.isfile(os.path.join(here, "..", "source", "icon.png")) else "",
    }
    with open(os.path.join(args.out, "repo.json"), "w") as fh:
        json.dump(repo, fh, ensure_ascii=False, indent=1)
    print(f"wrote {args.out}/repo.json and {rel}")


if __name__ == "__main__":
    main()
