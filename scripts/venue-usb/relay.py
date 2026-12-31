"""Loopback-only OpenDisplay 1.37.1 adaptation for this tablet's Intel AVC decoder.

Live frames are forwarded without decoding, storing or replaying. The original encoder uses
progressive H.264 High with frame reordering disabled. Announce its Constrained
High subset to let Intel select low delay. Only touch a known SPS on this link.
"""
import json
import select
import socket
import threading
import time
from cursor import Cursor
from pacing import Pacing
from contextlib import closing

SIZE = (1856,1160)
DESKTOPS = {'clear': (928,580), 'balanced': (1120,700), 'dense': (1280,800)}
KEYFRAME = b'\x00\x00\x00\x0d{"type":"kf"}'
# Bytes between the Annex B start codes (including the nal_unit_header).
SPS = bytes.fromhex('2764002aac1316501d0093f97000c0c0017700005dc17bdf07c2211960')
START = b'\x00\x00\x00\x01'


def packets(buf, block, limit):
    """Deal with fragmented and coalesced length-prefixed messages."""
    buf.extend(block)
    while len(buf) >= 4:
        size = int.from_bytes(buf[:4], 'big')
        if not 0 < size <= limit:
            raise ValueError('invalid OpenDisplay packet length')
        if len(buf) < size + 4:
            return
        frame = buf[:size+4]
        del buf[:size+4]
        yield frame


def metadata(frame):
    try:
        obj = json.loads(frame[4:])
        return obj if isinstance(obj,dict) else {}
    except (ValueError, RecursionError):
        return {}


def receiver(frame, cursor_port=None, profile='clear', fps=60):
    if b'"hello"' not in frame:
        return frame
    data = metadata(frame)
    if (data.get('type'), data.get('pv'), data.get('pixelsWide'), data.get('pixelsHigh')) != ('hello',3,2560,1600):
        return frame
    caps = data.get('videoCaps')
    if not isinstance(caps, list):
        return frame
    for cap in caps:
        if not isinstance(cap,dict) or cap.get('codec') != 'h264':
            continue
        if (cap.get('maxWidth'), cap.get('maxHeight')) != (1864,1166):
            continue
        cap['maxWidth'], cap['maxHeight'] = SIZE
        if fps in (45,30):
            limit=cap.get('maxFrameRate')
            if limit is None or (type(limit) is int and limit>fps):
                cap['maxFrameRate']=fps
        data['maxEncodeWide'], data['maxEncodeHigh'] = SIZE
        panel=data.get('panel')
        if (profile in DESKTOPS and profile!='clear' and isinstance(panel,dict) and
                (panel.get('pixelsWide'),panel.get('pixelsHigh'),panel.get('scale'))==(2560,1600,2)):
            # Present the transport's pixel grid as the raster limit. A larger
            # logical desktop is then an explicit 2x mode in DesktopPolicy.
            # The Android surface and legacy dimensions stay at native size.
            panel['pixelsWide'],panel['pixelsHigh']=SIZE
            panel['pointsWide'],panel['pointsHigh']=DESKTOPS[profile]
        if data.get('cursorPort')==9001:
            if cursor_port: data['cursorPort']=cursor_port
            else: del data['cursorPort']
        payload=json.dumps(data, separators=(',',':')).encode()
        return len(payload).to_bytes(4,'big') + payload
    return frame


class Stream:
    def __init__(self, log, policy=None):
        self.policy=policy
        self.enabled=False
        self.reported=False
        self.log=log

    def video(self, frame):
        if frame[4:11] != b'{"cap":':
            if b'streamConfig' in frame[:256]:
                config=metadata(frame)
                self.enabled=(config.get('type')=='streamConfig' and config.get('codec')=='h264'
                              and (config.get('width'), config.get('height'))==SIZE)
                if self.policy and self.enabled:
                    self.policy.selected=config.get('framesPerSecond')
                    self.log('stream cap '+str(self.policy.selected)+' fps')
            return
        if not self.enabled:
            return
        offset=frame.find(START,11,128)
        if offset<0 or frame[offset-1]!=125:
            return
        if frame.startswith(START+SPS+START,offset):
            frame[offset+6] |= 0x0c  # constraint_set4_flag and constraint_set5_flag
            if not self.reported:
                self.log('AVC low delay enabled at %dx%d' % SIZE)
                self.reported=True


class Refinement:
    """Request one static replay after sustained motion, never on each pause."""
    def __init__(self):
        self.last=None
        self.frames=0
        self.cooldown=0
        self.lock=threading.Lock()

    def frame(self,now):
        with self.lock:
            # A late capture can land just before the quiet-period check.
            # Keep an armed request until due() consumes it.
            if self.frames<20 and self.last is not None and now-self.last>1.0:
                self.frames=0
            self.last=now
            self.frames=min(20,self.frames+1)

    def due(self,now):
        with self.lock:
            if self.last is None or now-self.last<1.1: return False
            ready=self.frames>=20 and now>=self.cooldown
            self.frames=0
            if ready: self.cooldown=now+8
            return ready

