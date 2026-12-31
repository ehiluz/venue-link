"""Power control for a single paired Venue display session, independent of menu lifetime."""
import ctypes
import re
import subprocess
import time

ASLEEP='副屏息屏待机'
LOCKED='副屏等待解锁'
WAKING='正在唤醒副屏'

# HID state only supplies a duration. No event tap, key codes or input content.
_idle=None
def last_input():
    global _idle
    if _idle is None:
        quartz=ctypes.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
        _idle=quartz.CGEventSourceSecondsSinceLastEventType
        _idle.argtypes=[ctypes.c_int,ctypes.c_uint32]
        _idle.restype=ctypes.c_double
    return time.monotonic()-_idle(1,0xffffffff)

def power(sample):
    if 'mAwake=false' in sample or 'Display Power: state=OFF' in sample: return ASLEEP
    if 'mAwake=true' not in sample: return None
    if 'mShowingLockscreen=true' in sample: return LOCKED
    if 'mShowingLockscreen=false' in sample and 'Display Power: state=ON' in sample: return 'on'
    return None

class Standby:
    def __init__(self,session,status,log):
        self.session=session
        self.status=status
        self.log=log
        self.phase=None
        self.next_probe=0
        self.armed=0
        self.wake_until=0
        self.swiped=False
        self.start=0

    def command(self,cmd):
        # Check ownership on the tablet again at execution time, even after
        # transport rebinding or when a delayed menu action arrives.
        s=self.session
        check=('cd /data/local/tmp/venueusb && read owner rest <active && '
               '[ "$owner" = "'+s.token+'" ] && [ ! -f stop ] && '
               'read usb </sys/class/android_usb/android0/state && [ "$usb" = CONFIGURED ]')
        return s.sh(check+' || exit 1; '+cmd,timeout=3)

    def probe(self):
        return power(self.command("dumpsys window policy | grep -E 'mAwake=|mShowingLockscreen='; "
                                  "dumpsys power | grep '^Display Power:'"))

    def enter(self,phase,now):
        if self.phase==phase: return
        if self.phase is None:
            self.start=now
            self.session.relay.paused.set()
        if phase==ASLEEP:
            self.armed=now+.35
            self.swiped=False
            self.wake_until=0
        self.phase=phase
        self.status(phase)

    def sleep(self):
        if self.phase or not self.session.live(time.monotonic()):
            raise RuntimeError('请在副屏正常显示时重试')
        reply=self.command('dumpsys window windows | grep mCurrentFocus | grep -q " com.peetzweg.opendisplay/" '
                           '&& input keyevent 223 && echo ok')
        self.next_probe=0
        if reply!='ok': raise RuntimeError('请确认 OpenDisplay 在平板前台')
        for _ in range(5):
            if self.probe()==ASLEEP:
                self.enter(ASLEEP,time.monotonic())
                return
            time.sleep(.12)
        raise RuntimeError('平板未确认息屏')

    def wake(self):
        if self.phase!=ASLEEP: return
        if self.command('input keyevent 224 && echo ok')!='ok':
            raise RuntimeError('请按平板电源键唤醒')
        now=time.monotonic()
        self.wake_until=now+3
        self.next_probe=now+.35
        self.enter(WAKING,now)

    def slide(self):
        # Only dismiss a plain slide screen after a requested wake. Never
        # enter credentials or change any lock policy. Unknown means wait.
        trusted=self.command('dumpsys trust | grep "(current)"')
        if not re.search(r'\bdeviceLocked=0\b',trusted): return
        view=self.command('dumpsys display | grep mCurrentOrientation')
        swipe='1280 1380 1280 220' if re.search(r'mCurrentOrientation=[13]',view) else '780 2190 780 380'
        self.command('dumpsys window policy | grep -q mShowingLockscreen=true && '
                     'dumpsys trust | grep "(current)" | grep -q "deviceLocked=0" && input swipe '+swipe+' 380')

    def tick(self,now):
        relay=self.session.relay
        try:
            if self.phase==ASLEEP and last_input()>self.armed:
                self.armed=now+2
                self.log('standby: Mac input detected')
                self.wake()
                return True
            if now<self.next_probe and not relay.sleep_hint.is_set(): return bool(self.phase)
            relay.sleep_hint.clear()
            # OpenDisplay announces sleep immediately. Poll as a fallback
            # for abrupt disconnects, and check for a manual power-on.
            self.next_probe=now+(.6 if self.phase in (LOCKED,WAKING) else 2 if self.phase else 5)
            sample=self.probe()
            now=time.monotonic()
            if sample==ASLEEP:
                if self.phase!=WAKING or now>=self.wake_until:
                    self.enter(ASLEEP,now)
            elif sample==LOCKED:
                if self.phase==WAKING and not self.swiped:
                    self.swiped=True
                    self.slide()
                    self.next_probe=0
                else:
                    self.enter(LOCKED,now)
            elif sample=='on' and self.phase:
                self.phase=None
                self.log('standby ended after %.1fs, reconnecting video' % (now-self.start))
                relay.paused.clear()
                self.next_probe=now+1
                self.status('副屏画面恢复中')
                return False
        except (OSError,RuntimeError,subprocess.TimeoutExpired) as exc:
            # Probe failure is neither a wake event nor a reason to tear down the screen.
            self.next_probe=now+1
            self.log('standby probe: '+str(exc))
        return bool(self.phase)
