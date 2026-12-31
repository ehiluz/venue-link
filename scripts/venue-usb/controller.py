#!/usr/bin/python3
"""Per-login USB controller for one authorised Venue. USB relay bound only to loopback."""
from relay import Relay, DESKTOPS
from pacing import MODES
from standby import Standby
import json
import hashlib, fcntl, os, sys, socket, select, subprocess, time, signal, secrets, plistlib, re
from pathlib import Path
from datetime import datetime

BASE=Path.home()/'Library/Application Support/VenueUSB'
ADB=str(BASE/'adb')
SERIAL=(BASE/'device-id').read_text().strip()
APP='/Applications/OpenDisplay.app'
DOMAIN='com.peetzweg.opensidecar.mac'
PKG='com.peetzweg.opendisplay'
DIR='/data/local/tmp/venueusb'
LOG=Path.home()/'Library/Logs/VenueUSB.log'
CMD=BASE/'request'
STATE=BASE/'state'
LABEL='local.venueusb.autodisplay'
os.umask(0o077)

def run(*args, timeout=8, allow=False):
    p=subprocess.run(args,stdout=subprocess.PIPE, stderr=subprocess.PIPE,timeout=timeout,text=True)
    if p.returncode and not allow:
        raise RuntimeError(Path(args[0]).name+' '+(p.stderr.strip() or 'exit '+str(p.returncode))[:160])
    return p.stdout.strip() if not p.returncode else ''

def log(s):
    if LOG.exists() and LOG.stat().st_size>262144:
        LOG.replace(LOG.with_suffix('.previous'))
    with LOG.open('a') as f:
        print(datetime.now().strftime('%F %T'),str(s).replace(SERIAL,'[tablet]'),file=f)

def write(path, text):
    temp=path.with_suffix('.'+str(os.getpid()))
    temp.write_text(text)
    temp.replace(path)

class Superseded(RuntimeError):
    """A later command cancelled this start. Leave the new request intact."""

def current_request():
    try: return CMD.read_text()
    except FileNotFoundError: return None

