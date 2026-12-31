#!/bin/bash
source "$(dirname "$0")/common.sh"
base="$HOME/Library/Application Support/VenueUSB"
action="${1:-}"
if [ -f edition ]; then
  mode=$(cat edition)
  case "$mode" in 2) part=android; title=平板 ;; 3) part=mac; title=Mac ;; *) fail '未知版本' ;; esac
  if [ "$action" = --prepare ]; then prepare "$part"; exit 0; fi
  echo "仅安装 $title 端。请先开盖、停止当前会话并退出菜单，连接已授权平板。"
  if [ -z "$action" ]; then printf '输入 y 继续  '; read -r yes; [ "$yes" = y ] || exit 0; fi
  action=$mode
fi
if [ -z "$action" ]; then
  echo 'Venue Link 2.8.1 · 请先开盖，结束副屏和触控板，退出菜单程序并通过 USB 连接已授权的平板。'
  printf '1 两端安装   2 仅平板   3 仅 Mac 并配对   4 准备离线文件   5 诊断\n请选择 [直接回车退出] '
  read -r action
fi
case "$action" in
  --prepare|4) prepare mac android; echo '离线文件已就绪，请保留整个文件夹。'; exit 0 ;;
  1) prepare mac android ;;
  2) prepare android ;;
  3) prepare mac ;;
  5) prepare; select_tablet
     device shell 'pm path com.peetzweg.opendisplay; pm path org.venuereader.pad'
     if [ -x "$base/python/bin/python3" ]; then "$base/python/bin/python3" -B "$base/controller.py" diagnose; fi
     exit 0 ;;
  *) exit 0 ;;
esac
select_tablet
if [ -s "$base/device-id" ] && [ "$(cat "$base/device-id")" != "$serial" ]; then fail '现有配对与此设备不符，已停止。'; fi
if [ -x "$base/arrange" ]; then
  read -r lid topology primary < <("$base/arrange" probe)
  [ "$lid" = open ] && [ "$topology" = missing ] && [ "$primary" = internal ] || fail '请先开盖，结束副屏并将内屏设为主屏。'
fi
if [ "$action" != 2 ]; then
  [ "$(uname -m)" = x86_64 ] || fail '此包为 Intel Mac 构建。'
  read -r lid topology primary < <(mac/arrange probe)
  [ "$lid $topology $primary" = 'open missing internal' ] || fail '请先开盖并结束副屏，确认内屏为主屏。'
  if pgrep -x 'Venue Link' >/dev/null || pgrep -x VenueTouch >/dev/null; then fail '请先退出 Venue Link 菜单和触控板。'; fi
  for app in mac/*.app; do
    codesign --verify --strict "$app"
    dest="/Applications/${app##*/}"
    [ ! -L "$dest" ] || fail '安装路径为符号链接'
    if [ -e "$dest" ]; then
      [ "$(plutil -extract CFBundleIdentifier raw "$dest/Contents/Info.plist")" = "$(plutil -extract CFBundleIdentifier raw "$app/Contents/Info.plist")" ] || fail "应用标识不符 $dest"
    fi
  done
  if [ -e /Applications/OpenDisplay.app ]; then
    [ "$(plutil -extract CFBundleShortVersionString raw /Applications/OpenDisplay.app/Contents/Info.plist)" = 1.37.1 ] || fail '已有其他版本 OpenDisplay，请自行确认后再安装。'
  else
    mkdir "$work/dmg"
    hdiutil attach -readonly -nobrowse -mountpoint "$work/dmg" cache/OpenDisplay.dmg >/dev/null
    mounted="$work/dmg"
    codesign --verify --strict "$mounted/OpenDisplay.app"
    ditto "$mounted/OpenDisplay.app" /Applications/OpenDisplay.app
  fi
  tar -xzf cache/python.tar.gz -C "$work"
  "$work/python/bin/python3" -I -B -c 'import socket, plistlib, hashlib'
fi
if [ "$action" != 3 ]; then
  install_apk cache/OpenDisplay-Android.apk
  install_apk venue-touch-1.8-candidate.apk
fi
if [ "$action" = 2 ]; then echo '平板端安装完成。请在已配对的 Mac 上启动 Venue Link。'; exit 0; fi
label=local.venueusb.autodisplay
domain="gui/$UID"
job="$HOME/Library/LaunchAgents/$label.plist"
mkdir -p "$base" "$(dirname "$job")" "$HOME/Library/Logs"
if launchctl print "$domain/$label" >/dev/null 2>&1; then
  launchctl bootout "$domain/$label"
  for i in {1..60}; do
    if ! launchctl print "$domain/$label" >/dev/null 2>&1; then break; fi
    sleep .25
  done
  if launchctl print "$domain/$label" >/dev/null 2>&1; then fail '原服务仍在退出，稍后重试'; fi
fi
backup=$(mktemp -d "$base/previous.XXXXXX")
for f in python adb arrange controller.py guard.sh relay.py cursor.py cursor.jar standby.py pacing.py; do
  if [ -e "$base/$f" ]; then mv "$base/$f" "$backup/"; fi
done
for app in mac/*.app; do
  dest="/Applications/${app##*/}"
  if [ -e "$dest" ]; then mv "$dest" "$backup/"; fi
  ditto "$app" "$dest"
done
mv "$work/python" "$base/"
install -m 700 "$adb" mac/arrange "$base/"
install -m 600 mac/*.py mac/guard.sh mac/cursor.jar "$base/"
printf '%s\n' "$serial" > "$base/device-id"
if [ -f "$job" ]; then cp "$job" "$backup/"; fi
"$base/python/bin/python3" -I -B - "$base" "$job" "$label" <<'PY'
import sys,plistlib
from pathlib import Path
base,job,label=sys.argv[1:]
config=dict(Label=label,ProgramArguments=[base+'/python/bin/python3','-B',base+'/controller.py'],RunAtLoad=True,KeepAlive=True,LimitLoadToSessionType='Aqua',ThrottleInterval=8,StandardErrorPath=str(Path.home()/'Library/Logs/VenueUSB-errors.log'),ExitTimeOut=12)
Path(job).write_bytes(plistlib.dumps(config))
PY
plutil -lint "$job"
launchctl bootstrap "$domain" "$job"
open -g '/Applications/Venue Link.app' --args --menu-only
echo "安装完成。旧文件保存在 $backup。请分别授予 OpenDisplay 屏幕录制和 Venue Touch 辅助功能权限。"
