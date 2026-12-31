"""Use receiver feedback to pace capture, never discard encoded reference frames."""
import math
import threading

MODES=('auto','60','45','30')
STEPS=(60,45,30)
# The receiver reports approximately once every five seconds. Count elapsed
# time as well as reports so a buffered burst cannot trigger a reconfiguration.
MAX_GAP=7
MIN_SPAN=9
QUIET=.55

class Pacing:
    def __init__(self,mode='auto'):
        self.lock=threading.Lock()
        self.selected=None
        self.last_frame=None
        self.reset(mode)

    def _clear(self):
        self.request=None
        self.good=self.severe=self.critical=0
        self.since=None

    def reset(self,mode):
        if mode not in MODES: raise ValueError('无效的帧率策略')
        with self.lock:
            self.mode=mode
            self.target=60 if mode=='auto' else int(mode)
            self.drops=self.last=None
            self.hold=0
            self._clear()

    def reconnect(self):
        # A new receiver has its own drop counter and clock synchronization.
        with self.lock:
            self.selected=self.last_frame=self.last=self.drops=None
            self._clear()

    def summary(self):
        with self.lock:
            return ('智能' if self.mode=='auto' else '固定')+'上限 '+str(self.selected or self.target)+' fps'

    def sample(self,data,now):
        if (data.get('type'),data.get('platform'),data.get('transport'))!=('stats','android','USB'): return
        def number(key):
            x=data.get(key)
            return x if type(x) in (float,int) and 0<=x<=1e9 and math.isfinite(x) else None
        fps,mbps,drops,rtt,mid,tail,decode=map(number,('fps','mbps','drops','rtt','e2e50','e2e95','dec50'))
        with self.lock:
            if self.mode!='auto': return
            if self.last is not None and not 0<now-self.last<=MAX_GAP:
                self._clear()
                self.drops=None
            delta=0 if self.drops is None or drops is None else max(0,drops-self.drops)
            self.last,self.drops=now,drops
            if (fps is None or data.get('offsetKnown') is not True or rtt is None or
                    now<self.hold or self.selected!=self.target):
                self._clear()
                return

            # A slow USB round trip or dropped frames alone are common during
            # scrolling. Require high median latency AND independent evidence
            # in every busy window. Quiet screens can only help recovery.
            active=fps>=18 or (fps>0 and mbps is not None and mbps>=3)
            if active:
                if None in (mid,tail,mbps) or tail<mid:
                    self._clear()
                    return
                severe=mid>=120 and (rtt>=60 or delta>=6 or (decode or 0)>=35)
                stable=mid<58 and tail<85 and rtt<30 and delta<=1
            else:
                severe=False
                stable=rtt<30 and delta==0 and (mid is None or mid<58)

            level=STEPS.index(self.target)
            self.request=None
            if severe and level<len(STEPS)-1:
                self.good=0
                if not self.severe: self.since=now
                self.severe+=1
                self.critical=self.critical+1 if mid>=200 else 0
                if self.severe>=3 and now-self.since>=MIN_SPAN:
                    self.request=STEPS[level+1]
            elif stable and level>0:
                self.severe=self.critical=0
                if not self.good: self.since=now
                self.good+=1
                if self.good>=3 and now-self.since>=MIN_SPAN:
                    self.request=STEPS[level-1]
            else:
                self._clear()

    def take(self,safe,now):
        # Only the controller, after a fresh lid/topology probe, may commit.
        with self.lock:
            if (not safe or self.last is None or now-self.last>MAX_GAP or
                    self.selected!=self.target):
                self._clear()
                return None
            target=self.request
            if target is None: return None
            # Prefer a pause. During motion allow only persistent emergency
            # reductions, never a speculative upgrade or a burst of reports.
            if self.last_frame is not None and now-self.last_frame<QUIET:
                if self.critical<3 and not (self.severe>=4 and now-self.since>=14):
                    return None
            self.target=target
            self.hold=now+12
            self._clear()
            return target
