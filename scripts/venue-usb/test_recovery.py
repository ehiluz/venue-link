"""No launcher, actual display, device or user preference changes."""
import socket, unittest, threading
from pathlib import Path
from unittest.mock import patch,Mock
with patch.object(Path,'read_text',return_value='test-device'):
    import controller as c
import cursor,relay
from test_relay import control

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        for name in ('log','status','run','sender','screen_state','current_request','display'):
            mock=patch.object(c,name)
            setattr(self,name,mock.start())
            self.addCleanup(mock.stop)
        self.current_request.return_value=None
        self.sender.return_value='42'
        self.run.return_value=''
        self.screen_state.return_value=('open','pair','internal')
        s=self.s=c.Session('1')
        s.layout=c.Layout(['auto'])
        s.recovery=c.Recovery()
        s.relay=Mock(last_rx=0)
        s.relay.video_ready.is_set.return_value=False
        s.sh=Mock(return_value='mShowingLockscreen=false')
        s.local=Mock(return_value=s.token+' 0 yes')
        s.launch_receiver=Mock()
        s.launch_sender=Mock()
        s.stop_sender=Mock()

    def test_long_closed_missing_and_sole(self):
        for state in ('closed missing other','unknown missing other','closed solo tablet','open solo tablet'):
            self.screen_state.return_value=tuple(state.split())
            self.s.recovery=c.Recovery()
            for t in range(0,90,2): self.s.check_display(t)
            self.s.stop_sender.assert_not_called()
            self.display.assert_not_called()

    def test_sender_and_tablet(self):
        self.sender.return_value=''
        with patch.object(c,'clear_disconnect'): self.s.check_display(1)
        self.s.launch_receiver.assert_called_once()
        self.s.launch_sender.assert_called_once()
        self.sender.return_value='1'
        self.s.relay.video_ready.is_set.return_value=True
        self.s.check_display(4)
        self.status.assert_called_with(self.s.layout.message)

    def test_retry_budget_and_reset(self):
        r=c.Recovery()
        self.assertEqual([r.due(t) for t in [0,1,6,15,16,34,120]],[1,0,2,0,3,-1,0])
        self.assertTrue(r.healthy(121))
        self.assertFalse(r.healthy(152))
        self.assertEqual(r.due(155),1)

    def test_stale_desktop_uses_control_traffic(self):
        self.s.relay.video_ready.is_set.return_value=True
        self.s.check_display(8)
        self.s.launch_receiver.assert_not_called()
        self.s.check_display(10)
        self.s.launch_receiver.assert_called_once()
        self.s.stop_sender.assert_not_called()

    def test_recheck_lid_before_restart(self):
        self.s.recovery.count=1
        self.screen_state.side_effect=[('open','pair','internal'),('closed','solo','tablet')]
        self.s.check_display(1)
        self.s.stop_sender.assert_not_called()

    def test_user_intent_preempts_recovery(self):
        self.current_request.return_value='stop later'
        self.s.check_display(1)
        self.s.launch_receiver.assert_not_called()
        self.s.stop_sender.assert_not_called()

    def test_rebind_only_same_session(self):
        self.run.return_value='someone 0 yes'
        self.assertFalse(self.s.reconnect('2'))
        self.s.cursor=True
        self.run.side_effect=[self.s.token+' 0 yes','7890']
        self.assertTrue(self.s.reconnect('3'))
        self.assertEqual((self.s.t,self.s.relay.port,self.s.relay.transport),('3',7890,'3'))

    def test_no_recovery_over_lock_or_new_owner(self):
        self.s.sh.return_value='mShowingLockscreen=true'
        self.s.check_display(1)
        self.s.sh.return_value=''
        self.s.local.return_value='other 0 yes'
        self.s.check_display(10)
        self.s.launch_receiver.assert_not_called()

class CursorTests(unittest.TestCase):
    def test_hello_port_and_fallback(self):
        hello=control(type='hello',pv=3,pixelsWide=2560,pixelsHigh=1600,cursorPort=9001,
            videoCaps=[dict(codec='h264',maxWidth=1864,maxHeight=1166)])
        self.assertEqual(relay.metadata(relay.receiver(hello,51234))['cursorPort'],51234)
        self.assertNotIn('cursorPort',relay.metadata(relay.receiver(hello)))

    def test_fallback_after_ack_preserves_order(self):
        got=[]
        ready=threading.Event()
        def send(frame):
            got.append(frame[4:])
            ready.set()
        link=Mock()
        link.recv.return_value=b''
        with patch.object(cursor,'connect',return_value=link):
            bridge=cursor.Cursor('1',send,Mock())
            self.addCleanup(bridge.close)
            bridge.confirmed=True
            data=b'{"type":"cursor","x":0.3412,"y":0.2000,"v":1,"s":7}'
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
                for msg in [b'{"type":"stop"}',data,data,b'{"type":"cursor","v":0,"s":5}']:
                    sock.sendto(msg,('127.0.0.1',bridge.port))
                self.assertTrue(ready.wait(1))
                bridge.close()
            self.assertEqual(got,[data])
            link.sendall.assert_called_once_with(bytes([len(data)])+data)

