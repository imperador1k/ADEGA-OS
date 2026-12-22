import os
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from adega_ui.ps2 import Library, APP


class LibraryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.lib = Library(root, root / "config", root / "state")
        for d in ("games", "covers", "bios"):
            (root / d).mkdir()
        (root / "bios/test.bin").write_bytes(bytes(1024**2))
        self.game = root / "games/Noite $(id) SLES-12345.ISO"
        self.game.write_bytes(
            bytes(32768) + b"\x01CD001" + bytes(74) + bytes([24]) + bytes(32000)
        )

    def test_import(self):
        lib = self.lib
        for f in (".hidden.iso", "a.iso.part", "x.part.iso", "other.exe"):
            (lib.games / f).write_bytes(
                bytes(32768) + b"\x01CD001" + bytes(74) + bytes([24]) + bytes(32000)
            )
        (lib.games / "bad.iso").symlink_to(self.game)
        self.assertEqual(lib.scan(0), ([], True))
        self.game.write_bytes(
            bytes(32768) + b"\x01CD001" + bytes(74) + bytes([24]) + bytes(34000)
        )
        self.assertEqual(lib.scan(2), ([], True))
        g = lib.scan(5)[0][0]
        self.assertEqual(lib.scan(6), ([g], False))
        lib.history(g)
        lib.history(g, 90)
        moved = self.game.rename(lib.games / "Renamed.iso")
        renamed = lib.scan(7)[0][0]
        self.assertEqual(lib.history()[renamed.key][::2], (1, 90))
        with self.assertRaises(ValueError):
            lib.argv(g)
        moved.unlink()
        self.assertEqual(lib.scan(9), ([], False))

    def test_headers(self):
        for title, header in [
            ("A.CHD", b"MComprHD" + bytes(7) + b"\x05"),
            ("B.cso", b"CISO" + bytes(4) + b"\x01"),
            ("empty.iso", b""),
            ("wrong.chd", b"CISO"),
        ]:
            (self.lib.games / title).write_bytes(header + bytes(64000))
        self.lib.scan(0)
        self.assertEqual(
            [x.path.name for x in self.lib.scan(3)[0]],
            ["A.CHD", "B.cso", self.game.name],
        )

    def test_safe_launch(self):
        lib = self.lib
        lib.history()
        (lib.root / "covers/sles-12345.png").touch()
        lib.scan(0)
        g = lib.scan(3)[0][0]
        self.assertIsNotNone(g.cover)
        self.assertEqual(
            lib.argv(g)[-5:], [APP, "-batch", "-fullscreen", "--", str(self.game)]
        )
        with patch.object(lib, "installed", return_value=True), patch(
            "subprocess.check_output", return_value=APP
        ):
            with self.assertRaisesRegex(ValueError, "já está"):
                lib.prepare(g)
        (lib.root / "bios/test.bin").unlink()
        with self.assertRaisesRegex(ValueError, "BIOS"):
            lib.argv(g)
        self.game.unlink()
        self.game.symlink_to("/etc/passwd")
        with self.assertRaises(ValueError):
            lib.argv(g)


@unittest.skipUnless(os.getenv("ADEGA_TEST_XVFB"), "GTK isolado")
class Controls(unittest.TestCase):
    def test_edges(self):
        from adega_ui.ps2_pad import Pad

        events = []
        a, b = Pad(events.append), Pad(events.append)
        a.event(1, 8, 1)
        b.event(1, 9, 1)
        self.assertFalse(a.timer or b.timer)
        a.event(1, 9, 1)
        self.assertTrue(a.timer)
        a.event(1, 8, 0)
        self.assertFalse(a.timer)
        for _ in range(2):
            a.event(1, 2, 1)
            a.event(2, 0, -30000)
        self.assertEqual(events, ["play", "left"])
