import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
with patch.object(Path,'read_text',return_value='fixture'):
    import controller as c
import relay
from test_relay import control

class SettingsTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        for name, value in [('BASE',self.root),('CMD',self.root/'request'),('log',Mock()),('display',Mock(return_value=True))]:
            p=patch.object(c,name,value)
            p.start()
            self.addCleanup(p.stop)
        self.options=dict(profile='balanced',side='left',offset=73,refine=True)

    def test_reject_invalid_and_damaged(self):
        for extra in [dict(profile='other'),dict(side='wrong'),dict(offset=True),dict(offset=99999),
                      dict(refine=1),dict(side=[]),dict(extra='?')]:
            with self.assertRaises(ValueError): c.apply_options(None,{**self.options,**extra})
        (self.root/'display.json').write_text('{')
        self.assertEqual(c.preferences(),c.DEFAULTS)

    def test_offline_and_pad_only_save(self):
        for active in (None,c.PadSession('7')):
            with patch.object(c,'screen_state') as probe:
                self.assertIn('下次',c.apply_options(active,self.options))
                self.assertEqual(c.preferences(),self.options)
                probe.assert_not_called()
                c.display.assert_not_called()

    def test_geometry_round_trip(self):
        for side,x,y in [('left',-1120,173),('right',1440,173),('above',233,-700),('below',233,900)]:
            g=(1440,900,1120,700,x,y,2)
            self.assertEqual(c.remembered(g),(side,73))
            self.assertTrue(c.matches(g,dict(self.options,side=side)))
            self.assertFalse(c.matches(g,dict(self.options,side=side,offset=0)))
        with self.assertRaises(ValueError): c.remembered(None)
        with self.assertRaises(ValueError): c.remembered((1440,900,1120,700,30,30,2))
        self.assertTrue(c.matches((1440,900,1120,700,-1120,836,2),dict(self.options,offset=8192)))

    def test_guarded_apply(self):
        session=Mock()
        for state in ['closed solo tablet','open multi other','unknown missing other','open solo tablet']:
            with patch.object(c,'screen_state',return_value=tuple(state.split())):
                with self.assertRaises(RuntimeError): c.apply_options(session,self.options)
        session.relay.configure.assert_not_called()
        self.assertEqual(c.preferences(),c.DEFAULTS)

    def test_apply_and_rollback(self):
        session=Mock()
        session.layout=c.Layout(['auto'])
        g=(1440,900,1120,700,-1120,173,2)
        with patch.object(c,'screen_state',return_value=('open','pair','internal')),patch.object(c.time,'sleep'),patch.object(c,'geometry',return_value=g):
            self.assertIn('已应用',c.apply_options(session,self.options))
            self.assertEqual(c.preferences(),self.options)
            c.update_request('stop newer')
            with self.assertRaises(c.Superseded): c.apply_options(session,c.DEFAULTS)
            session.relay.configure.assert_called_with('balanced',True)
            self.assertEqual(session.layout.placement,['left','73'])
            self.assertEqual(c.preferences(),self.options)

    def test_panel_negotiation(self):
        args=dict(type='hello',pv=3,pixelsWide=2560,pixelsHigh=1600,cursorPort=9001,
                  panel=dict(pixelsWide=2560,pixelsHigh=1600,scale=2),
                  videoCaps=[dict(codec='h264',maxWidth=1864,maxHeight=1166)])
        frame=control(**args)
        for profile,dims in relay.DESKTOPS.items():
            obj=relay.metadata(relay.receiver(frame,45678,profile))
            self.assertEqual(obj['cursorPort'],45678)
            self.assertEqual((obj['maxEncodeWide'],obj['maxEncodeHigh']),relay.SIZE)
            if profile=='clear':
                self.assertEqual(obj['panel'],args['panel'])
            else:
                self.assertEqual((obj['panel']['pointsWide'],obj['panel']['pointsHigh']),dims)
        self.assertEqual(relay.metadata(frame),args)
        other=control(**dict(args,pv=4))
        self.assertEqual(relay.receiver(other,45678,'balanced'),other)

    def test_late_capture_postpones_refresh(self):
        timer=relay.Refinement()
        for i in range(20): timer.frame(i*.02)
        timer.frame(1.43)
        self.assertFalse(timer.due(1.55))
        self.assertTrue(timer.due(2.56))
        self.assertFalse(timer.due(4))

    def test_refine_once_and_cooldown(self):
        timer=relay.Refinement()
        def motion(t):
            for i in range(24): timer.frame(t+i*.02)
        self.assertFalse(timer.due(0))
        motion(0)
        self.assertFalse(timer.due(1))
        self.assertTrue(timer.due(2))
        self.assertFalse(timer.due(3))
        motion(3)
        self.assertFalse(timer.due(5))
        timer.frame(10)
        self.assertFalse(timer.due(12))
        motion(15)
        self.assertTrue(timer.due(17))
        self.assertEqual(json.loads(relay.KEYFRAME[4:]),{'type':'kf'})
        self.assertEqual(int.from_bytes(relay.KEYFRAME[:4],'big'),len(relay.KEYFRAME)-4)