class ProtectionTests(unittest.TestCase):
    def test_stop_during_sole_display_does_not_tear_down(self):
        for state in ('closed solo tablet','open solo tablet','closed pair internal','unknown missing other'):
            commands=iter(['auto','stop user'])
            def request(): return next(commands)
            def next_event(*args):
                if mock_select.call_count==3: raise SystemExit()
                return [True],[],[]
            with patch.object(c,'screen_state',return_value=tuple(state.split())), \
                 patch.object(c,'track',return_value=Mock()),patch.object(c,'target',return_value='7'), \
                 patch.object(c.select,'select',side_effect=next_event) as mock_select, \
                 patch.object(c,'current_request',side_effect=request),patch.object(c,'check_request'), \
                 patch.object(c,'log'),patch.object(c,'status') as status,patch.object(c,'update_request'), \
                 patch.object(c.Session,'start'),patch.object(c.Session,'stop') as stop:
                with self.assertRaises(SystemExit): c.monitor()
                status.assert_called_with('请先开盖并确认内屏可用，保留副屏')
                # Only the daemon's mandatory finally block may clean up.
                stop.assert_called_once()

    def test_duplex_while_video_write_blocked(self):
        r=object.__new__(relay.Relay)
        r.stop=threading.Event()
        r.changed=threading.Event()
        r.profile="clear"
        r.refine=False
        r.video_ready=threading.Event()
        r.configured=threading.Event()
        r.log=Mock()
        host,src=socket.socketpair()
        dst,tablet=socket.socketpair()
        for s in (host,src,dst,tablet):
            s.settimeout(1)
            self.addCleanup(s.close)
        waiting=threading.Event()
        release=threading.Event()
        def busy(frame):
            waiting.set()
            release.wait(2)
        worker=threading.Thread(target=r.forward,args=(src,dst,busy,None))
        worker.start()
        try:
            host.sendall(control(type='dummy'))
            self.assertTrue(waiting.wait(1))
            ack=control(type='cursorAck')
            tablet.sendall(ack)
            self.assertEqual(c.readn(host,len(ack)),ack)
        finally:
            release.set()
            host.shutdown(socket.SHUT_WR)
            worker.join(2)
        self.assertFalse(worker.is_alive())

class PreparationTests(unittest.TestCase):
    def test_hot_start_reuses_files_skips_wake(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp,patch.object(c,'BASE',Path(tmp)):
            state='mAwake=true\nmShowingLockscreen=false\n'
            for name in ['guard.sh','cursor.jar']:
                p=c.BASE/name
                p.write_bytes(b'data')
                state+=c.hashlib.md5(p.read_bytes()).hexdigest()+'  '+name+'\n'
            s=c.Session('1')
            s.sh=Mock(side_effect=['Venue 8 7840',state,''])
            s.adb=Mock()
            s.wake=Mock()
            s.prepare_display()
            s.adb.assert_not_called()
            s.wake.assert_not_called()
            self.assertTrue(s.cursor)

    def test_only_insecure_lock_swipe(self):
        for locked in [0,1]:
            s=c.Session('1')
            def shell(cmd):
                if 'dumpsys trust' in cmd: return 'deviceLocked='+str(locked)
                if 'dumpsys display' in cmd: return 'mCurrentOrientation=3'
                if 'dumpsys window' in cmd: return 'mShowingLockscreen=true'
                return ''
            s.sh=Mock(side_effect=shell)
            with patch.object(c.time,'sleep'),self.assertRaisesRegex(RuntimeError,'解锁'):
                s.wake()
            swipes=[a.args[0] for a in s.sh.call_args_list if 'input swipe' in a.args[0]]
            self.assertEqual(swipes,[] if locked else ['input swipe 1280 1380 1280 220 380'])

    def test_probe_failure_protects_display(self):
        with patch.object(c,'run',side_effect=OSError('probe')):
            self.assertTrue(c.protected(c.screen_state()))

    def test_single_screen_start_does_not_kill_existing_sender(self):
        s=c.Session('1')
        with patch.object(c,'run',return_value='51'),patch.object(c,'status'), \
             patch.object(c,'screen_state',return_value=('closed','solo','tablet')), \
             patch.object(s,'stop_sender') as stop,self.assertRaisesRegex(RuntimeError,'开盖'):
            s.start()
        stop.assert_not_called()

class RediscoveryTests(unittest.TestCase):
    def test_only_restart_our_empty_server_when_still_plugged(self):
        serial=c.plistlib.dumps({'IORegistryEntryChildren':[{'USB Serial Number':c.SERIAL}]}).decode()
        owner='executable_absolute_path: "'+c.ADB+'"'
        empty='List of devices attached'
        for replies in [[''],[serial,'other'],[serial,owner,'some forward'],[serial,owner,'',empty+'\nother device']]:
            with patch.object(c,'run',side_effect=replies) as run:
                self.assertFalse(c.rediscover_usb())
                self.assertNotIn('kill-server',str(run.call_args_list))
        with patch.object(c,'run',side_effect=[serial,owner,'',empty,'']) as run,patch.object(c,'log'):
            self.assertTrue(c.rediscover_usb())
            run.assert_called_with(c.ADB,'kill-server',timeout=3)
