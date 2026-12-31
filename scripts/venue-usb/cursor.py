"""A separate, session-scoped ADB stream for OpenDisplay's existing cursor echo."""
import re
import socket
import select
import threading
import time

# The sender emits exactly these two shapes. Never tunnel arbitrary UDP payloads.
POSITION = re.compile(rb'\{"type":"cursor",(?:"x":[01]\.\d{4},"y":[01]\.\d{4},"v":1|"v":0),"s":(\d{1,20})\}')
COMMAND = b'exec:CLASSPATH=/data/local/tmp/venueusb/cursor.jar app_process /system/bin CursorBridge'

def connect(transport):
    sock=socket.create_connection(('127.0.0.1',5037),2)
    try:
        sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        for service in (b'host:transport-id:'+transport.encode('ascii'), COMMAND):
            sock.sendall(b'%04x'%len(service)+service)
            if sock.recv(4,socket.MSG_WAITALL)!=b'OKAY':
                raise ConnectionError('ADB cursor stream unavailable')
        if sock.recv(1)!=b'\1':
            raise ConnectionError('cursor helper unavailable')
        sock.settimeout(.20)
        return sock
    except BaseException:
        sock.close()
        raise

class Cursor:
    def __init__(self,transport,send,log):
        self.udp=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        self.udp.bind(('127.0.0.1',0))
        self.port=self.udp.getsockname()[1]
        self.udp.settimeout(.25)
        self.done=threading.Event()
        self.confirmed=False
        self.linked=False
        self.repair=threading.Event()
        self.send=send
        self.log=log
        self.worker=threading.Thread(target=self.run,args=(transport,),daemon=True)
        self.worker.start()

    def close(self):
        self.done.set()
        self.udp.close()
        self.worker.join(.4)

    def run(self,transport):
        link=None
        result=[]
        try:
            try:
                link=connect(transport)
            except OSError:
                self.log('cursor initial bridge unavailable')
            self.linked=link is not None
            peer=None
            last=-1
            # Keep forwarding positions over TCP while app_process restarts.
            # An unfinished connector belongs to this UDP session only.
            retry_at=time.monotonic()+.35
            heartbeat=time.monotonic()+2
            attempt=0
            pending=None
            def dial():
                try: candidate=connect(transport)
                except OSError: candidate=None
                result.append(candidate)
                if self.done.is_set() and candidate: candidate.close()
            while not self.done.is_set():
                now=time.monotonic()
                if self.repair.is_set():
                    self.repair.clear()
                    retry_at=heartbeat=now
                if pending and not pending.is_alive():
                    link=result.pop()
                    pending=None
                    if link:
                        heartbeat=now+2
                        self.linked=True
                        attempt=0
                        self.log('cursor bridge restored')
                    else:
                        attempt=min(attempt+1,5)
                        retry_at=now+min(2**attempt,30)
                if not link and not pending and now>=retry_at:
                    pending=threading.Thread(target=dial,daemon=True)
                    pending.start()
                try:
                    data,addr=self.udp.recvfrom(256)
                except socket.timeout:
                    if link and time.monotonic()>=heartbeat:
                        try:
                            # CursorBridge acknowledges length 0 without moving the pointer.
                            link.sendall(b'\0')
                            if link.recv(1)!=b'\1': raise ConnectionError('cursor heartbeat')
                            heartbeat=time.monotonic()+2
                        except OSError:
                            link.close()
                            link=None
                            self.linked=False
                            retry_at=time.monotonic()+.35
                            self.log('cursor bridge lost, falling back to video TCP')
                    continue
                match=POSITION.fullmatch(data)
                if not match or (peer and peer!=addr): continue
                seq=int(match[1])
                if seq<=last: continue
                peer,last=addr,seq
                # Under USB load skip superseded positions, never entire
                # gestures. The most recent visible/hidden state wins.
                for _ in range(32):
                    if not select.select([self.udp],[],[],0)[0]: break
                    newer,source=self.udp.recvfrom(256)
                    match=POSITION.fullmatch(newer)
                    if source==peer and match and int(match[1])>last:
                        last=int(match[1])
                        data=newer
                if link:
                    try:
                        link.sendall(bytes([len(data)])+data)
                        if link.recv(1)!=b'\1': raise ConnectionError('bridge closed')
                        heartbeat=time.monotonic()+2
                        continue
                    except OSError:
                        link.close()
                        link=None
                        self.linked=False
                        retry_at=time.monotonic()+.35
                        self.log('cursor bridge lost, falling back to video TCP')
                # Before cursorAck the sender is already mirroring on TCP. Once
                # confirmed it only sends UDP, so take over mirroring on failure.
                if self.confirmed and not self.done.is_set():
                    self.send(len(data).to_bytes(4,'big')+data)
        except (OSError,ValueError) as exc:
            if not self.done.is_set(): self.log('cursor TCP fallback: '+str(exc))
        finally:
            self.done.set()
            self.linked=False
            if link: link.close()
            if result and result[0]: result[0].close()
            self.udp.close()
