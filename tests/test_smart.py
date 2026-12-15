"""Pure tests for Smart Experience; no audio, network or display effects."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from adega_ui import smart_controls as s, display_trial as d

class Smart(unittest.TestCase):
    def test_nmcli_escaping(self):
        self.assertEqual(s.fields(r'*:AA\:BB\:CC\:DD\:EE\:FF:85:WPA2:Casa\:Sala'),
                         ['*','AA:BB:CC:DD:EE:FF','85','WPA2','Casa:Sala'])
    def test_volume_bounds(self):
        with patch.object(s.system,'change_sound') as command:
            for value in (0,34,100):
                s.change_audio('volume',value)
                command.assert_called_with('volume '+str(value))
            for value in (-1,101,True,'50'):
                with self.assertRaises(ValueError):
                    s.change_audio('volume',value)
    def test_appearance(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,XDG_CONFIG_HOME=tmp):
            s.save_appearance({'scene':'cinema','ambient':5,'reduced':True})
            self.assertEqual(s.load_appearance(),{'scene':'cinema','ambient':5,'reduced':True})
            s.save_appearance({'scene':'../../etc','ambient':-1,'reduced':'yes'})
            self.assertEqual(s.load_appearance(),{'scene':'sala','ambient':0,'reduced':False})
    def test_modes(self):
        sample='HDMI-1 connected primary 1920x1080+0+0 (normal)\n   1920x1080 60.00*+ 50.00\n   1280x720 60.00\nDP-1 disconnected\n'
        parsed=d.parse(sample)
        self.assertEqual(d.select_mode(parsed,'HDMI-1','1280x720','60.00'),('1920x1080','60.00'))
        with self.assertRaises(ValueError):
            d.select_mode(parsed,'HDMI-1','9999x9999','60.00')
        parsed['DP-1']={'active':True}
        with self.assertRaises(ValueError):
            d.select_mode(parsed,'HDMI-1','1280x720','60.00')
    def test_rollback_on_timeout(self):
        screen={'HDMI-1':{'active':True,'current':('1920x1080','60.00'),
                         'modes':[('1920x1080','60.00'),('1280x720','60.00')]}}
        after={'HDMI-1':{'current':('1280x720','60.00')}}
        with patch.object(d.os,'geteuid',return_value=1001), patch.object(d,'query',side_effect=[screen,after]), patch.object(d,'set_mode') as change, patch.object(d.select,'select',return_value=([],[],[])):
            self.assertEqual(d.trial('HDMI-1','1280x720','60.00'),2)
            change.assert_any_call('HDMI-1','1920x1080','60.00')

if __name__ == '__main__':
    unittest.main()
