import socket,threading,unittest,time
from unittest.mock import Mock,patch
from pathlib import Path
with patch.object(Path,'read_text',return_value='test-device'):
    import controller as c
import standby as st,relay
from test_relay import control

class PowerTests(unittest.TestCase):
    def setUp(self):
        self.session=Mock(token='a'*16)
        self.relay=self.session.relay
        self.relay.paused=threading.Event()
        self.relay.sleep_hint=threading.Event()
        self.mode=st.Standby(self.session,Mock(),Mock())
        self.mode.probe=Mock(return_value=st.ASLEEP)

    def test_sample(self):
        self.assertEqual(st.power('mAwake=false\nmShowingLockscreen=true'),st.ASLEEP)
        self.assertEqual(st.power('mAwake=true\nmShowingLockscreen=true'),st.LOCKED)
        self.assertEqual(st.power('mAwake=true\nmShowingLockscreen=false\nDisplay Power: state=ON'),'on')
        self.assertIsNone(st.power('device offline'))

    def test_menu_and_input(self):
        self.session.sh.return_value='ok'
        self.mode.sleep()
        self.assertTrue(self.relay.paused.is_set())
        self.assertIn('input keyevent 223',self.session.sh.call_args.args[0])
        self.session.sh.reset_mock()
        with patch.object(st,'last_input',return_value=self.mode.armed-.2):
            self.assertTrue(self.mode.tick(time.monotonic()))
            self.session.sh.assert_not_called()
        with patch.object(st,'last_input',return_value=self.mode.armed+.1):
            self.assertTrue(self.mode.tick(time.monotonic()+1))
            self.assertEqual(self.mode.phase,st.WAKING)
            self.assertIn('input keyevent 224',self.session.sh.call_args.args[0])
        self.mode.probe.return_value='on'
        self.assertFalse(self.mode.tick(time.monotonic()+3))
        self.assertFalse(self.relay.paused.is_set())

    def test_user_and_owner_guard(self):
        self.session.live.return_value=False
        with self.assertRaises(RuntimeError): self.mode.sleep()
        self.session.sh.assert_not_called()
        self.session.live.return_value=True
        self.session.sh.return_value=''
        with self.assertRaises(RuntimeError): self.mode.sleep()
        line=self.session.sh.call_args.args[0]
        for fragment in [self.session.token,'CONFIGURED','! -f stop','mCurrentFocus']:
            self.assertIn(fragment,line)

    def test_physical_unlock_and_long_idle(self):
        self.relay.sleep_hint.set()
        self.mode.next_probe=time.monotonic()+3
        self.assertTrue(self.mode.tick(time.monotonic()))
        with patch.object(st,'last_input',return_value=0):
            self.assertTrue(self.mode.tick(time.monotonic()+600))
            self.mode.probe.return_value='on'
            self.assertFalse(self.mode.tick(time.monotonic()+605))
        self.session.sh.assert_not_called()

    def test_secure_or_unknown_keyguard(self):
        for state in ['deviceLocked=1','','deviceLocked=10']:
            self.mode.enter(st.ASLEEP,time.monotonic())
            self.session.sh.return_value='ok'
            self.mode.wake()
            self.session.sh.reset_mock()
            self.session.sh.return_value=state
            self.mode.probe.return_value=st.LOCKED
            for n in [2,4,6]: self.assertTrue(self.mode.tick(time.monotonic()+n))
            self.assertNotIn('input swipe',str(self.session.sh.call_args_list))
            self.assertEqual(self.mode.phase,st.LOCKED)
            self.assertTrue(self.relay.paused.is_set())
        self.mode.probe.return_value='on'
        self.assertFalse(self.mode.tick(time.monotonic()+10))

    def test_commands_never_change_other_modes(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d,patch.object(c,'BASE',Path(d)):
            for active in [None,c.PadSession('4')]:
                for op in ['sleep','wake']:
                    c.settings_command(active,op+' aabbccddee')
                    self.assertIn('请先连接副屏',(c.BASE/'applied-aabbccddee').read_text())

class RelayTests(unittest.TestCase):
    def test_sleep_event_stays_local(self):
        r=object.__new__(relay.Relay)
        for name in ['stop','changed','paused','sleep_hint','configured','video_ready']:
            setattr(r,name,threading.Event())
        r.profile='clear'
        r.refine=False
        r.log=Mock()
        host,src=socket.socketpair()
        dst,tablet=socket.socketpair()
        for s in (host,src,dst,tablet):
            s.settimeout(2)
            self.addCleanup(s.close)
        t=threading.Thread(target=r.forward,args=(src,dst,dst.sendall,None),daemon=True)
        t.start()
        tablet.sendall(control(type='sleeping'))
        self.assertTrue(r.sleep_hint.wait(1))
        t.join(1)
        self.assertFalse(t.is_alive())
        self.assertEqual(host.recv(1),b'')

    def test_pause_no_device_dial_until_resume(self):
        r=object.__new__(relay.Relay)
        r.paused=threading.Event()
        r.paused.set()
        r.stop=threading.Event()
        r.log=Mock()
        r.listener=socket.socket()
        self.addCleanup(r.listener.close)
        r.listener.bind(('127.0.0.1',0))
        r.listener.listen()
        r.listener.settimeout(.1)
        r.connect_device=Mock(side_effect=lambda _:r.stop.set())
        t=threading.Thread(target=r.serve,daemon=True)
        t.start()
        with socket.create_connection(r.listener.getsockname(),timeout=2) as client:
            self.assertIn(b'ping',client.recv(1024))
            r.connect_device.assert_not_called()
            r.paused.clear()
            self.assertEqual(client.recv(1),b'')
        with socket.create_connection(r.listener.getsockname(),timeout=2):
            t.join(1)
            r.connect_device.assert_called_once()
