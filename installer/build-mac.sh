#!/bin/bash
set -eu
cd "$(dirname "$0")/../scripts/venue-usb"
out="$PWD/../../dist/mac"
mkdir -p "$out"
VENUE_LINK_OUTPUT="$out" bash build-settings.sh
VENUE_TOUCH_OUTPUT="$out/Venue Touch.app" bash pad/build.sh
swiftc arrange.swift -o "$out/arrange"
bash build-cursor.sh "$out/cursor.jar"
cp controller.py relay.py cursor.py standby.py pacing.py guard.sh "$out/"
