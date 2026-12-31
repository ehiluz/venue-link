#!/system/bin/sh
# Session-scoped, runs on the tablet under the existing ADB shell UID.
umask 077
cd /data/local/tmp/venueusb || exit 1
pkg=com.peetzweg.opendisplay
usb=/sys/class/android_usb/android0/state
brightness() {
    CLASSPATH="$PWD/cursor.jar:/system/framework/settings.jar" \
        app_process /system/bin BrightnessBridge "$1"
}
# Also used to attach the new worker without interrupting an older live guard.
if [ "$1" = brightness ]; then
    brightness "$2"
    exit $?
fi
restore_light() {
    # The worker normally restores within 0.5 s. If it died, the snapshot
    # survives both its process and the USB connection.
    if [ -f brightness.restore ]; then
        sleep 0.7
        [ -f brightness.restore ] || return 0
        read level mode <brightness.restore || return 1
        case "$level" in ''|*[!0-9]*) return 1;; esac
        case "$mode" in 0|1) ;; *) return 1;; esac
        [ "$level" -ge 1 ] && [ "$level" -le 255 ] || return 1
        settings put system screen_brightness "$level" &&
            settings put system screen_brightness_mode "$mode" && rm -f brightness.restore
    fi
}
restore() {
    [ -s active ] || return 0
    read owner orientation changed <active || return 1
    [ "$owner" = "$1" ] || return 1
    touch stop
    restore_light
    if [ "$changed" = yes ] && [ "$(settings get system user_rotation)" = 3 ]; then
        settings put system user_rotation "$orientation"
        sleep 1
    fi
    am force-stop "$pkg"
    echo "$owner $2 rotation=$(settings get system user_rotation)" >last
    rm active; if [ -f stop ]; then rm stop; fi
}
if [ "$1" = recover ]; then
    if [ -s active ]; then
        read owner rest <active
        restore "$owner" recovered
    fi
    exit 0
fi
[ -n "$1" ] && [ ! -s active ] || exit 1
read link <"$usb"
[ "$link" = CONFIGURED ] || exit 1
original=$(settings get system user_rotation)
change=no
if [ "$original" = 0 ] && [ "$(settings get system accelerometer_rotation)" = 0 ]; then
    change=yes
fi
echo "$1 $original $change" >active
trap 'restore "$1" terminated; exit' TERM INT
brightness "$1" </dev/null >brightness.log 2>&1 &
reason=manual
while read owner rest <active && [ "$owner" = "$1" ]; do
    read link <"$usb" || link=unknown
    if [ "$link" != CONFIGURED ]; then
        reason="usb-$link"
        break
    fi
    if [ -f stop ]; then break; fi
    sleep 1
done
restore "$1" "$reason"
