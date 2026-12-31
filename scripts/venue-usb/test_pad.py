"""No real USB, shortcuts or input events during these checks."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock
with patch.object(Path, 'read_text', return_value='test-device'):
    import controller as c


class PadTest(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=Path(temp.name)
        for name,value in [('BASE',root),('CMD',root/'request'), ('PAD_APP',root), ('PAD_TICKET',root/'pad-session'),
                           ('screen_state',Mock(return_value=('open','pair','internal'))),
                           ('run',Mock(return_value='package:pad.apk')),('log',Mock()),('status',Mock())]:
            swapped=patch.object(c,name,value)
            swapped.start()
            self.addCleanup(swapped.stop)

    def test_retire_touch_link(self):
        folder=c.BASE/'Venue USB'
        folder.mkdir()
        (folder/'Venue Touch.app').symlink_to(c.PAD_APP)
        (folder/'.DS_Store').touch()
        c.retire_touch_link(folder)
        self.assertFalse(folder.exists())

    def test_retire_preserves_unrelated_files_and_links(self):
        folder=c.BASE/'Venue USB'
        folder.mkdir()
        link=folder/'Venue Touch.app'
        link.symlink_to(c.BASE/'different')
        c.retire_touch_link(folder)
        self.assertTrue(link.is_symlink())
        link.unlink()
        link.symlink_to(c.PAD_APP)
        (folder/'keep').touch()
        c.retire_touch_link(folder)
        self.assertFalse(link.is_symlink())
        self.assertTrue((folder/'keep').is_file())

    def test_lid_or_single_screen(self):
        for state in [('closed','pair','tablet'), ('open','solo','tablet'), ('unknown','missing','other')]:
            c.screen_state.return_value=state
            with self.assertRaisesRegex(RuntimeError,'内屏'): c.pad_check('4')
        c.run.assert_not_called()

    def test_stale_grant_rejected(self):
        (c.BASE/'pad-access').write_text('ok')
        with self.assertRaisesRegex(RuntimeError,'辅助功能'): c.pad_check('4')

    def test_session_owns_only_its_forward(self):
        pad=c.PadSession('3')
        pad.linked=pad.started=True
        pad.port='7890'
        pad.flag.write_text('lost')
        c.PAD_TICKET.write_text('other 1234')
        pad.stop()
        self.assertEqual(c.PAD_TICKET.read_text(),'other 1234')
        c.run.assert_any_call(c.ADB,'-t','3','forward','--remove','tcp:7890',allow=True)
        self.assertEqual(c.run.call_count,1)
        self.assertFalse(pad.flag.exists())

    def test_own_ticket_stops_activity(self):
        pad=c.PadSession('3')
        pad.started=True
        c.PAD_TICKET.write_text(pad.token+' 1234')
        pad.stop()
        self.assertFalse(c.PAD_TICKET.exists())
        c.run.assert_called_once_with(c.ADB,'-t','3','shell','am force-stop org.venuereader.pad',allow=True)

    def test_missing_apk(self):
        c.run.return_value=''
        with self.assertRaisesRegex(RuntimeError,'平板未安装'): c.pad_check('4')


    def starting(self):
        pad=c.PadSession('3')
        pad.request='pad old'
        c.update_request(pad.request)
        return pad

    def test_lock_wait_cancelled_at_next_poll(self):
        pad=self.starting()
        def sh(cmd,**kw):
            if cmd=='getprop ro.product.model': return 'Venue 8 7840'
            if cmd=='dumpsys window policy': return 'mShowingLockscreen=true'
            return ''
        pad.sh=sh
        def tick(delay):
            if delay==.7: c.update_request('pad-stop newer')
        with patch.object(c.time,'sleep',side_effect=tick) as sleep:
            with self.assertRaises(c.Superseded): pad.start()
        self.assertEqual([v.args[0] for v in sleep.call_args_list],[.6,.7])
        self.assertFalse(pad.started)

    def test_mode_and_generation(self):
        pad=self.starting()
        c.update_request('stop other')
        pad.check_request()
        c.update_request('pad-stop stop1')
        with self.assertRaises(c.Superseded): pad.check_request()
        c.update_request('pad new')
        with self.assertRaises(c.Superseded): pad.check_request()
        self.assertFalse(c.update_request(None,expected=pad.request))
        self.assertEqual(c.current_request(),'pad new')
        self.assertTrue(c.update_request(None,expected='pad new'))
        self.assertFalse(c.update_request(None,expected='pad new'))

    def test_before_forward(self):
        pad=self.starting()
        pad.prepare=Mock()
        def sh(cmd,**kw):
            if cmd.startswith('cat /proc'):
                c.update_request('pad-stop newer')
                return 'venuepad.'+pad.token
            return ''
        pad.sh=sh
        pad.adb=Mock()
        with self.assertRaises(c.Superseded): pad.start()
        pad.adb.assert_not_called()
        self.assertFalse(c.PAD_TICKET.exists())

    def test_cancel_wins_over_ready_and_cleanup_preserves_restart(self):
        pad=self.starting()
        pad.prepare=Mock()
        pad.sh=Mock(return_value='venuepad.'+pad.token)
        pad.adb=Mock(return_value='4567')
        def tick(delay):
            c.update_request('pad-stop newer')
            pad.flag.write_text('ready')
        with patch.object(c.time,'sleep',side_effect=tick) as sleep:
            with self.assertRaises(c.Superseded): pad.start()
        sleep.assert_called_once_with(.12)
        self.assertNotIn((c.PAD_READY,),[v.args for v in c.status.call_args_list])
        c.update_request('pad restart')
        pad.flag.write_text('lost')
        pad.stop()
        pad.adb.assert_called_with('forward','--remove','tcp:4567',allow=True)
        self.assertFalse(c.PAD_TICKET.exists())
        self.assertEqual(c.current_request(),'pad restart')


    def test_monitor_runs_latest_start_once(self):
        # A restart supersedes the stop while the prior start is unwinding.
        # Exercise the daemon loop and the real request file without USB.
        starts=[]
        rounds=iter([[True],[],[],[]])
        def poll(*args):
            try: return next(rounds),[],[]
            except StopIteration: raise SystemExit()
        def start(pad):
            starts.append(pad.request)
            if len(starts)==1:
                c.update_request('pad-stop first')
                try: pad.check_request()
                finally: c.update_request('pad second')
            pad.flag.write_text('ready')
        c.update_request('pad first')
        with patch.object(c,'track',return_value=Mock()), patch.object(c,'target',return_value='3'), \
             patch.object(c.select,'select',side_effect=poll), patch.object(c,'pad_check'), \
             patch.object(c.PadSession,'start',start):
            with self.assertRaises(SystemExit): c.monitor()
        self.assertEqual(starts,['pad first','pad second'])
        self.assertIsNone(c.current_request())
        self.assertFalse(list(c.BASE.glob('pad-*')))
        self.assertNotIn('已取消',str(c.status.call_args_list))

    def test_display_does_not_consume_pad_stop(self):
        session=c.Session('3')
        session.request='start old'
        c.update_request('pad-stop other')
        session.check_request()
        c.update_request('stop new')
        with self.assertRaises(c.Superseded): session.check_request()


if __name__ == '__main__': unittest.main()
