"""Incremental TV installation rehearsal. No live session or privileged paths."""
import os
from pathlib import Path
import tempfile
import unittest

from scripts import after_hours as ah


class Incremental(unittest.TestCase):
    def test_require_ios_and_protect_changes(self):
        files = ah.D['manifest']()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'adega_ui').mkdir()
            def apply(action):
                ah.apply(root, action, os.getuid())
            base = {key: key.encode() for key in ah.BASE}
            from unittest.mock import patch
            with patch.object(ah, 'BASE', {k: ah.D['digest'](v) for k,v in base.items()}):
                for key, data in base.items():
                    ah.D['write'](root/key, data)
                for name in ('catalog.py', 'system.py', 'widgets.py', 'picker.py', 'web_connect.py'):
                    key = 'adega_ui/'+name
                    if name == 'web_connect.py':
                        with self.assertRaises((ValueError, FileNotFoundError)):
                            apply('check')
                    ah.D['write'](root/key, ah.D['payload']({key:files[key]})[key])
                apply('check')
                apply('install')
                apply('verify')
                path = root/ah.NEW[0]
                data = path.read_bytes()
                path.write_bytes(b'local')
                for action in ('verify','rollback'):
                    with self.assertRaises(ValueError):
                        apply(action)
                path.write_bytes(data)
                apply('rollback')
                self.assertFalse(path.exists())
                for key, data in base.items():
                    self.assertEqual((root/key).read_bytes(),data)
