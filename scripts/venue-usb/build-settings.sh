#!/bin/bash
set -eu
cd "$(dirname "$0")"
folder="${VENUE_LINK_OUTPUT:-/Applications}"
app="$folder/Venue Link.app"
stage=$(mktemp -d "$folder/.settings.XXXXXX")
trap 'rm -rf "$stage"' EXIT
bundle="$stage/Venue Link.app"
mkdir -p "$bundle/Contents/MacOS" "$bundle/Contents/Resources"
swift SettingsIcon.swift "$stage/AppIcon.iconset"
iconutil -c icns "$stage/AppIcon.iconset" -o "$bundle/Contents/Resources/AppIcon.icns"
swiftc -parse-as-library DisplaySettings.swift MenuState.swift TabletStatus.swift VenueMenu.swift -o "$bundle/Contents/MacOS/Venue Link"
cat > "$bundle/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>local.venueusb.displaysettings</string>
<key>CFBundleDisplayName</key><string>Venue Link</string>
<key>CFBundleName</key><string>Venue Link</string>
<key>CFBundleExecutable</key><string>Venue Link</string>
<key>CFBundleIconFile</key><string>AppIcon.icns</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleVersion</key><string>31</string>
<key>CFBundleShortVersionString</key><string>2.8.1</string>
<key>LSUIElement</key><true/>
<key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
codesign --force --sign - "$bundle"
codesign --verify "$bundle"
if [ -e "$app" ] || [ -L "$app" ]; then
  test ! -L "$app"
  test "$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$app/Contents/Info.plist")" = local.venueusb.displaysettings
  mv "$app" "$stage/previous.app"
fi
if ! mv "$bundle" "$app"; then
  if [ -d "$stage/previous.app" ]; then mv "$stage/previous.app" "$app"; fi
  exit 1
fi
if [ -n "${VENUE_LINK_OUTPUT:-}" ]; then exit 0; fi
# Keep login opt-in unchanged and retire only shortcuts made by older installers.
old="$HOME/Applications/Venue USB"
login="$HOME/Library/LaunchAgents/local.venueusb.menu.plist"
if [ -f "$login" ] && [ ! -L "$login" ] &&
   [ "$(plutil -extract Label raw "$login")" = local.venueusb.menu ]; then
  case "$(plutil -extract ProgramArguments.2 raw "$login")" in
    "$old/Venue Link.app"|"$old/副屏设置.app")
      /usr/libexec/PlistBuddy -c "Set :ProgramArguments:2 $app" "$login" ;;
  esac
fi
open -g "$app" --args --menu-only
for name in "Venue Link.app" "副屏设置.app"; do
  shortcut="$HOME/Desktop/$name"
  if [ -L "$shortcut" ] && [ "$(readlink "$shortcut")" = "$old/$name" ]; then
    unlink "$shortcut"
  fi
  if [ -d "$old/$name" ] && [ ! -L "$old/$name" ] &&
     [ "$(plutil -extract CFBundleIdentifier raw "$old/$name/Contents/Info.plist")" = local.venueusb.displaysettings ]; then
    mv "$old/$name" "$stage/old-$name"
  fi
done
