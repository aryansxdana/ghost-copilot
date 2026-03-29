# apps/desktop/resources — Asset Placeholders

This directory contains static assets bundled into the installer by electron-builder.

## Required Before Packaging

The following files must be replaced with real assets before running `scripts/build-all.sh`.
Placeholder stubs are provided so the repo is self-contained, but they will produce a
default Electron icon in the final installer until replaced.

| File | Format | Size | Notes |
|------|--------|------|-------|
| `icon.icns` | Apple Icon Image | 512×512 (+ retina 1024×1024) | macOS app icon. Generate from a 1024×1024 PNG using `iconutil`. |
| `icon.ico` | Windows Icon | Multi-size: 16,32,48,256 px | Windows installer + taskbar icon. Use https://convertio.co or ImageMagick. |
| `icon.png` | PNG | 512×512 | Linux AppImage icon. Simple 512×512 RGBA PNG. |
| `dmg-background.png` | PNG | 540×380 | DMG window background art. Dark theme recommended. |

## Quick Generation (from a single source PNG)

```bash
# Requires: imagemagick, Xcode command-line tools (macOS)

SRC="your-icon-1024.png"

# PNG (Linux)
cp "$SRC" resources/icon.png

# ICO (Windows) — requires imagemagick
convert "$SRC" -resize 256x256 resources/icon.ico

# ICNS (macOS)
mkdir -p icon.iconset
sips -z 16 16     "$SRC" --out icon.iconset/icon_16x16.png
sips -z 32 32     "$SRC" --out icon.iconset/icon_16x16@2x.png
sips -z 32 32     "$SRC" --out icon.iconset/icon_32x32.png
sips -z 64 64     "$SRC" --out icon.iconset/icon_32x32@2x.png
sips -z 128 128   "$SRC" --out icon.iconset/icon_128x128.png
sips -z 256 256   "$SRC" --out icon.iconset/icon_128x128@2x.png
sips -z 256 256   "$SRC" --out icon.iconset/icon_256x256.png
sips -z 512 512   "$SRC" --out icon.iconset/icon_256x256@2x.png
sips -z 512 512   "$SRC" --out icon.iconset/icon_512x512.png
sips -z 1024 1024 "$SRC" --out icon.iconset/icon_512x512@2x.png
iconutil -c icns icon.iconset -o resources/icon.icns
rm -rf icon.iconset
```

## DMG Background

`dmg-background.png` should be 540×380 px and match the dark UI aesthetic.
A simple dark gradient with the GhostCopilot wordmark and ghost icon is recommended.
The DMG window positions are configured in `electron-builder.config.js`:
- App icon drops at (130, 220)
- /Applications symlink at (410, 220)
