"""Filesystem rehearsal in a private temporary directory, never in /opt."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import deploy


class Deployment(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.uid = os.getuid()
        self.files = deploy.manifest()
        self.source = deploy.payload(self.files)
        self.old = {k: ('# original ' + k).encode() for k in deploy.ORIGINAL}
        for key, data in self.old.items():
            (self.root / key).write_bytes(data)
            (self.root / key).chmod(0o755)
        self.other = self.root / 'not-an-adega-file'
        self.other.write_text('keep')
        mock = patch.object(deploy, 'ORIGINAL', {k: deploy.digest(v) for k, v in self.old.items()})
        mock.start()
        self.addCleanup(mock.stop)

    def install(self):
        deploy.install(self.root, self.files, self.source, self.uid)

    def original(self):
        for key in self.old:
            self.assertEqual((self.root / key).read_bytes(), self.old[key])
            self.assertEqual((self.root / key).stat().st_mode & 0o777, 0o755)
        self.assertEqual(self.other.read_text(), 'keep')
        self.assertFalse((self.root / 'adega_ui').exists())

    def test_roundtrip(self):
        self.install()
        deploy.verify(self.root, self.files, self.uid)
        with self.assertRaises(ValueError):
            self.install()
        deploy.restore(self.root, self.files, self.uid)
        self.original()

    def test_no_overwriting_local_changes(self):
        (self.root / 'launcher.py').write_text('# another version')
        with self.assertRaises(ValueError):
            self.install()
        self.assertFalse((self.root / deploy.BACKUP).exists())

    def test_no_overwriting_extra_files(self):
        self.install()
        extra = self.root / 'adega_ui' / 'custom'
        extra.write_text('untouched')
        with self.assertRaises(ValueError):
            deploy.restore(self.root, self.files, self.uid)
        self.assertEqual(extra.read_text(), 'untouched')

    def test_reject_writable_or_symlink(self):
        (self.root / 'launcher.py').chmod(0o775)
        with self.assertRaises(ValueError):
            self.install()
        (self.root / 'launcher.py').chmod(0o755)
        (self.root / 'adega_ui').symlink_to(self.root)
        with self.assertRaises(ValueError):
            self.install()

    def test_interrupted_install(self):
        replace = os.replace
        sequence = []
        def fail_second(src, dest):
            sequence.append(dest)
            if len(sequence) == 2:
                raise OSError('simulated')
            replace(src, dest)
        with patch.object(os, 'replace', fail_second), self.assertRaises(OSError):
            self.install()
        self.original()

class AfterHoursRollout(unittest.TestCase):
    def test_guard_and_rollback(self):
        from scripts import after_hours as ah
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'adega_ui').mkdir()
            (root/'adega_ui/catalog.py').write_bytes(Path('adega_ui/catalog.py').read_bytes())
            for name in ('system.py','widgets.py','picker.py','web_connect.py'):
                (root/'adega_ui'/name).write_bytes((Path('adega_ui')/name).read_bytes())
            with patch.object(ah,'BASE',{k:ah.D['digest'](b'old') for k in ah.BASE}):
                for k in ah.BASE:
                    (root/k).write_bytes(b'old')
                for action in ('check','install','verify'):
                    ah.apply(root,action,os.getuid())
                path=root/ah.NEW[0]
                expected=path.read_bytes()
                path.write_bytes(b'changed')
                with self.assertRaises(ValueError):
                    ah.apply(root,'rollback',os.getuid())
                path.write_bytes(expected)
                ah.apply(root,'rollback',os.getuid())
                self.assertFalse(path.exists())
                self.assertTrue(all((root/k).read_bytes()==b'old' for k in ah.BASE))