class Relay:
    def __init__(self, port, log, transport=None, profile='clear', refine=False, mode='auto'):
        self.policy=Pacing(mode)
        self.cursor=None
        self.profile=profile
        self.refine=refine
        self.changed=threading.Event()
        self.transport=transport
        self.paused=threading.Event()
        self.sleep_hint=threading.Event()
        self.video_ready=threading.Event()
        self.configured=threading.Event()
        self.last_rx=time.monotonic()
        self.port=port
        self.log=log
        self.stop=threading.Event()
        self.listener=socket.socket()
        self.listener.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        self.listener.bind(('127.0.0.1',9100))
        self.listener.listen(1)
        self.listener.settimeout(.5)
        self.thread=threading.Thread(target=self.serve,daemon=True)
        self.thread.start()

    def configure(self,profile,refine):
        self.refine=refine
        if self.profile!=profile:
            self.profile=profile
            self.changed.set()

    def close(self):
        self.stop.set()
        self.listener.close()
        self.thread.join(1)

    def serve(self):
        while not self.stop.is_set():
            try:
                client,_=self.listener.accept()
                with closing(client):
                    if self.paused.is_set():
                        self.park(client)
                    else:
                        self.connect_device(client)
            except socket.timeout:
                continue
            except (OSError, ValueError) as exc:
                if not self.stop.is_set():
                    self.log('USB transport: '+str(exc))

    def park(self,client):
        # Keep the Mac display alive locally. No ADB video/cursor connection.
        # Leave the receive buffer bounded so the sender applies backpressure.
        # Close on wake to negotiate a fresh configuration, IDR and cursor.
        client.settimeout(1)
        client.setsockopt(socket.SOL_SOCKET,socket.SO_RCVBUF,32768)
        heartbeat=b'{"type":"ping"}'
        self.log('standby: local sender parked, USB video and cursor paused')
        while self.paused.is_set() and not self.stop.is_set():
            client.sendall(len(heartbeat).to_bytes(4,'big')+heartbeat)
            for _ in range(20):
                if not self.paused.is_set() or self.stop.wait(.1): return

    def connect_device(self,client):
        with socket.create_connection(('127.0.0.1',self.port),timeout=1) as device:
            # Bound the queue into ADB to roughly one large frame.
            device.setsockopt(socket.SOL_SOCKET,socket.SO_SNDBUF,128*1024)
            for conn in (client,device):
                conn.settimeout(2)
                conn.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
            self.pipe(client,device)

    def pipe(self,src,dst):
        self.policy.reconnect()
        lock=threading.Lock()
        def send(data):
            with lock: dst.sendall(data)
        cursor=None
        self.video_ready.clear()
        try:
            if self.transport:
                try: cursor=Cursor(self.transport,send,self.log)
                except OSError as exc: self.log('cursor TCP only: '+str(exc))
            self.cursor=cursor
            self.forward(src,dst,send,cursor)
        finally:
            self.cursor=None
            self.video_ready.clear()
            self.configured.clear()
            if cursor: cursor.close()

    def forward(self,src,dst,send,cursor):
        # A video write under backpressure must not starve acknowledgements,
        # heartbeats or statistics travelling in the opposite direction.
        done=threading.Event()
        refresh=Refinement()
        policy=getattr(self,"policy",None)
        stream=Stream(self.log,policy)
        changed=self.changed
        paused=getattr(self,'paused',None)
        def receive():
            inbound=bytearray()
            hello=None
            def announce(frame):
                return receiver(frame,cursor.port if cursor else None,self.profile,policy.target if policy else 60)
            try:
                while not done.is_set() and not self.stop.is_set():
                    if changed.is_set() and hello:
                        changed.clear()
                        src.sendall(announce(hello))
                    if stream.reported and self.refine and refresh.due(time.monotonic()):
                        src.sendall(KEYFRAME)
                        self.log('static text refresh requested')
                    if not select.select([dst],[],[],.15)[0]: continue
                    block=dst.recv(65536)
                    if not block: return
                    for frame in packets(inbound,block,1<<20):
                        if b'"sleeping"' in frame and metadata(frame).get('type')=='sleeping':
                            # Forwarding this would destroy the Mac virtual display.
                            self.sleep_hint.set()
                            self.log('receiver sleep notification')
                            return
                        self.last_rx=time.monotonic()
                        if policy and b'"stats"' in frame:
                            policy.sample(metadata(frame),self.last_rx)
                        if cursor and b'"cursorAck"' in frame and metadata(frame).get('type')=='cursorAck':
                            cursor.confirmed=True
                            self.log('cursor confirmed via USB')
                        if b'"hello"' in frame and metadata(frame).get('type')=='hello':
                            hello=frame
                            changed.clear()
                        src.sendall(announce(frame))
            except (OSError,ValueError) as exc:
                if not done.is_set() and not self.stop.is_set():
                    self.log('USB receiver: '+str(exc))
            finally:
                done.set()
        reader=threading.Thread(target=receive,daemon=True)
        reader.start()
        outbound=bytearray()
        try:
            while not done.is_set() and not self.stop.is_set():
                if paused and paused.is_set(): return
                if not select.select([src],[],[],.25)[0]: continue
                block=src.recv(65536)
                if not block: return
                for frame in packets(outbound,block,32<<20):
                    if paused and paused.is_set(): return
                    stream.video(frame)
                    send(frame)
                    if stream.enabled and not self.configured.is_set(): self.configured.set()
                    if frame[4:11]==b'{"cap":':
                        if policy: policy.last_frame=time.monotonic()
                        if self.refine: refresh.frame(time.monotonic())
                        if not self.video_ready.is_set(): self.video_ready.set()
        finally:
            done.set()
            for sock in (src,dst):
                try: sock.shutdown(socket.SHUT_RDWR)
                except OSError: pass
            reader.join(.5)
