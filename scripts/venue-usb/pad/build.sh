#!/bin/bash
set -eu
cd "$(dirname "$0")"
output="${VENUE_TOUCH_OUTPUT:-/Applications/Venue Touch.app}"
if [ -e "$output" ] || [ -L "$output" ]; then
  test ! -L "$output"
  test "$(plutil -extract CFBundleIdentifier raw "$output/Contents/Info.plist")" = org.venuereader.VenueTouch
fi
mkdir -p "$(dirname "$output")"
stage=$(mktemp -d "$(dirname "$output")/.touch.XXXXXX")
trap 'rm -rf "$stage"' EXIT
bundle="$stage/Venue Touch.app"
mkdir -p "$bundle/Contents/MacOS"
swiftc -O main.swift ClickSequence.swift SpaceSwipe.swift PageGestures.swift -o "$bundle/Contents/MacOS/VenueTouch"
cat > "$bundle/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>org.venuereader.VenueTouch</string>
<key>CFBundleExecutable</key><string>VenueTouch</string>
<key>CFBundleName</key><string>Venue Touch</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.7</string>
<key>CFBundleVersion</key><string>11</string>
<key>LSUIElement</key><true/>
</dict></plist>
PLIST
codesign --force --sign - "$bundle"
codesign --verify "$bundle"
if [ -d "$output" ]; then mv "$output" "$stage/previous.app"; fi
if ! mv "$bundle" "$output"; then
  if [ -d "$stage/previous.app" ]; then mv "$stage/previous.app" "$output"; fi
  exit 1
fi