def update_request(value, *, expected=...):
    # Serialize the compare and rename/unlink across the daemon and command apps.
    with (BASE/'request.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if expected is not ... and current_request()!=expected: return False
        if value is None: CMD.unlink(missing_ok=True)
        else: write(CMD,value)
        return True

def check_request(request,pad):
    latest=current_request()
    if not latest or latest==request: return
    action=latest.split()[0]
    if action in ('pad','start','auto','repair') or action==('pad-stop' if pad else 'stop'):
        raise Superseded('已取消')

def status(s):
    write(STATE,s)
    log(s)

def control(cmd):
    run('/bin/launchctl','kickstart','gui/'+str(os.getuid())+'/'+LABEL)
    request=cmd+' '+secrets.token_hex(5)
    if cmd.startswith(('settings ','rate ')) or cmd in ('sleep','wake') or cmd=='repair':
        if not update_request(request,expected=None): sys.exit('正在切换模式，请稍后重试')
    else:
        update_request(request)
    for _ in range(500):
        time.sleep(.1)
        if not CMD.exists():
            if cmd.startswith(('settings ','rate ')) or cmd in ('sleep','wake'):
                response=BASE/('applied-'+request.split()[-1])
                if not response.exists(): sys.exit('操作被其他指令取代')
                result=response.read_text()
                response.unlink(missing_ok=True)
                if result.startswith('错误'): sys.exit(result)
                print(result)
                return
            print(STATE.read_text())
            return
    sys.exit('连接超时，请检查平板是否已解锁。')

def readn(conn,n):
    data=bytearray()
    while len(data)<n:
        part=conn.recv(n-len(data))
        if not part: raise ConnectionError('adb closed')
        data.extend(part)
    return bytes(data)

def track():
    run(ADB,'start-server')
    conn=socket.create_connection(('127.0.0.1',5037),3)
    service=b'host:track-devices-l'
    conn.sendall(b'%04x'%len(service)+service)
    if readn(conn,4)!=b'OKAY': raise ConnectionError('adb tracking failed')
    return conn

def target(conn):
    lines=readn(conn,int(readn(conn,4),16)).decode().splitlines()
    for line in lines:
        fields=line.split()
        tid=transport(fields)
        if tid: return tid
    return None

def transport(fields):
    if fields[:2]==[SERIAL,'device'] and 'model:Venue_8_7840' in fields and any(x.startswith('usb:') for x in fields):
        return next((x[13:] for x in fields if x.startswith('transport_id:') and x[13:].isdigit()),None)
    return None

def usb_info():
    """No global ADB reset or access to unpaired devices during diagnosis."""
    try:
        rows=run(ADB,'devices','-l',timeout=3).splitlines()
        for row in rows:
            fields=row.split()
            if len(fields)<2 or fields[0]!=SERIAL: continue
            if fields[1]=='unauthorized': return None,'请解锁平板，确认 USB 调试授权'
            if fields[1]=='offline': return None,'平板的 ADB 已离线，请解锁并重新插线'
            if fields[1]!='device': return None,'平板 USB 尚未就绪，请解锁后重试'
            tid=transport(fields)
            if tid: return tid,'USB 已识别，ADB 授权正常'
            return None,'平板型号或 USB 传输不匹配'
        if usb_present():
            return None,'Mac 已识别平板，ADB 未识别，请检查 USB 调试'
        return None,'Mac 未识别平板，请检查数据线和 USB 接口'
    except (OSError,RuntimeError,subprocess.TimeoutExpired):
        return None,'无法读取 USB 或 ADB 状态，请重试'

def usb_present():
    # An invalid/empty I/O Registry response is not evidence of removal.
    raw=run('/usr/sbin/ioreg','-a','-p','IOUSB','-l',timeout=2)
    try: tree=plistlib.loads(raw.encode())
    except Exception as exc: raise RuntimeError('USB 总线信息无效') from exc
    if not SERIAL or not isinstance(tree,dict) or not tree.get('IORegistryEntryChildren'):
        raise RuntimeError('无法确认 USB 总线状态')
    pending=[tree]
    while pending:
        node=pending.pop()
        if not isinstance(node,dict): raise RuntimeError("USB 设备信息无效")
        if node.get('USB Serial Number')==SERIAL: return True
        pending.extend(node.get('IORegistryEntryChildren',[]))
    return False


def diagnose():
    tid,message=usb_info()
    info=screen_state()
    print(message)
    if protected(info): print('保护中：请开盖并确认内屏亮起')
    if not tid: return
    try:
        data=run(ADB,'-t',tid,'shell','dumpsys window policy | grep mShowingLockscreen; '
                 'dumpsys power | grep "^Display Power:"; pm path '+PKG+'; pm path '+PAD_PKG+
                 '; dumpsys window windows | grep mCurrentFocus',timeout=5)
        print('平板已锁定，请解锁' if 'mShowingLockscreen=true' in data else
              '平板已息屏' if 'state=OFF' in data else '平板已解锁' if 'mShowingLockscreen=false' in data else '锁屏状态未知')
        if data.count('package:')<2: print('请检查平板上的 OpenDisplay 和 Venue Touch 是否均已安装')
        focus=next((line for line in data.splitlines() if 'mCurrentFocus=' in line),'')
        if PAD_TICKET.exists():
            print('触控板握手正常' if run('/usr/bin/pgrep','-x','VenueTouch',allow=True) and PAD_PKG+'/' in focus else '触控板未就绪')
        elif sender():
            print('副屏已建立' if info[1]!='missing' and PKG+'/' in focus else '副屏或平板接收端未就绪')
            if (BASE/'link').exists(): print((BASE/'link').read_text())
        else: print('当前未启动副屏或触控板')
    except (OSError,RuntimeError,subprocess.TimeoutExpired):
        print('平板命令无响应，请检查连接后重试')

def repair_transport():
    tid,message=usb_info()
    if tid: return tid,message
    if 'ADB 已离线' in message:
        # Scope reconnect to this one transport. Never use reconnect offline,
        # which would affect every phone on the ADB server.
        try:
            for row in run(ADB,'devices','-l',timeout=2).splitlines():
                fields=row.split()
                if fields[:2]!=[SERIAL,'offline']: continue
                selected=transport([SERIAL,'device']+fields[2:])
                if not selected: return None,message
                run(ADB,'-t',selected,'reconnect',timeout=3,allow=True)
                break
            else: return None,message
        except (OSError,RuntimeError,subprocess.TimeoutExpired): return None,message
    elif not rediscover_usb(): return None,message
    for _ in range(10):
        time.sleep(.35)
        tid,message=usb_info()
        if tid: break
    return tid,message

def wake_gap(previous,wall,mono):
    # mach_absolute_time can pause during sleep. A stalled event loop also
    # needs fresh tracking, but must not itself tear down a working display.
    return previous is not None and (wall-previous[0]>15 or
                                     abs((wall-previous[0])-(mono-previous[1]))>5)

def rediscover_usb():
    """Recover this Mac's stale USB enumeration only for an idle Venue ADB."""
    try:
        if not usb_present(): return False
        owner='executable_absolute_path: "'+ADB+'"'
        if owner not in run(ADB,'server-status',timeout=2).splitlines(): return False
        if run(ADB,'forward','--list',timeout=2): return False
        if run(ADB,'devices',timeout=2)!='List of devices attached': return False
        run(ADB,'kill-server',timeout=3)
        log('重新枚举仍在 USB 总线上的平板')
        return True
    except (OSError,RuntimeError,subprocess.TimeoutExpired):
        return False

def sender():
    return run('/usr/bin/pgrep','-f','^/Applications/OpenDisplay.app/Contents/MacOS/OpenDisplay -host 127[.]0[.]0[.]1 -port 9100 -quality (balanced|best) -mode extend( |$)',allow=True)

def display(*args):
    return subprocess.run([str(BASE/'arrange'),*args],stdout=subprocess.DEVNULL,timeout=5).returncode==0

def screen_state():
    try: info=run(str(BASE/'arrange'),'probe',timeout=5,allow=True).split()
    except (OSError,subprocess.TimeoutExpired): info=[]
    return tuple(info) if len(info)==3 else ('unknown','missing','other')

def protected(info):
    # A failed probe cannot prove that another display is available.
    return info[0]!='open' or info[1]=='solo'

DEFAULTS=dict(profile='clear',side='right',offset=0,refine=False)
SIDES=('right','left','above','below')

def validate(options):
    if (not isinstance(options,dict) or set(options)!=set(DEFAULTS)
        or not isinstance(options['profile'],str) or options['profile'] not in DESKTOPS
        or options['side'] not in SIDES or type(options['refine']) is not bool
        or type(options['offset']) is not int or abs(options['offset'])>8192):
        raise ValueError('无效的副屏设置')
    return options

def preferences():
    try: return validate(json.loads((BASE/'display.json').read_text()))
    except (OSError,ValueError): return DEFAULTS.copy()

def geometry():
    values=run(str(BASE/'arrange'),'geometry',timeout=3,allow=True).split()
    return tuple(map(int,values)) if len(values)==7 else None

def remembered(g):
    if not g: raise ValueError('请先开盖，仅连接内屏与 Venue')
    w,h,tw,th,x,y,_=g
    if x in (-tw,w): return ('left' if x<0 else 'right',y-int((h-th)/2))
    if y in (-th,h): return ('above' if y<0 else 'below',x-int((w-tw)/2))
    raise ValueError('请先让两个屏幕的边缘相接')

def matches(g,options):
    if not g or g[2:4]!=DESKTOPS[options['profile']] or g[-1]!=2: return False
    w,h,tw,th,x,y,_=g
    side,offset=options['side'],options['offset']
    if side in ('left','right'):
        return x==(-tw if side=='left' else w) and y==min(h-64,max(64-th,int((h-th)/2)+offset))
    return y==(-th if side=='above' else h) and x==min(w-64,max(64-tw,int((w-tw)/2)+offset))

def apply_options(active,options):
    validate(options)
    previous=preferences()
    if active is None or isinstance(active,PadSession):
        write(BASE/'display.json',json.dumps(options))
        return '已保存，下次连接副屏时生效'
    if screen_state()[:2]!=('open','pair') or not active.live(time.monotonic()):
        raise RuntimeError('请先开盖并确认仅内屏与 Venue 副屏已连接')
    layout=active.layout
    try:
        active.relay.configure(options['profile'],options['refine'])
        deadline=time.monotonic()+9
        while time.monotonic()<deadline:
            pending=current_request()
            if pending and not pending.startswith('settings '): raise Superseded('已取消')
            g=geometry()
            if g and g[2:4]==DESKTOPS[options['profile']] and g[-1]==2:
                layout.place(options)
                if display(*layout.size,*layout.placement):
                    time.sleep(.35)
                    final=geometry()
                    if matches(final,options):
                        if not active.live(time.monotonic()): raise RuntimeError('传输中断')
                        write(BASE/'display.json',json.dumps(options))
                        log('display settings '+options['profile']+' '+options['side'])
                        return '已应用并保存'
            time.sleep(.15)
        raise RuntimeError('显示器未切换到指定模式，请检查 OpenDisplay 显示大小是否为默认')
    except Exception:
        active.relay.configure(previous['profile'],previous['refine'])
        layout.place(previous)
        raise

def rate_mode():
    try: mode=(BASE/'rate').read_text().strip()
    except OSError: mode='auto'
    return mode if mode in MODES else 'auto'

def set_rate(active,mode):
    if mode not in MODES: raise ValueError('帧率策略无效')
    if active is None or isinstance(active,PadSession):
        write(BASE/'rate',mode)
        return '已保存，下次连接副屏时生效'
    if screen_state()[:2]!=('open','pair') or not active.live(time.monotonic()):
        raise RuntimeError('请先开盖，确认副屏连接正常')
    relay=active.relay
    old=relay.policy.mode
    try:
        relay.policy.reset(mode)
        if relay.policy.selected!=relay.policy.target:
            relay.changed.set()
            deadline=time.monotonic()+8
            while relay.policy.selected!=relay.policy.target:
                pending=current_request()
                if pending and not pending.startswith('rate '): raise Superseded('操作已取消')
                if time.monotonic()>deadline: raise RuntimeError('未能确认帧率，已还原策略')
                time.sleep(.12)
        write(BASE/'rate',mode)
        active.publish()
        return '已应用并保存'
    except Exception:
        relay.policy.reset(old)
        if screen_state()[:2]==('open','pair'): relay.changed.set()
        raise

def settings_command(active,request):
    parts=request.split()
    if not re.fullmatch('[0-9a-f]{10}',parts[-1]): return
    try:
        if parts[0] in ('sleep','wake') and len(parts)==2:
            if type(active) is not Session or not active.standby:
                raise RuntimeError('请先连接副屏')
            if parts[0]=='sleep': active.standby.sleep()
            else: active.standby.wake()
            write(BASE/('applied-'+parts[-1]),STATE.read_text())
            return
        if parts[0]=='rate' and len(parts)==3:
            result=set_rate(active,parts[1])
            write(BASE/('applied-'+parts[-1]),result)
            return
        if len(parts)!=6 or parts[4] not in ('0','1'): raise ValueError('参数无效')
        side,offset=parts[2],int(parts[3])
        if side=='current':
            side,offset=remembered(geometry())
        result=apply_options(active,dict(profile=parts[1],side=side,offset=offset,refine=parts[4]=='1'))
    except Exception as exc:
        result='错误，'+str(exc)
    write(BASE/('applied-'+parts[-1]),result)

class Layout:
    """Reconfigure only at session start or on a lid/topology transition."""
    def __init__(self,size):
        self.size=size
        self.placement=[]
        self.last=None
        self.pending=0
        self.missing_since=None
        self.message='已连接 USB 扩展副屏'

    def place(self,options):
        self.placement=[options['side'],str(options['offset'])]
        self.pending=3

    def update(self,info,now):
        lid,topology,primary=info
        changed=info!=self.last
        if changed:
            log('display '+' '.join(info))
        if self.last is None or info[:2]!=self.last[:2]:
            self.pending=3
        self.last=info
        # WindowServer can briefly withdraw displays while the lid moves.
        if topology=='missing':
            if self.missing_since is None: self.missing_since=now
            return protected(info) or now-self.missing_since < 15
        self.missing_since=None
        if topology=='pair' and self.pending and lid!='unknown':
            self.pending-=1
            if primary!=('tablet' if lid=='closed' else 'internal') or self.pending==2 or (lid=='open' and self.pending==0):
                if not display(*self.size,*self.placement):
                    log('布局切换暂未完成，将重新检查显示器')
        message='已连接 USB 扩展副屏'
        if lid=='closed':
            message='合盖使用中，平板为主屏' if primary=='tablet' else '合盖使用中，USB 副屏已连接'
        elif topology=='solo':
            message='已连接 USB 副屏，等待内置屏恢复'
        if self.message!=message:
            self.message=message
            status(message)
        return True

def clear_disconnect():
    # OpenDisplay records a manual stop for usb:first. Only reset this endpoint on a new start.
    val=run('/usr/bin/defaults','export',DOMAIN,'-',allow=True)
    disabled=plistlib.loads(val.encode()).get('usbDisabled',[]) if val else []
    if 'usb:first' in disabled:
        keep=[i for i in disabled if i!='usb:first']
        if keep: run('/usr/bin/defaults','write',DOMAIN,'usbDisabled','-array',*keep)
        else: run('/usr/bin/defaults','delete',DOMAIN,'usbDisabled')

class Session:
    def __init__(self,transport):
        self.t=transport
        self.request=None
        self.token=secrets.token_hex(8)
        self.armed=self.started=self.linked=False
        self.relay=None
        self.standby=None
    def adb(self,*args,**kw):
        return run(ADB,'-t',self.t,*args,**kw)
    def sh(self,cmd,**kw):
        return self.adb('shell',cmd,**kw)
    def local(self,cmd):
        return self.sh('cd '+DIR+' && '+cmd)
    def check_request(self):
        if self.request is not None:
            check_request(self.request,isinstance(self,PadSession))
    def prepare_display(self):
        self.check_request()
        # Android 5's toolbox md5 is a change detector for our two local files.
        # Check the model before writing anything, even on the fast path.
        if self.sh('getprop ro.product.model')!='Venue 8 7840': raise RuntimeError('设备不匹配')
        result=self.sh('umask 077; mkdir -p '+DIR+' && chmod 700 '+DIR+' && cd '+DIR+
                       ' && { test -s active && echo stale; md5 guard.sh cursor.jar 2>/dev/null; '
                       'dumpsys window policy | grep -E "mAwake=|mShowingLockscreen="; }')
        if 'stale' in result.splitlines():
            self.local('touch stop')
            self.wait_restore()
        self.local('rm -f stop')
        self.cursor=False
        for name in ('guard.sh','cursor.jar'):
            path=BASE/name
            try:
                digest=hashlib.md5(path.read_bytes()).hexdigest()
                if not re.search(r'^'+digest+r' +'+re.escape(name)+r'$',result,re.M):
                    self.adb('push',str(path),DIR+'/'+name+'.next')
                    if self.local('chmod 600 '+name+'.next && mv '+name+'.next '+name+' && echo ok')!='ok':
                        raise RuntimeError('无法更新 '+name)
                if name=='cursor.jar': self.cursor=True
            except (OSError,RuntimeError,subprocess.TimeoutExpired):
                if name=='guard.sh': raise
                log('cursor helper unavailable, using TCP')
        self.check_request()
        if 'mAwake=true' not in result or 'mShowingLockscreen=false' not in result:
            self.wake()

    def prepare(self):
        self.check_request()
        self.sh('umask 077; mkdir -p '+DIR+' && chmod 700 '+DIR)
        if self.local('test -s active && echo yes')=='yes':
            self.local('touch stop')
            self.wait_restore()
        evidence=self.local('cat last 2>/dev/null')
        if evidence: log('tablet previous '+evidence)
        self.adb('push',str(BASE/'guard.sh'),DIR+'/guard.sh')
        self.local('chmod 600 guard.sh; if [ -f stop ]; then rm stop; fi')
        if self.sh('getprop ro.product.model')!='Venue 8 7840': raise RuntimeError('设备不匹配')
        self.check_request()
        self.wake()
    def wake(self):
        self.sh('input keyevent 224')
        time.sleep(.6)
        self.check_request()
        if 'mShowingLockscreen=true' in self.sh('dumpsys window policy'):
            if 'deviceLocked=0' in self.sh('dumpsys trust | grep deviceLocked'):
                landscape=re.search(r'mCurrentOrientation=[13]',self.sh('dumpsys display | grep mCurrentOrientation'))
                self.sh('input swipe 1280 1380 1280 220 380' if landscape else 'input swipe 780 2190 780 380 380')
            for i in range(30):
                if 'mShowingLockscreen=true' not in self.sh('dumpsys window policy'): break
                self.check_request()
                time.sleep(.7)
            else: raise RuntimeError('请解锁平板后重试')
    def start(self):
        status('正在连接有线副屏…')
        if run('/usr/bin/pgrep','-x','OpenDisplay',allow=True) and not sender():
            raise RuntimeError('请先退出其他 OpenDisplay 会话，再从 Venue Link 连接副屏')
        if sender():
            if protected(screen_state()): raise RuntimeError('请先开盖，保留现有副屏')
            self.stop_sender()
        began=time.monotonic()
        self.prepare_display()
        self.check_request()
        size=run(str(BASE/'arrange'),allow=True).split()
        self.layout=Layout(size if len(size)==2 else ['auto'])
        options=preferences()
        self.layout.place(options)
        self.recovery=Recovery()
        self.port=self.adb('forward','--no-rebind','tcp:0','tcp:9000')
        self.linked=True
        self.relay=Relay(int(self.port),log,self.t if self.cursor else None,options['profile'],options['refine'],rate_mode())
        self.standby=Standby(self,status,log)
        self.armed=True
        self.check_request()
        self.adb('exec-out','cd '+DIR+' || exit; umask 077; nohup /system/bin/sh guard.sh '+self.token+
                 ' </dev/null >guard.log 2>&1 &')
        deadline=time.monotonic()+4
        # Wait for the ownership file even on cancellation so cleanup cannot
        # race the guard and leave a background tablet session behind.
        while True:
            out=self.local('cat active 2>/dev/null')
            if out.split()[:1]==[self.token]: break
            if time.monotonic()>=deadline: raise RuntimeError('平板恢复程序未启动')
            time.sleep(.08)
        self.check_request()
        if out.endswith(' yes'):
            self.local('grep -q "^'+self.token+' " active && settings put system user_rotation 3')
        self.check_request()
        log('guard ready %.2fs' % (time.monotonic()-began))
        self.launch_receiver()
        clear_disconnect()
        self.check_request()
        self.started=True
        self.launch_sender()
        log('sender launched %.2fs' % (time.monotonic()-began))
        first_check=time.monotonic()+5
        deadline=first_check+13
        while time.monotonic()<deadline:
            self.check_request()
            streaming=self.relay.video_ready.wait(.2)
            if not streaming and time.monotonic()<first_check: continue
            first_check=time.monotonic()+2
            info=screen_state()
            if info[1]!='missing' and sender():
                if self.local('cat active 2>/dev/null').split()[:1]!=[self.token]: raise RuntimeError('USB 已断开')
                self.layout.update(info,time.monotonic())
                self.check_request()
                if not streaming:
                    if self.relay.configured.is_set():
                        # A sleeping display may send streamConfig but no frames.
                        status('扩展桌面已建立，等待首帧或屏幕唤醒')
                        self.recovery.pending=True
                        self.recovery.next=time.monotonic()+15
                        return
                    continue
                self.publish()
                status(self.layout.message)
                return
            time.sleep(.15)
        raise RuntimeError('未建立扩展桌面，请检查 OpenDisplay 录屏授权')

    def launch_receiver(self):
        out=self.sh('am start -n '+PKG+'/app.opendisplay.android.ui.MainActivity',timeout=14)
        if 'Error' in out or 'Exception' in out: raise RuntimeError('平板未进入 OpenDisplay')
        # Wait for the actual listener, not an arbitrary delay after am start.
        deadline=time.monotonic()+10
        while time.monotonic()<deadline:
            self.check_request()
            state=self.sh('grep -i ":2328 " /proc/net/tcp* | grep " 0A "; '
                          'dumpsys window windows | grep mCurrentFocus')
            if PKG in state and ':2328 ' in state: return
            time.sleep(.10)
        raise RuntimeError('平板 OpenDisplay 尚未就绪')

    def launch_sender(self):
        run('/usr/bin/open',APP,'--args','-host','127.0.0.1','-port','9100','-quality','best','-mode','extend')

    def live(self,now):
        return self.relay.video_ready.is_set() and now-self.relay.last_rx<9

    def reconnect(self,tid):
        # An ADB transport reset may leave both the USB guard and the virtual
        # screen intact. Rebind only if the guard still owns this session.
        try:
            token=run(ADB,'-t',tid,'shell','cat '+DIR+'/active 2>/dev/null',allow=True).split()[:1]
            if token!=[self.token]: return False
            port=run(ADB,'-t',tid,'forward','--no-rebind','tcp:0','tcp:9000')
        except (OSError,RuntimeError,subprocess.TimeoutExpired):
            return False
        self.t=tid
        self.port=port
        self.relay.port=int(port)
        self.relay.transport=tid if self.cursor else None
        self.recovery=Recovery()
        self.recovery.pending=True
        status('USB 已恢复，正在恢复画面')
        return True

    def publish(self):
        if not self.relay: return
        cursor=self.relay.cursor
        channel='独立 USB' if cursor and cursor.confirmed and cursor.linked else '视频 TCP'
        link=('视频传输已暂停' if self.standby and self.standby.phase else
              '鼠标 '+channel+' · '+self.relay.policy.summary())
        if link!=getattr(self,'_last_link',None):
            write(BASE/'link',link)
            self._last_link=link

    def check_display(self,now):
        info=screen_state()
        visible=self.layout.update(info,now)
        running=bool(sender())
        live=self.live(now)
        # Let WindowServer settle during clamshell changes. A stationary
        # desktop still has control traffic, even when no video is changing.
        if visible and running and live:
            adaptive=self.relay.policy.take(info[:2]==('open','pair') and not self.layout.pending and
                                            not current_request(),now)
            if adaptive:
                log('adaptive cap '+str(adaptive)+' fps')
                self.relay.changed.set()
            if info[1]!='missing' and self.recovery.healthy(now):
                status(self.layout.message)
            return
        reason='发送端退出' if not running else '接收端失联' if not live else '虚拟屏消失'
        if current_request(): return
        attempt=self.recovery.due(now)
        if not attempt: return
        safe=not protected(info)
        if attempt<0:
            status('副屏未恢复，请检查 USB 和平板后重新连接' if safe else '保留唯一显示器，请开盖检查连接')
            return
        status('副屏'+reason+'，正在恢复（%d/3）'%attempt)
        try:
            self.check_request()
            if self.local('cat active 2>/dev/null').split()[:1]!=[self.token]:
                raise RuntimeError('平板会话已结束')
            if 'mShowingLockscreen=true' in self.sh('dumpsys window policy'):
                raise RuntimeError('请先解锁平板')
            if not live:
                self.launch_receiver()
            self.check_request()
            # Recreate a stuck virtual display only when another screen
            # is available. Never tear down the sole screen to fix a link.
            if running and safe and (not visible or (attempt>=2 and not self.live(time.monotonic()))):
                if not protected(screen_state()):
                    self.stop_sender()
                    running=False
            if not running:
                self.check_request()
                if not run('/usr/bin/pgrep','-x','OpenDisplay',allow=True):
                    clear_disconnect()
                    self.launch_sender()
        except Superseded:
            return
        except Exception as exc:
            log('恢复暂未完成 '+str(exc))

    def wait_restore(self):
        for i in range(10):
            time.sleep(.45)
            if self.local('test -s active && echo yes')!='yes': return
        self.local('sh guard.sh recover')
    def stop_sender(self):
        for pid in sender().split():
            try: os.kill(int(pid),signal.SIGTERM)
            except ProcessLookupError: pass
        for i in range(15):
            if not sender(): break
            time.sleep(.2)
    def stop(self):
        (BASE/'link').unlink(missing_ok=True)
        if self.started: self.stop_sender()
        if self.relay: self.relay.close()
        if self.linked:
            self.adb('forward','--remove','tcp:'+self.port,allow=True)
        if self.armed and self.local('cat active 2>/dev/null').split()[:1]==[self.token]:
            self.local('touch stop')
            self.wait_restore()
            log('tablet '+self.local('cat last'))


class Recovery:
    """Bound repeated failures, including a process that dies just after launch."""
    def __init__(self):
        self.count=0
        self.next=0
        self.since=None
        self.pending=False

    def due(self,now):
        self.since=None
        if now<self.next: return 0
        self.pending=True
        if self.count>=3:
            self.next=float('inf')
            return -1
        self.next=now+(6,10,18)[self.count]
        self.count+=1
        return self.count

    def healthy(self,now):
        changed=self.pending
        self.pending=False
        if self.since is None: self.since=now
        if now-self.since>=30:
            self.count=self.next=0
        return changed


PAD_APP=Path('/Applications/Venue Touch.app')
PAD_PKG='org.venuereader.pad'
PAD_TICKET=BASE/'pad-session'
PAD_READY='已连接 USB 触控板与 Touch Bar'

def pad_check(tid):
    lid,topology,_=screen_state()
    if lid!='open' or topology=='solo':
        raise RuntimeError('请先打开 Mac 并确认内屏亮起，保留当前模式')
    if not PAD_APP.exists():
        raise RuntimeError('Mac 未安装 Venue Touch')
    if 'package:' not in run(ADB,'-t',tid,'shell','pm path '+PAD_PKG):
        raise RuntimeError('平板未安装 Venue Touch')
    flag=BASE/'pad-access'
    flag.unlink(missing_ok=True)
    run('/usr/bin/open','-W','-g','-n',str(PAD_APP),'--args','--authorize')
    if not flag.exists() or flag.read_text()!='ok':
        raise RuntimeError('请在 Mac「隐私与安全性 → 辅助功能」开启 Venue Touch，再从 Venue Link 连接触控板')

class PadHandshakeError(RuntimeError):
    pass

class PadSession(Session):
    def __init__(self,transport):
        super().__init__(transport)
        self.token=secrets.token_hex(16)
        self.flag=BASE/('pad-'+self.token)

    def result(self):
        return self.flag.read_text() if self.flag.exists() else ''

    def start(self):
        try:
            self.start_once()
        except PadHandshakeError:
            self.check_request()
            if self.result() not in ('','lost') or protected(screen_state()): raise
            if not PAD_TICKET.exists() or not PAD_TICKET.read_text().startswith(self.token+' '): raise
            self.stop()
            self.started=self.linked=False
            self.check_request()
            if protected(screen_state()): raise
            self.token=secrets.token_hex(16)
            self.flag=BASE/('pad-'+self.token)
            log('pad handshake: retry once with a fresh ticket')
            self.start_once()

    def start_once(self):
        status('正在连接 USB 触控板…')
        self.prepare()
        self.check_request()
        self.started=True
        self.sh('am force-stop '+PAD_PKG)
        self.check_request()
        name='venuepad.'+self.token
        output=self.sh('am start -W -n '+PAD_PKG+'/.PadActivity --es ticket '+self.token,timeout=12)
        if 'Error' in output or 'Exception' in output:
            raise RuntimeError('无法启动平板触控应用')
        for _ in range(15):
            self.check_request()
            if name in self.sh('cat /proc/net/unix | grep '+name,allow=True): break
            time.sleep(.1)
        self.check_request()
        self.port=self.adb('forward','--no-rebind','tcp:0','localabstract:'+name)
        self.linked=True
        self.check_request()
        write(PAD_TICKET,self.token+' '+self.port)
        run('/usr/bin/open','-g','-n',str(PAD_APP),'--args','--session',self.token)
        for _ in range(45):
            time.sleep(.12)
            self.check_request()
            if self.result()=='ready':
                self.check_request()
                status(PAD_READY)
                return
            if self.result()=='lost': break
        self.check_request()
        raise PadHandshakeError('触控板握手失败，请检查 Mac 辅助功能授权和 USB 连接')

    def stop(self):
        try: ticket=PAD_TICKET.read_text()
        except FileNotFoundError: ticket=''
        own=ticket.startswith(self.token+' ')
        if own: PAD_TICKET.unlink(missing_ok=True)
        if self.linked: self.adb('forward','--remove','tcp:'+self.port,allow=True)
        if self.started and (own or not ticket):
            self.sh('am force-stop '+PAD_PKG,allow=True)
            # Let the old helper release any drag before another mode takes over.
            for _ in range(15):
                if self.result()!='ready': break
                time.sleep(.05)
        self.flag.unlink(missing_ok=True)

def cleanup(session):
    if session:
        try: session.stop()
        except Exception as e: log('device offline or cleanup: '+str(e))

def sleep_enabled():
    try: return (BASE/'disconnect-sleep').read_text().strip()=='1'
    except FileNotFoundError: return True
    except (OSError,ValueError): return False

class DisconnectSleep:
    """One physical detach during a live, closed-lid display session."""
    SOLO=('closed','solo','tablet')
    GRACE=10

    def __init__(self):
        self.deadline=None

    def cancel(self,reason):
        if self.deadline is not None:
            self.deadline=None
            log('取消合盖断连休眠 · '+reason)

    def begin(self,info,now):
        self.deadline=None
        if info==self.SOLO and sleep_enabled():
            self.deadline=now+self.GRACE
            # Allow the USB registry to settle after the transport disappears.
            self.next_probe=now+.5
            log('合盖断连 · 10 秒后检查 Mac 休眠条件')

    def tick(self,now):
        if self.deadline is None or (now<self.next_probe and now<self.deadline): return
        self.next_probe=now+.5
        try:
            if now>self.deadline+2: return self.cancel('倒计时已过期')
            if usb_present(): return self.cancel('平板仍在 USB 总线或已重新接入')
            if screen_state()!=self.SOLO: return self.cancel('上盖或显示器状态变化')
            if not sleep_enabled(): return self.cancel('开关已关闭')
            if now<self.deadline: return
            # Check again immediately before sleep, while the virtual screen
            # still exists. Never leave a deferred command to fire after wake.
            if usb_present() or current_request(): return self.cancel('设备已返回或有新操作')
            elapsed=now-self.deadline+self.GRACE
            self.deadline=None
            log(f'合盖断连 {elapsed:.2f} 秒，平板已拔出，向 macOS 请求睡眠')
            result=run('/usr/bin/pmset','sleepnow',timeout=5)
            log('合盖断连休眠请求返回 '+result[:120])
        except Exception as exc:
            self.deadline=None
            log('合盖断连休眠检查或请求失败 '+str(exc))

def monitor():
    active=None
    conn=None
    tid=None
    next_check=0
    detached=None
    sleep=DisconnectSleep()
    rediscover_at=None
    previous=None
    next_rescan=0
    status('等待 Dell Venue 8 7840 接入')
    try:
        while True:
            try:
                now=time.monotonic()
                wall=time.time()
                if wake_gap(previous,wall,now) and wall-previous[0] > 0:
                    sleep.cancel("系统唤醒或时钟跳变")
                    if conn: conn.close()
                    conn=None
                    if type(active) is Session:
                        active.recovery=Recovery()
                        active.recovery.next=now+5
                        active.layout.last=None
                        if detached is not None: detached=now+10
                    if not tid and active is None and now>=next_rescan:
                        next_rescan=now+30
                        rediscover_usb()
                    log('wake: refresh USB tracker, allow display to settle')
                previous=(wall,now)
                if conn is None: conn=track()
                if select.select([conn],[],[],.25)[0]:
                    current=target(conn)
                    if current!=tid:
                        sleep.cancel("USB 连接变化")
                        tid=current
                        rediscover_at=None
                        if not tid and type(active) is Session:
                            lost=time.monotonic()
                            info=screen_state()
                            detached=lost+(sleep.GRACE if protected(info) else 3)
                            if active.started: sleep.begin(info,lost)
                            rediscover_at=time.monotonic()+1
                            status('等待 USB 恢复')
                        elif tid and type(active) is Session and active.reconnect(tid):
                            detached=None
                            next_check=time.monotonic()+2
                        else:
                            detached=None
                            cleanup(active)
                            active=None
                            if not tid:
                                status('USB 已断开，已结束连接')
                            else:
                                log('USB attached')
                                update_request('auto',expected=None)
                if rediscover_at is not None and time.monotonic()>=rediscover_at:
                    rediscover_at=None
                    if active and not tid and not current_request() and rediscover_usb():
                        conn.close()
                        conn=None
                        detached=max(detached,time.monotonic()+4)
                        continue
                checked=time.monotonic() if detached is not None else now
                if detached is not None: sleep.tick(checked)
                if detached is not None and checked>=detached:
                    sleep.cancel('会话结束')
                    detached=None
                    cleanup(active)
                    active=None
                    status('USB 已断开，已结束连接')
                request=current_request()
                if request:
                    sleep.cancel("收到新操作")
                    action=request.split()[0]
                    pad=isinstance(active,PadSession)
                    if (type(active) is Session and active.standby and active.standby.phase
                            and action in ('repair','start','auto')):
                        try:
                            if tid and action!='auto': active.standby.wake()
                        except (OSError,RuntimeError,subprocess.TimeoutExpired) as exc:
                            log('standby wake: '+str(exc))
                        finally:
                            update_request(None,expected=request)
                        continue
                    if action=='repair':
                        # Preserve the current mode. Never implicitly switch a
                        # touchpad into a display during a repair.
                        if protected(screen_state()):
                            status('请先开盖并确认内屏可用，保留当前连接')
                            update_request(None,expected=request)
                            continue
                        if not tid:
                            found,message=repair_transport()
                            if not found:
                                status(message)
                                update_request(None,expected=request)
                                continue
                            if type(active) is Session and not active.reconnect(found):
                                if protected(screen_state()):
                                    update_request(None,expected=request)
                                    continue
                                cleanup(active)
                                active=None
                            tid=found
                            detached=rediscover_at=None
                        if type(active) is Session and active.relay.cursor:
                            active.relay.cursor.repair.set()
                        action='pad' if pad else 'start'
                    if action in ('settings','rate','sleep','wake'):
                        settings_command(active if tid or action not in ('sleep','wake') else None,request)
                    elif action in ('stop','pad-stop'):
                        if active and pad!=(action=='pad-stop'):
                            status('当前使用另一种模式，保持连接')
                        elif active and not pad and protected(screen_state()):
                            status('请先开盖并确认内屏可用，保留副屏')
                        else:
                            cleanup(active)
                            active=None
                            status('已结束连接，本次接线保持阅读模式')
                    elif not tid:
                        if active is None and time.monotonic()>=next_rescan:
                            next_rescan=time.monotonic()+30
                            found,message=repair_transport()
                        else:
                            found,message=usb_info()
                        if found and active is None:
                            # Re-evaluate the same request against fresh USB identity.
                            tid=found
                            conn.close()
                            conn=None
                            continue
                        status('USB 连接变化中，请稍后重试' if found else message)
                    elif (action=='pad' and pad and active.result()=='ready' and
                          run('/usr/bin/pgrep','-x','VenueTouch',allow=True)):
                        status(PAD_READY)
                    elif action!='pad' and active and not pad and protected(screen_state()):
                        active.recovery=Recovery()
                        status('保留当前副屏，检查连接中')
                        next_check=0
                    elif action!='pad' and active and not pad and sender() and display('check') and active.live(time.monotonic()):
                        status(active.layout.message)
                    else:
                        old_display=active is not None and not pad
                        try:
                            check_request(request,action=='pad')
                            if action=='pad':
                                pad_check(tid)
                                if old_display and protected(screen_state()): raise RuntimeError('请先开盖，保留副屏')
                            check_request(request,action=='pad')
                        except Superseded:
                            continue
                        except Exception as e:
                            if current_request()==request: status(str(e))
                        else:
                            cleanup(active)
                            active=PadSession(tid) if action=='pad' else Session(tid)
                            active.request=request
                            try:
                                active.start()
                                next_check=time.monotonic()+2
                            except Exception as e:
                                if type(active) is Session and active.started and protected(screen_state()) and sender():
                                    status('保留唯一显示器，检查副屏连接')
                                    active.recovery.pending=True
                                    next_check=0
                                    update_request(None,expected=request)
                                    continue
                                cleanup(active)
                                active=None
                                if current_request()!=request: continue
                                status('连接已停止，'+str(e))
                                if action=='pad' and old_display:
                                    update_request('start',expected=request)
                    update_request(None,expected=request)
                if isinstance(active,PadSession):
                    result=active.result()
                    if result!='ready' or (time.monotonic()>=next_check and
                            not run('/usr/bin/pgrep','-x','VenueTouch',allow=True)):
                        cleanup(active)
                        active=None
                        status('触控板已退出，恢复阅读界面')
                        if result=='display': update_request('start',expected=None)
                    elif time.monotonic()>=next_check:
                        next_check=time.monotonic()+3
                elif active and tid:
                    mode=active.standby
                    previous_phase=mode.phase if mode else None
                    if mode and mode.tick(time.monotonic()):
                        active.publish()
                        continue
                    if previous_phase:
                        # Let the sender redial the same virtual screen first.
                        active.recovery=Recovery()
                        active.recovery.pending=True
                        # A static desktop can need two seconds for the first IDR
                        # after reconnect. Do not spend a retry during that window.
                        next_check=time.monotonic()+6
                        active.publish()
                    if (time.monotonic()>=next_check or
                            (mode and active.recovery.pending and active.live(time.monotonic()))):
                        next_check=time.monotonic()+2
                        active.check_display(time.monotonic())
                        active.publish()
            except Exception as e:
                sleep.cancel('连接监控异常')
                log('monitor: '+str(e))
                if conn: conn.close()
                conn=None
                # A restarted server can reuse the same numeric transport id.
                if isinstance(e,ConnectionError) and type(active) is Session and tid:
                    tid=None
                    detached=time.monotonic()+10
                time.sleep(2)
    finally:
        cleanup(active)

def retire_touch_link(folder):
    # Only the old daemon needs this path. Never remove other files or apps.
    link=folder/'Venue Touch.app'
    try:
        if folder.is_symlink() or not link.is_symlink() or os.readlink(link)!=str(PAD_APP) or not PAD_APP.is_dir():
            return
        link.unlink()
        metadata=folder/'.DS_Store'
        if metadata.is_file() and not metadata.is_symlink() and set(folder.iterdir())=={metadata}:
            metadata.unlink()
        if not any(folder.iterdir()):
            folder.rmdir()
    except OSError as exc:
        log('legacy touch shortcut: '+str(exc))

if __name__=='__main__':
    if sys.argv[1:]==['diagnose']: diagnose()
    elif len(sys.argv)==2 and sys.argv[1] in ('sleep','wake'): control(sys.argv[1])
    elif len(sys.argv)==3 and sys.argv[1]=='rate' and sys.argv[2] in MODES: control(' '.join(sys.argv[1:]))
    elif len(sys.argv)>1 and sys.argv[1]=='settings':
        if len(sys.argv)!=6: sys.exit('settings clear|balanced|dense right|left|above|below|current offset 0|1')
        control(' '.join(sys.argv[1:]))
    elif len(sys.argv)>1 and sys.argv[1] in ('start','pad','pad-stop','stop','repair'): control(sys.argv[1])
    elif len(sys.argv)>1: sys.exit('命令无效')
    else:
        signal.signal(signal.SIGTERM,lambda *_:sys.exit(0))
        retire_touch_link(Path.home()/'Applications/Venue USB')
        monitor()
