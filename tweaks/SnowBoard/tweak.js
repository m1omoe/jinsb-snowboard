// SnowBoard for jinsb - unofficial port, v0.1.0
//
// What this is: the icon-swap core of SnowBoard / SnowBoard Lite, rewritten
// as a jinsb JavaScript tweak. A theme is embedded in the package as
// bundle-id -> base64 PNG (see tools/build_theme.py); jinsb packages are
// capped at 2 MB, so icons are baked at 180px, palette-quantised and
// pre-rounded at build time.
//
// How it themes, following the SnowBoard Lite themer (Cyanide) rung-1 path:
//   1. Hook the icon model's image generation
//      (makeIconImageWithInfo:... / iconImageWithInfo:...) and return the
//      themed UIImage for known bundle ids. This covers home screen, dock,
//      folders and any other place SpringBoard asks the model for an image.
//   2. Sweep visible SBIconViews and push the image through
//      setOverrideImage: + the flat contents path (light appearance,
//      showsSquareCorners, updateImageContentsWithImage:...), seeding
//      SBHIconImageCache so layout passes do not revert to the native icon.
//      This covers icons whose native image was already cached before the
//      tweak started, and repairs contents reset by app launch/resume.
//   3. A debounced sweep after SBIconView setIcon: picks up newly created
//      icon views (page swipe, folder open, App Library).
//
// Not ported (no jinsb equivalent / out of scope for v0.1): theme importer
// UI, multiple stacked themes, IconServices seeding for notifications,
// badge/mask/calendar-date/clock-hand theming, folder-icon theming.
// Clock and Calendar are left live by default (see the pref).
//
// Turning the tweak off restores override images on visible icons; images
// seeded into SBHIconImageCache can survive until the next respring.

const THEME_NAME = "/*__THEME_NAME__*/";
const PART = /*__PART__*/0; // split-theme part index, staggers sweeps
const THEME = /*__THEME__*/{};

let enabled = true;
let logBudget = 24;
let lastSweepCount = -1;
let lastSweepAt = 0;
let sweepPending = false;
const images = {};

function note() {
  if (logBudget <= 0) return;
  logBudget--;
  log.apply(null, arguments);
}

function responds(obj, sel) {
  try { return !!(obj && obj.respondsToSelector_(sel)); } catch (e) { return false; }
}

function clockCalendarOn() {
  try { return pref("clockCalendar") === true; } catch (e) { return false; }
}

function themed(bundle) {
  if (!bundle || !THEME[bundle]) return false;
  if (!clockCalendarOn() &&
      (bundle === "com.apple.mobiletimer" || bundle === "com.apple.mobilecal")) return false;
  return true;
}

function bundleForIcon(icon) {
  try {
    if (responds(icon, "application")) {
      const app = icon.application();
      if (app && responds(app, "bundleIdentifier")) {
        const b = app.bundleIdentifier();
        if (typeof b === "string" && b) return b;
      }
    }
  } catch (e) {}
  return null;
}

function bundleForView(view) {
  try {
    if (responds(view, "applicationBundleIdentifier")) {
      const b = view.applicationBundleIdentifier();
      if (typeof b === "string" && b.indexOf(".") > 0) return b;
    }
  } catch (e) {}
  try {
    if (responds(view, "icon")) return bundleForIcon(view.icon());
  } catch (e) {}
  return null;
}

function imageFor(bundle) {
  if (images[bundle]) return images[bundle];
  let b64 = THEME[bundle];
  if (typeof b64 === "string" && b64.charAt(0) === "@") {
    // Alias: same image as another bundle in this part (dedupe).
    const img = imageFor(b64.slice(1));
    if (img) images[bundle] = img;
    return img;
  }
  if (!b64) return null;
  const NSData = cls("NSData");
  const UIImage = cls("UIImage");
  if (!NSData || !UIImage) { note("SnowBoard: no NSData/UIImage class"); return null; }
  let img = null;
  try {
    const data = NSData.alloc().initWithBase64EncodedString_options_(b64, 0);
    if (!data) return null;
    try { img = UIImage.imageWithData_scale_(data, device.scale || 3); } catch (e) {}
    if (!img) { try { img = UIImage.imageWithData_(data); } catch (e) {} }
  } catch (e) {
    note("SnowBoard: image decode failed", bundle, String(e));
    return null;
  }
  if (img) {
    // The image is autoreleased in SpringBoard; keep it for the session.
    try { img.retain(); } catch (e) {}
    images[bundle] = img;
  }
  return img;
}

function lightAppearance() {
  try {
    const Appearance = cls("SBHIconImageAppearance");
    if (Appearance && responds(Appearance, "lightAppearance")) return Appearance.lightAppearance();
  } catch (e) {}
  return null;
}

