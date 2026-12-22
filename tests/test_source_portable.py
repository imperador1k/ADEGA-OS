"""Simulate a signing workstation without Linux-only modules."""
from pathlib import Path
import subprocess
import sys
import unittest


class PortableCheck(unittest.TestCase):
    def test_source_without_unix(self):
        script = Path(__file__).resolve().parents[1] / 'scripts/deploy.py'
        probe = """
import runpy, sys
sys.modules['fcntl'] = sys.modules['pwd'] = None
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name='__main__')
"""
        result = subprocess.run([sys.executable, '-I', '-B', '-c', probe, str(script), 'source'],
                                check=True, capture_output=True)
        self.assertIn(b'ficheiros validados', result.stdout)
