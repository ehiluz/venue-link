#!/bin/bash
set -eu
cd "$(dirname "$0")"
root="$PWD/../../.tooling"
if [ -x "$root/jdk/bin/javac" ]; then export JAVA_HOME="$root/jdk"; fi
sdk="${ANDROID_HOME:-$root/android-sdk}"
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
"${JAVA_HOME:?Set JAVA_HOME to JDK 17}/bin/javac" --release 8 -g:none -d "$out" CursorBridge.java BrightnessBridge.java
"$sdk/build-tools/35.0.0/d8" --min-api 22 --lib "$sdk/platforms/android-35/android.jar" --output "$out/cursor.jar" "$out/CursorBridge.class" "$out/BrightnessBridge.class"
install -m 600 "$out/cursor.jar" "$1"
