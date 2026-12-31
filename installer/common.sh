# Sourced from the extracted release. The package runs without developer tools.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
fail() { printf '%s\n' "$*" >&2; exit 1; }
[ -f SHA256SUMS ] || fail '请解压 GitHub Release 中的安装包后运行，源码目录不含二进制文件。'
shasum -a 256 -c SHA256SUMS >/dev/null || fail '安装包校验失败。'
work=$(mktemp -d)
cleanup() {
  if [ -n "${mounted:-}" ]; then hdiutil detach "$mounted" >/dev/null || true; fi
  rm -rf "$work"
}
trap cleanup EXIT
mkdir -p cache
prepare() {
  local scope name hash url file
  while read -r scope name hash url; do
    case " all $* " in *" $scope "*) ;; *) continue ;; esac
    file="cache/$name"
    if [ ! -f "$file" ]; then
      [ "${OFFLINE:-}" != 1 ] || fail "离线包缺少 $name"
      echo "正在下载 $name"
      curl --fail --location --retry 4 --retry-all-errors --connect-timeout 20 --proto '=https' --proto-redir '=https' -o "$work/$name" "$url"
      echo "$hash  $work/$name" | shasum -a 256 -c - >/dev/null || fail "$name 下载校验失败"
      mv "$work/$name" "$file"
    fi
    echo "$hash  $file" | shasum -a 256 -c - >/dev/null || fail "校验失败，请移走 $file 后重试"
  done < dependencies.lock
  unzip -q cache/platform.zip platform-tools/adb -d "$work"
  adb="$work/platform-tools/adb"
  chmod 700 "$adb"
  "$adb" version | head -1
}
select_tablet() {
  local rows
  rows=$("$adb" devices -l)
  serial=$(printf '%s\n' "$rows" | awk '$2=="device" && / usb:/ && / model:Venue_8_7840( |$)/ {print $1}')
  [[ "$serial" =~ ^[A-Za-z0-9_-]+$ ]] || fail '请只连接一台 Venue 8 7840，开启 USB 调试并在平板上确认本机授权。'
  [ "$(device shell getprop ro.product.model | tr -d '\r')" = 'Venue 8 7840' ] || fail '型号不符'
  [ "$(device shell getprop ro.build.version.sdk | tr -d '\r')" = '22' ] || fail '仅用于 API 22'
  [ "$(device shell getprop ro.product.cpu.abi | tr -d '\r')" = x86 ] || fail '仅用于 x86'
  echo '已识别 Dell Venue 8 7840 · Android 5.1 x86'
}
device() { "$adb" -s "$serial" "$@"; }
install_apk() {
  local result
  result=$(device install -r "$1" 2>&1) || fail "$result"
  printf '%s\n' "$result"
  [[ "$result" == *Success* ]] || fail '安装未成功，已停止。请检查现有版本和签名。'
}
