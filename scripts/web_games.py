#!/usr/bin/python -I
"""Install or restore only the web-game catalogue; leave all settings untouched."""
import argparse
import fcntl
import os
from pathlib import Path
import runpy
import tempfile

D = runpy.run_path(str(Path(__file__).resolve().with_name("deploy.py")))
KEY = "adega_ui/catalog.py"
BASE = {KEY: "dac2962db2d3e520c50c6d82ea730e502a4987058b63cb3d00abfdc76d17ed82"}
require, verify, protected = (D[k] for k in ("require", "verify", "protected"))

def replace(path, data):
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        stage = Path(tmp) / "catalog.py"
        D["write"](stage, data)
        os.replace(stage, path)

def apply(root, action, owner=0):
    backup = root / ".web-games-backup"
    target = {KEY: D["manifest"]()[KEY]}
    protected(root, True, owner)
    protected(root / "adega_ui", True, owner)
    if action in ("check", "install"):
        verify(root, BASE, owner)
        require(not os.path.lexists(backup), "Já existe uma cópia dos jogos web.")
        data = D["payload"](target)[KEY]
        if action == "check":
            return
        (backup / "adega_ui").mkdir(parents=True, mode=0o700)
        D["write"](backup / KEY, (root / KEY).read_bytes())
        verify(backup, BASE, owner)
        try:
            replace(root / KEY, data)
            verify(root, target, owner)
        except Exception:
            replace(root / KEY, (backup / KEY).read_bytes())
            raise
    else:
        verify(backup, BASE, owner)
        verify(root, target, owner)
        if action == "rollback":
            replace(root / KEY, (backup / KEY).read_bytes())
            verify(root, BASE, owner)
            backup.rename(root / (".web-games-restored-" + str(__import__("time").time_ns())))

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("check", "install", "verify", "rollback"))
    args = p.parse_args()
    require(os.geteuid() == 0, "Usar a conta de manutenção com sudo.")
    root = D["TARGET"]
    protected(root.parent, True)
    protected(root, True)
    fd = os.open(root, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action in ("install", "rollback"):
            D["offline"]()
        apply(root, args.action)
    finally:
        os.close(fd)
    print("ADEGA Web Games · OK")
