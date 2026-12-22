"""Ensaio isolado de atualização RC9.1. Nunca toca na instalação ou nas chaves reais."""

import sys
import subprocess
import tempfile
import time
from pathlib import Path

osroot = Path(__file__).resolve().parents[1]
app = osroot.parent / "Adega"
site = osroot.parent / "Adega-Website"
sys.path.insert(0, str(app))
from update import bundle, sign, transaction


class Lab:
    def safe(self):
        pass

    def in_use(self):
        return set()

    def activate(self, parts):
        pass

    def validate(self, path):
        for f in (path / "tv").rglob("*.py"):
            compile(f.read_bytes(), str(f), "exec")


def main(tmp):
    old = site / "public/updates/beta"
    pointer = (old / "manifest.json").read_bytes()
    pub = site / "release-public.pem"
    if (
        bundle.sha(pub.read_bytes())
        != "3e7daee0d54f5b5b3cfc0a45608112023d62f00615139a44daa5ddfa1ab1fcec"
    ):
        raise ValueError("Chave inesperada")
    initial = bundle.authenticate(pointer, pub, "beta")
    base = tmp / "previous"
    bundle.unpack(old / (initial["sha256"] + ".zip"), initial, base)
    runtime = tmp / "runtime"
    runtime.mkdir()
    store = transaction.Store(runtime)
    store.seed(
        [(k, (base / k).read_bytes()) for k in initial["files"]], initial["version"]
    )
    key = tmp / "lab"
    public = tmp / "lab.pub"
    subprocess.run(
        ["openssl", "genpkey", "-algorithm", "ED25519", "-out", key], check=True
    )
    subprocess.run(
        ["openssl", "pkey", "-in", key, "-pubout", "-out", public], check=True
    )
    now = int(time.time())
    commits = {
        k: subprocess.check_output(
            ["git", "-C", p, "rev-parse", "HEAD"], text=True
        ).strip()
        for k, p in [("Adega", app), ("ADEGA-OS", osroot), ("Adega-Website", site)]
    }
    m = bundle.package(
        bundle.sources(app, osroot),
        tmp / "stage",
        ["os"],
        version="1.0-lab",
        channel="stable",
        sequence=initial["sequence"] + 1,
        notes="Ensaio local",
        commits=commits,
        created=now,
        expires=now + 300,
    )
    envelope = sign.sign(
        tmp / "stage", key, public, bundle.sha(bundle.encode(m)), tmp / "out", "stable"
    )
    hooks = Lab()
    store.apply(envelope, public, tmp / "out/stable" / (m["sha256"] + ".zip"), hooks)
    if not (runtime / "current/tv/adega_ui/console.py").is_file():
        raise RuntimeError("Instalação")
    store.rollback(hooks)
    if transaction.index((runtime / "current").resolve()) != initial["files"]:
        raise RuntimeError("Reversão")
    print(initial["version"], len(m["files"]), m["sha256"], "OK")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        main(Path(temp))
