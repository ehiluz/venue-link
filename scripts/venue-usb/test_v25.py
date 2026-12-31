"""Local fixtures only. Never restart the real USB server or use the paired tablet."""
from pathlib import Path
from unittest.mock import Mock,patch
import tempfile,time,socket,threading,unittest
with patch.object(Path,'read_text',return_value='test-device'):
    import controller as c
import cursor,relay
from pacing import Pacing
from test_relay import control

def stats(**extra):
    sample=dict(type='stats',platform='android',transport='USB',fps=52,mbps=13,
                offsetKnown=True,drops=0,rtt=7,e2e50=40,e2e95=54)
    return {**sample,**extra}

class DiagnosticTests(unittest.TestCase):
    def test_exact_device(self):
        row=[c.SERIAL,'device','model:Venue_8_7840','usb:42','transport_id:7']
        self.assertEqual(c.transport(row),'7')
        for i in range(len(row)):
            bad=row.copy()
            bad[i]='unrelated'
            self.assertIsNone(c.transport(bad))
        self.assertIsNone(c.transport(row[:-1]+['transport_id:bad']))

    def test_layered(self):
        for state,expected in [('offline','离线'),('unauthorized','调试授权'),('device','不匹配')]:
            with patch.object(c,'run',return_value=c.SERIAL+' '+state):
                self.assertIn(expected,c.usb_info()[1])
        for present,expected in [(True,'ADB 未识别'),(False,'Mac 未识别')]:
            with patch.object(c,'run',return_value=''),patch.object(c,'usb_present',return_value=present):
                self.assertIn(expected,c.usb_info()[1])

    def test_installed_receiver_is_not_always_in_foreground(self):
        data='package:/data/app/'+c.PKG+'/base.apk\npackage:/data/app/'+c.PAD_PKG+'/base.apk\n'
        with tempfile.TemporaryDirectory() as tmp,patch.object(c,'BASE',Path(tmp)), \
             patch.object(c,'PAD_TICKET',Path(tmp)/'ticket'),patch.object(c,'usb_info',return_value=('1','ok')), \
             patch.object(c,'screen_state',return_value=('open','pair','internal')),patch.object(c,'sender',return_value='1'), \
             patch.object(c,'run',return_value=data+'mCurrentFocus=Window{other/app}'),patch('builtins.print') as report:
            c.diagnose()
            report.assert_any_call('副屏或平板接收端未就绪')

    def test_targeted_reconnect(self):
        raw=c.SERIAL+' offline model:Venue_8_7840 usb:4 transport_id:8'
        ready=raw.replace('offline','device')
        with patch.object(c,'run',side_effect=[raw,raw,'',ready]) as run,patch.object(c.time,'sleep'):
            self.assertEqual(c.repair_transport()[0],'8')
            self.assertEqual(run.call_args_list[2].args,(c.ADB,'-t','8','reconnect'))

    def test_wake(self):
        self.assertFalse(c.wake_gap(None,100,10))
        self.assertFalse(c.wake_gap((100,10),101,11))
        self.assertTrue(c.wake_gap((100,10),401,11))
        self.assertTrue(c.wake_gap((100,10),401,311))

    def test_offline_rate_and_lid(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(c,'BASE',Path(tmp)):
            self.assertEqual(c.rate_mode(),'auto')
            c.set_rate(None,'45')
            self.assertEqual(c.rate_mode(),'45')
            with self.assertRaises(ValueError): c.set_rate(None,'other')
            with patch.object(c,'screen_state',return_value=('closed','solo','tablet')):
                with self.assertRaises(RuntimeError): c.set_rate(Mock(),'30')
            self.assertEqual(c.rate_mode(),'45')

    def test_pad_retry_once_with_new_ticket(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(c,'BASE',Path(tmp)), \
             patch.object(c,'PAD_TICKET',Path(tmp)/'ticket'),patch.object(c,'log'), \
             patch.object(c,'screen_state',return_value=('open','missing','internal')):
            pad=c.PadSession('1')
            old=pad.token
            c.PAD_TICKET.write_text(old+' 1234')
            pad.start_once=Mock(side_effect=[c.PadHandshakeError(),None])
            pad.start()
            self.assertEqual(pad.start_once.call_count,2)
            self.assertNotEqual(old,pad.token)
            self.assertFalse(c.PAD_TICKET.exists())
            pad.start_once=Mock(side_effect=c.PadHandshakeError())
            pad.flag.write_text('display')
            with self.assertRaises(c.PadHandshakeError): pad.start()
            self.assertEqual(pad.start_once.call_count,1)

    def test_reconnect_bridge_keeps_fallback(self):
        dead,live=Mock(),Mock()
        dead.recv.return_value=b''
        live.recv.return_value=b'\1'
        forwarded,restored=threading.Event(),threading.Event()
        def log(s):
            if 'bridge restored' in s: restored.set()
        with patch.object(cursor,'connect',side_effect=[dead,live]):
            b=cursor.Cursor('4',lambda _: forwarded.set(),log)
            try:
                b.confirmed=True
                with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
                    sock.sendto(b'{"type":"cursor","v":0,"s":1}',('127.0.0.1',b.port))
                    self.assertTrue(forwarded.wait(1))
                    self.assertTrue(restored.wait(2))
                    self.assertTrue(b.linked)
                    event=threading.Event()
                    live.sendall.side_effect=lambda data:event.set()
                    sock.sendto(b'{"type":"cursor","v":0,"s":2}',('127.0.0.1',b.port))
                    self.assertTrue(event.wait(1))
            finally: b.close()

class PacingTests(unittest.TestCase):
    def setUp(self):
        self.p=Pacing()
        self.p.selected=60

    def test_cap_preserves_raster(self):
        hello=dict(type='hello',pv=3,pixelsWide=2560,pixelsHigh=1600,
                   videoCaps=[dict(codec='h264',maxWidth=1864,maxHeight=1166,maxFrameRate=60)])
        cap=relay.metadata(relay.receiver(control(**hello),fps=45))['videoCaps'][0]
        self.assertEqual((cap['maxWidth'],cap['maxHeight'],cap['maxFrameRate']),(1856,1160,45))
        hello['videoCaps'][0]['maxFrameRate']=24
        self.assertEqual(relay.metadata(relay.receiver(control(**hello),fps=45))['videoCaps'][0]['maxFrameRate'],24)

    def busy(self,t,**overrides):
        self.p.sample(stats(**dict(dict(e2e50=145,e2e95=185,rtt=78),**overrides)),t)

    def test_downgrade_cooldown_and_return(self):
        p=self.p
        for t in [1,6,11]: self.busy(t)
        self.assertEqual(p.take(True,12),45)
        p.selected=45
        for t in [16,21,26]: self.busy(t)
        self.assertIsNone(p.take(True,27))
        for t in [31,36]: self.busy(t)
        self.assertEqual(p.take(True,37),30)
        p.selected=30
        for t in [51,56,61]: p.sample(stats(fps=30),t)
        self.assertEqual(p.take(True,62),45)
        p.selected=45
        for t in [76,81,86]: p.sample(stats(fps=45),t)
        self.assertEqual(p.take(True,87),60)

    def test_ignore_static_bad_data_and_isolated_peak(self):
        for change in [dict(fps=0),dict(offsetKnown=False),dict(rtt=None),dict(e2e95=80),
                       dict(transport='wifi'),dict(mbps=float('nan')),dict(mbps=10**400)]:
            self.p.reset('auto')
            for t in [1,6,11]: self.busy(t,**change)
            self.assertIsNone(self.p.take(True,12))
        self.p.sample(stats(),16)
        self.busy(21)
        self.assertIsNone(self.p.take(True,22))

    def test_drop_delta_and_protection(self):
        p=self.p
        p.sample(stats(drops=50),1)
        for t in [6,11,16]: self.busy(t,rtt=8,drops=50+2*t)
        self.assertEqual(p.request,45)
        self.assertIsNone(p.take(False,17))
        self.assertEqual(p.target,60)
        for t in [21,26,31]: self.busy(t)
        self.assertIsNone(p.take(True,39))
        p.reset('60')
        for t in [42,47,52]: self.busy(t)
        self.assertIsNone(p.take(True,53))

    def test_no_capture_restart_in_mid_scroll(self):
        p=self.p
        for t in (1,6,11): self.busy(t)
        p.last_frame=11.1
        self.assertIsNone(p.take(True,11.2))
        self.assertEqual(p.take(True,12),45)
        p.selected=45
        for t in (26,31,36): p.sample(stats(fps=0,e2e50=None,e2e95=None),t)
        p.last_frame=36
        self.assertIsNone(p.take(True,36.1))
        self.assertEqual(p.take(True,37),60)

    def test_severe_delay_needs_corroboration(self):
        for rtt,expected in [(3,None),(120,45)]:
            p=Pacing()
            p.selected=60
            for t in (1,6,11): p.sample(stats(e2e50=250,e2e95=300,rtt=rtt),t)
            p.last_frame=11
            self.assertEqual(p.take(True,11.1),expected)

    def test_previous_scroll_never_steps_down(self):
        # The two successive windows that reduced the V2.5 cap on Dec 30.
        self.p.sample(stats(drops=15),1)
        self.p.sample(stats(e2e50=43.5,e2e95=85.5,rtt=61,drops=15),6)
        self.p.sample(stats(e2e50=41.5,e2e95=46.5,rtt=14,drops=25),11)
        self.assertIsNone(self.p.take(True,14))
        for t in (16,21,26,31): self.busy(t,e2e50=55,e2e95=250,drops=t*10)
        self.assertIsNone(self.p.take(True,32))

    def test_gap_burst_or_reconnect_invalidates_history(self):
        for times in [(1,1.1,1.2),(1,6,15),(1,6,6)]:
            self.p.reset('auto')
            for t in times: self.busy(t)
            self.assertIsNone(self.p.take(True,times[-1]+1))
        self.p.reset('auto')
        for t in (1,6): self.busy(t)
        self.p.reconnect()
        self.p.selected=60
        self.busy(11)
        self.assertIsNone(self.p.take(True,12))

    def test_healthy_or_idle_cancels_pending_reduction(self):
        for fps in (0,55):
            self.p.reset('auto')
            for t in (1,6,11): self.busy(t)
            self.assertEqual(self.p.request,45)
            self.p.sample(stats(fps=fps),16)
            self.assertIsNone(self.p.take(True,17))

    def test_persistent_decode_pressure_while_moving(self):
        for t in (1,6,11,16):
            self.busy(t,fps=12,mbps=7,dec50=44,rtt=12)
            self.p.last_frame=t
            self.assertEqual(self.p.take(True,t+.1),45 if t==16 else None)

class IntegrationTests(unittest.TestCase):
    def test_usb_feedback_reconfigures_same_pipeline(self):
        r=object.__new__(relay.Relay)
        r.stop=threading.Event()
        r.changed=threading.Event()
        r.video_ready=threading.Event()
        r.configured=threading.Event()
        r.profile='balanced'
        r.refine=False
        r.log=Mock()
        r.policy=Pacing()
        host,src=socket.socketpair()
        dst,tablet=socket.socketpair()
        for s in (host,src,dst,tablet):
            s.settimeout(2)
            self.addCleanup(s.close)
        def receive(conn):
            size=c.readn(conn,4)
            return relay.metadata(size+c.readn(conn,int.from_bytes(size,'big')))
        t=threading.Thread(target=r.forward,args=(src,dst,dst.sendall,None),daemon=True)
        t.start()
        try:
            tablet.sendall(control(type='hello',pv=3,pixelsWide=2560,pixelsHigh=1600,
                panel=dict(pixelsWide=2560,pixelsHigh=1600,scale=2),
                videoCaps=[dict(codec='h264',maxWidth=1864,maxHeight=1166,maxFrameRate=60)]))
            before=receive(host)
            self.assertEqual(before['videoCaps'][0]['maxFrameRate'],60)
            host.sendall(control(type='streamConfig',codec='h264',width=1856,height=1160,framesPerSecond=60))
            self.assertEqual(receive(tablet)['type'],'streamConfig')
            # Feed the actual relay three windows on a simulated five-second clock.
            with patch.object(relay,'time') as clock:
                clock.monotonic.side_effect=[1,6,11]
                tablet.sendall(control(**stats(e2e50=155,e2e95=220,rtt=85))*3)
                for _ in range(3): self.assertEqual(receive(host)['type'],'stats')
            session=c.Session('12')
            session.layout=Mock(pending=0)
            session.relay=r
            session.recovery=c.Recovery()
            r.video_ready.set()
            with patch.object(c,'sender',return_value='77'),patch.object(c,'current_request',return_value=None), \
                 patch.object(c,'screen_state',return_value=('open','pair','internal')),patch.object(c,'log'):
                session.check_display(12)
            after=receive(host)
            self.assertEqual(after['videoCaps'][0]['maxFrameRate'],45)
            self.assertEqual(before['panel'],after['panel'])
        finally:
            r.stop.set()
            host.shutdown(socket.SHUT_WR)
            t.join(2)
        self.assertFalse(t.is_alive())

    def test_tracker_resubscribes_on_resume(self):
        old=Mock()
        new=Mock()
        with patch.object(c,'status'),patch.object(c,'log'),patch.object(c,'current_request',return_value=None), \
             patch.object(c,'track',side_effect=[old,new]) as track,patch.object(c,'rediscover_usb') as rescan, \
             patch.object(c.time,'time',side_effect=[10,200]),patch.object(c.time,'monotonic',side_effect=[1,2]), \
             patch.object(c.select,'select',side_effect=[([],[],[]),SystemExit()]):
            with self.assertRaises(SystemExit): c.monitor()
            old.close.assert_called_once()
            self.assertEqual(track.call_count,2)
            rescan.assert_called_once()
