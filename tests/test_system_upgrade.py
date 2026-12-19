import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import runpy,tarfile,io

from scripts import system_experience as installer

BASE = 'c285a7391f8aa51127f7378af44771224b9cd328'


class Upgrade(unittest.TestCase):
    def test_rc7(self):
        self.roundtrip("805bb88533dc1de066f276e6e48fd91569b1d3b3")

    def test_system_base(self):
        self.roundtrip("02cd3fad5d30073515dfc05b25ac416c5b143732")

    def test_roundtrip(self):
        self.roundtrip(BASE)

    def roundtrip(self, revision):
        if not Path('.git').exists() or subprocess.call(
                ['git','cat-file','-e',revision], stderr=subprocess.DEVNULL):
            self.skipTest('Requer histórico da integração After Hours')
        with tempfile.TemporaryDirectory() as tmp:
            # Exercise the historical installer with its own immutable RC8 payload.
            tree=Path(tmp)/'source'
            archive=subprocess.check_output(['git','archive','5025de309f064bd26237dfbac3d4752b079d7f55','scripts','adega_ui','launcher.py','kiosk_remote.py'])
            with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
                tar.extractall(tree,filter='data')
            import types
            installer=types.SimpleNamespace(**runpy.run_path(str(tree/'scripts/system_experience.py')))
            root=Path(tmp)/'installed'
            root.mkdir()
            for name in installer.D['manifest']():
                if name=='adega_ui/local.py' or revision==BASE and name in installer.NEW:
                    continue
                path = root/name
                path.parent.mkdir(parents=True,exist_ok=True)
                installer.D['write'](path,subprocess.check_output(['git','show',revision+':'+name]))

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
            tamper('screen.py',['verify','rollback'])
            apply('rollback')
            apply('check')