function pushView(view) {
  const bundle = bundleForView(view);
  if (!themed(bundle)) return 0;
  const img = imageFor(bundle);
  if (!img) return 0;
  try {
    const iiv = responds(view, "_iconImageView") ? view.call("_iconImageView") : null;
    const light = lightAppearance();
    if (iiv) {
      // Seed SBHIconImageCache so the render pipeline keeps the themed
      // image across layout passes.
      try {
        const icon = responds(view, "icon") ? view.icon() : null;
        const cache = responds(iiv, "iconImageCache") ? iiv.iconImageCache() : null;
        const appearance = responds(iiv, "effectiveIconImageAppearance")
          ? iiv.effectiveIconImageAppearance() : null;
        if (icon && cache && appearance &&
            responds(cache, "cacheImage:forIcon:imageAppearance:")) {
          cache.call("cacheImage:forIcon:imageAppearance:", img, icon, appearance);
        }
        if (icon && cache && light &&
            responds(cache, "cacheImage:forIcon:imageAppearance:")) {
          cache.call("cacheImage:forIcon:imageAppearance:", img, icon, light);
        }
      } catch (e) {}
      // Force the flat contents path that reads overrideImage.
      try {
        if (light && responds(view, "setOverrideIconImageAppearance:")) {
          view.call("setOverrideIconImageAppearance:", light);
        }
        if (responds(iiv, "setShowsSquareCorners:")) iiv.setShowsSquareCorners_(true);
      } catch (e) {}
    }
    if (!responds(view, "setOverrideImage:")) return 0;
    view.setOverrideImage_(img);
    if (iiv && light && responds(iiv, "updateImageContentsWithImage:imageAppearance:animated:")) {
      iiv.call("updateImageContentsWithImage:imageAppearance:animated:", img, light, false);
    } else if (iiv && responds(iiv, "setDisplayedImage:")) {
      iiv.setDisplayedImage_(img);
    }
    // showsSquareCorners exposes the full bounds; reapply a rounded mask.
    if (iiv && responds(iiv, "layer")) {
      const layer = iiv.layer();
      const bounds = responds(iiv, "bounds") ? iiv.bounds() : null;
      const w = bounds && bounds[2] > 1 ? bounds[2] : 60;
      if (layer && responds(layer, "setCornerRadius:")) layer.setCornerRadius_(w * 0.225);
      if (layer && responds(layer, "setMasksToBounds:")) layer.setMasksToBounds_(true);
    }
    return 1;
  } catch (e) {
    note("SnowBoard: push failed", bundle, String(e));
    return 0;
  }
}

function restoreView(view) {
  try {
    const bundle = bundleForView(view);
    if (!bundle || !THEME[bundle]) return;
    if (responds(view, "setOverrideImage:")) view.setOverrideImage_(null);
    if (responds(view, "setOverrideIconImageAppearance:")) {
      view.call("setOverrideIconImageAppearance:", null);
    }
    const iiv = responds(view, "_iconImageView") ? view.call("_iconImageView") : null;
    if (iiv && responds(iiv, "setShowsSquareCorners:")) iiv.setShowsSquareCorners_(false);
    if (iiv && responds(iiv, "layer")) {
      const layer = iiv.layer();
      if (layer && responds(layer, "setCornerRadius:")) layer.setCornerRadius_(0);
      if (layer && responds(layer, "setMasksToBounds:")) layer.setMasksToBounds_(false);
    }
    if (responds(view, "_updateIconImageViewAnimated:")) {
      view.call("_updateIconImageViewAnimated:", false);
    }
  } catch (e) {}
}

function sweep() {
  if (!enabled) return;
  lastSweepAt = Date.now();
  let applied = 0;
  let seen = 0;
  for (const view of views("SBIconView")) {
    seen++;
    applied += pushView(view);
  }
  if (applied !== lastSweepCount) {
    lastSweepCount = applied;
    log("SnowBoard: sweep themed", applied, "of", seen, "icon views");
  }
}

function restoreAll() {
  for (const view of views("SBIconView")) restoreView(view);
  lastSweepCount = -1;
}

function scheduleSweep() {
  if (sweepPending || !enabled) return;
  sweepPending = true;
  after(0.4, () => { sweepPending = false; sweep(); });
}

// 1. Icon model image generation.
function modelHook(self, orig) {
  if (!enabled) return orig();
  const bundle = bundleForIcon(self);
  if (!themed(bundle)) return orig();
  const img = imageFor(bundle);
  if (!img) return orig();
  note("SnowBoard: model image", bundle);
  return img;
}

const MODEL_HOOKS = [
  ["SBApplicationIcon", "makeIconImageWithInfo:traitCollection:context:options:"],
  ["SBApplicationIcon", "iconImageWithInfo:traitCollection:context:options:"],
  ["SBApplicationIcon", "iconImageWithInfo:traitCollection:options:"],
  ["SBLeafIcon", "makeIconImageWithInfo:traitCollection:context:options:"],
  ["SBLeafIcon", "iconImageWithInfo:traitCollection:context:options:"],
  ["SBLeafIcon", "iconImageWithInfo:traitCollection:options:"],
  ["SBIcon", "makeIconImageWithInfo:traitCollection:context:options:"],
  ["SBIcon", "iconImageWithInfo:traitCollection:context:options:"],
  ["SBIcon", "iconImageWithInfo:traitCollection:options:"],
];
for (const pair of MODEL_HOOKS) {
  let ok = false;
  try { ok = hook(pair[0], pair[1], modelHook); } catch (e) {}
  log("SnowBoard: hook", pair[0], pair[1], ok ? "ok" : "missing");
}

// 2. New icon views (page swipe, folder, App Library).
try {
  const ok = hook("SBIconView", "setIcon:", (self, orig) => {
    orig();
    scheduleSweep();
  });
  log("SnowBoard: hook SBIconView setIcon:", ok ? "ok" : "missing");
} catch (e) {}

log("SnowBoard", THEME_NAME, "part", PART + 1, Object.keys(THEME).length, "icons",
    device.model || "?", device.system || "?");

after(1.5 + PART * 0.7, sweep);

// 3. Periodic repair sweep (contents reset by launch/resume, cache expiry).
every(5, () => {
  if (!enabled) return;
  let interval = 10;
  try { interval = Number(pref("repaintSeconds")); } catch (e) {}
  if (!(interval > 0)) return;
  if (Date.now() - lastSweepAt >= (interval + PART) * 1000) sweep();
});

onPrefs(() => {
  restoreAll();
  if (enabled) after(0.3, sweep);
});

onSwitch((on) => {
  enabled = on;
  if (on) sweep();
  else restoreAll();
});
