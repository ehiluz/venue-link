"""No actual sleep or USB operations in this suite."""
import tempfile, unittest
from pathlib import Path
from unittest.mock import patch, Mock
with patch.object(Path,'read_text',return_value='fixture'):
    import controller as c

class SleepTests(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.pref=Path(root.name)/'disconnect-sleep'
        self.policy=c.DisconnectSleep()
        self.solo=self.policy.SOLO
        for name,value in dict(BASE=Path(root.name),log=Mock(),run=Mock(return_value='OK'),
                current_request=Mock(return_value=None),usb_present=Mock(return_value=False),
                screen_state=Mock(return_value=self.solo)).items():
            p=patch.object(c,name,value)
            p.start()
            self.addCleanup(p.stop)

    def test_ten_seconds_once(self):
        self.policy.begin(self.solo,20)
        for now in (20.25,21,29.999): self.policy.tick(now)
        c.run.assert_not_called()
        self.policy.tick(30)
        self.policy.tick(31)
        c.run.assert_called_once_with('/usr/bin/pmset','sleepnow',timeout=5)

    def test_only_solo_closed_start(self):
        for info in ('closed pair tablet','open solo tablet','closed multi tablet',
                     'closed missing other','unknown solo tablet','closed solo other'):
            self.policy.begin(tuple(info.split()),0)
            self.policy.tick(10)
        c.run.assert_not_called()

    def test_cancel_if_open_or_other_display_even_temporarily(self):
        for info in ('open pair internal','closed multi tablet','unknown missing other'):
            self.policy.begin(self.solo,0)
            c.screen_state.return_value=tuple(info.split())
            self.policy.tick(4)
            c.screen_state.return_value=self.solo
            self.policy.tick(10)
        c.run.assert_not_called()

    def test_replug_before_adb_or_adb_only_loss(self):
        self.policy.begin(self.solo,0)
        c.usb_present.return_value=True
        self.policy.tick(1)
        c.usb_present.return_value=False
        self.policy.tick(10)
        c.run.assert_not_called()

    def test_last_instant_replug(self):
        self.policy.begin(self.solo,0)
        c.usb_present.side_effect=[False,True]
        self.policy.tick(10)
        c.run.assert_not_called()

    def test_disable_before_or_during(self):
        for value in ('0','bad',''):
            self.pref.write_text(value)
            self.policy.begin(self.solo,0)
            self.pref.write_text('1')
            self.policy.tick(10)
            self.policy.begin(self.solo,0)
            self.pref.write_text(value)
            self.policy.tick(10)
        c.run.assert_not_called()

    def test_errors_cancel_and_no_late_replay(self):
        self.policy.begin(self.solo,0)
        c.usb_present.side_effect=RuntimeError('no registry')
        self.policy.tick(1)
        c.usb_present.side_effect=None
        self.policy.tick(10)
        self.policy.begin(self.solo,0)
        self.policy.tick(20)
        self.policy.begin(self.solo,0)
        self.policy.cancel('wake')
        self.policy.tick(10)
        c.run.assert_not_called()

    def test_failed_request_never_retried(self):
        self.policy.begin(self.solo,0)
        c.run.side_effect=RuntimeError('failed')
        self.policy.tick(10)
        self.policy.tick(11)
        c.run.assert_called_once()

    def test_no_detach_no_sleep(self):
        for t in (0,10,900): self.policy.tick(t)
        c.run.assert_not_called()
        c.usb_present.assert_not_called()
