#!/bin/bash
set -eu
cd "$(dirname "$0")"
base="$HOME/Library/Application Support/VenueUSB"
label=local.venueusb.autodisplay
job="$HOME/Library/LaunchAgents/$label.plist"
test -s "$base/device-id" && test -x "$base/adb" || exit 1
check_display() {
  [ -x "$base/arrange" ] || return 0
  read -r lid topology primary < <("$base/arrange" probe)
  if [ "$lid" != open ] || [ "$topology" = solo ]; then
    echo "请先开盖并确认内屏可用，避免中断唯一的显示器" >&2
    exit 1
  fi
}
check_display
bash build-settings.sh
bash build-cursor.sh "$base/cursor.jar.next"
receiver="/Applications/Venue Touch.app/Contents/MacOS/VenueTouch"
for source in pad/*.swift; do
  if [ ! -x "$receiver" ] || [ "$source" -nt "$receiver" ]; then
    VENUE_TOUCH_OUTPUT="/Applications/Venue Touch.app" bash pad/build.sh
    break
  fi
done
/usr/bin/swiftc arrange.swift -o "$base/arrange.next"
check_display
if launchctl print "gui/$UID/$label" >/dev/null 2>&1; then
  oldpid=$(launchctl print "gui/$UID/$label" | awk '/^[[:space:]]*pid = [0-9]+$/ {print $3; exit}')
  launchctl bootout "gui/$UID/$label"
  # bootout can return before the old controller has restored the tablet.
  for i in {1..60}; do
    if [ -z "$oldpid" ] || ! kill -0 "$oldpid" 2>/dev/null; then break; fi
    sleep .25
  done
fi
mv "$base/arrange.next" "$base/arrange"
mv "$base/cursor.jar.next" "$base/cursor.jar"
install -m 600 controller.py relay.py cursor.py pacing.py standby.py guard.sh "$base/"
/usr/bin/python3 - "$base" "$job" "$label" <<'PY'
from pathlib import Path
import sys,plistlib
base,job,label=sys.argv[1:]
desc=dict(Label=label,ProgramArguments=['/usr/bin/python3',base+'/controller.py'],RunAtLoad=True,KeepAlive=True,LimitLoadToSessionType='Aqua',ThrottleInterval=8,StandardErrorPath=str(Path.home()/'Library/Logs/VenueUSB-errors.log'),ExitTimeOut=12)
Path(job).write_bytes(plistlib.dumps(desc))
PY
plutil -lint "$job"
for i in {1..5}; do
  if launchctl bootstrap "gui/$UID" "$job"; then exit 0; fi
  sleep 1
done
echo "无法启动 VenueUSB，请检查 $job" >&2
exit 1
