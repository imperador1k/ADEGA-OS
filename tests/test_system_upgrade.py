import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from scripts import system_experience as installer

BASE = 'c285a7391f8aa51127f7378af44771224b9cd328'


class Upgrade(unittest.TestCase):
    def test_roundtrip(self):
        if not Path('.git').exists() or subprocess.call(
                ['git','cat-file','-e',BASE], stderr=subprocess.DEVNULL):
            self.skipTest('Requer histórico da integração After Hours')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in installer.D['manifest']():
                if name in installer.NEW:
                    continue
                path = root/name
                path.parent.mkdir(parents=True,exist_ok=True)
                installer.D['write'](path,subprocess.check_output(['git','show',BASE+':'+name]))

            def apply(action):
                installer.apply(root,action,os.getuid())

            def tamper(name, actions):
                path = root/'adega_ui'/name
                original = path.read_bytes()
                path.write_bytes(b'changed')
                for action in actions:
                    with self.assertRaises(ValueError):
                        apply(action)
                    self.assertEqual(path.read_bytes(),b'changed')
                path.write_bytes(original)

            tamper('afterhours.py',['check','install'])
            for action in ('check','install','verify'):
                apply(action)
            tamper('approval.py',['verify','rollback'])
            apply('rollback')
            apply('check')
