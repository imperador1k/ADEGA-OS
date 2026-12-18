import unittest
from unittest.mock import patch
from adega_ui import local

class Seat(unittest.TestCase):
    def test_inactive(self):
        with patch.object(local,'seat',return_value=False),patch.object(local.subprocess,'run') as run:
            self.assertFalse(local.execute('poweroff'))
            self.assertFalse(local.execute('radio-off'))
            run.assert_not_called()

    def test_limited(self):
        with patch.object(local,'seat',return_value=True),patch.object(local.subprocess,'run') as run:
            run.return_value.returncode=0
            self.assertTrue(local.execute('reboot'))
            self.assertEqual(run.call_args.args[0][-3:],['Reboot','b','false'])
            self.assertTrue(local.execute('radio-on'))
            self.assertEqual(run.call_args.args[0],[local.NM,'radio','wifi','on'])
            self.assertFalse(local.execute('maintenance'))
            with self.assertRaises(ValueError): local.execute('reboot ; x')
            with patch.object(local.system,'command',side_effect=['wifi','']):
                self.assertFalse(local.execute('forget ad4ad810-7723-40cf-9da2-d5243afa4557'))

    def test_wifi(self):
        mac='DE:AD:BE:EF:00:00'
        profile=local.properties(mac,'Casa','WPA2','only-test',True)
        self.assertEqual(profile['connection']['permissions'].unpack(),['user:adega-kiosk:'])
        self.assertEqual(profile['802-11-wireless-security']['key-mgmt'].unpack(),'wpa-psk')
        with self.assertRaises(ValueError): local.properties(mac,'Casa','WEP','',True)

    def test_policy_install(self):
        import runpy,tempfile,os
        from pathlib import Path
        m=runpy.run_path(str(Path(__file__).resolve().parents[1]/'scripts/rc8_policy.py'))
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            def run(op):m['manage'](op,root,os.getuid())
            for op in ('check','install','verify'):run(op)
            with self.assertRaises(SystemExit):run('install')
            path=root/m['RULE']
            path.write_bytes(b'changed')
            with self.assertRaises(SystemExit):run('rollback')
            path.unlink()
            run('install')
            run('rollback')
            run('check')

    def test_journal(self):
        import runpy
        from pathlib import Path
        render=runpy.run_path(str(Path(__file__).resolve().parents[1]/'scripts/rc8_report.py'))['render']
        safe=render('adega-kiosk-core','{"__REALTIME_TIMESTAMP":"123456789","PRIORITY":"3","MESSAGE":"private"}')
        self.assertIn('SYS-3',safe)
        self.assertNotIn('private',safe)
        self.assertIsNone(render('adega-discovery','not-json'))
