"""No physical displays or power settings are modified by these tests."""
import unittest
from unittest.mock import patch
from pathlib import Path

with patch.object(Path, 'read_text', return_value='test-device'):
    import controller


class LayoutTest(unittest.TestCase):
    def setUp(self):
        for key in ('status', 'log', 'display'):
            fake=patch.object(controller,key)
            setattr(self,key,fake.start())
            self.addCleanup(fake.stop)
        self.layout=controller.Layout(['1440','900'])

    def update(self,state,t=0):
        return self.layout.update(tuple(state.split()),t)

    def test_clamshell_and_return(self):
        self.update('open pair internal')
        self.display.assert_called_once_with('1440','900')
        self.display.reset_mock()
        self.assertTrue(self.update('closed missing other',1))
        self.assertTrue(self.update('closed solo tablet',10))
        self.assertTrue(self.update('closed solo tablet',200))
        self.display.assert_not_called()
        self.assertIn('平板为主屏', self.layout.message)
        self.update('open solo tablet',202)
        self.update('open pair tablet',204)
        self.update('open pair internal',206)
        self.display.assert_called_once_with('1440','900')
        self.assertIn('扩展副屏',self.layout.message)

    def test_closed_pair_switches_once(self):
        self.update('closed pair internal')
        for t in range(1,30):
            self.assertTrue(self.update('closed pair tablet',t))
        self.display.assert_called_once()

    def test_missing_deadline_and_reset(self):
        self.assertTrue(self.update('open missing internal',0))
        self.assertTrue(self.update('closed solo tablet',14))
        self.assertTrue(self.update('open missing internal',50))
        self.assertFalse(self.update('open missing internal',65))

    def test_other_screens_untouched(self):
        self.update('open multi other')
        self.update('closed multi other')
        self.display.assert_not_called()

    def test_start_closed_no_known_resolution(self):
        self.layout=controller.Layout(['auto'])
        self.update('closed solo tablet')
        self.display.assert_not_called()
        self.update('open pair tablet')
        self.display.assert_called_once_with('auto')

if __name__=='__main__':
    unittest.main()
