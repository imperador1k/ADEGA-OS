"""Offline PS2 catalogue. Paths never cross the Remote boundary."""

from contextlib import closing
import configparser
import json
import os
import re
import shutil
import sqlite3
import stat
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

APP = "net.pcsx2.PCSX2"
FLATPAK = "/usr/bin/flatpak"
FORMATS = {".iso", ".chd", ".cso"}
SERIAL = re.compile(r"\b[A-Z]{4}-\d{5}\b", re.I)
CARD = (
    "PlayStation 2",
    "A consultar…",
    "console",
    "#352119",
    "#693f28",
    "#e8c88c",
    None,
)


def regular(path):
    try:
        info = path.lstat()
        if stat.S_ISREG(info.st_mode) and os.access(path, os.R_OK):
            return info
    except OSError:
        pass


def metadata(path):
    if (info := regular(path)) and info.st_size <= 16384:
        try:
            data = json.loads(path.read_bytes())
            if isinstance(data, dict):
                return {
                    k: str(v)[:320]
                    for k, v in data.items()
                    if k
                    in ("title", "description", "genre", "year", "players", "serial")
                    and type(v) in (str, int)
                    and str(v).isprintable()
                }
        except (ValueError, OSError, RecursionError):
            pass
    return {}


@dataclass(frozen=True)
class Game:
    path: Path
    stamp: tuple
    title: str
    meta: dict
    cover: Path | None
    added: float
    cover_stamp: int = 0

    @property
    def key(self):
        return ":".join(map(str, self.stamp[:2]))


class Library:
    def __init__(self, root=None, config=None, state=None):
        self.root = Path(
            root or os.getenv("ADEGA_PS2_ROOT", "/srv/adega/games/ps2")
        ).resolve()
        self.games = self.root / "games"
        self.config = Path(
            config
            or os.getenv(
                "ADEGA_PS2_CONFIG", Path.home() / ".var/app" / APP / "config/PCSX2"
            )
        )
        self.db = Path(state or Path.home() / ".local/state/adega") / "ps2.sqlite"
        self.bios = [self.root / "bios", self.config / "bios"]
        ini = configparser.ConfigParser(interpolation=None, strict=False)
        try:
            ini.read(self.config / "inis/PCSX2.ini")
            folder = ini.get("Folders", "Bios", fallback="")
            if folder:
                self.bios.insert(0, self.config / folder)
        except (configparser.Error, UnicodeError):
            pass
        self.covers = [self.root / "covers", self.config / "covers"]
        self.observed = {}
        self.checked = set()

    def valid(self, path):
        if (
            path.parent != self.games
            or self.games.is_symlink()
            or path.name.startswith(".")
            or not path.name.isprintable()
            or path.suffix.lower() not in FORMATS
            or re.search(r"\.(part|partial|tmp|download)\.", path.name, re.I)
        ):
            return
        s = regular(path)
        if not s or s.st_size < 32768:
            return
        return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns

    def header(self, p, size):
        # Cheap rejection of truncated DVD imports. rsync publishes by atomic rename.
        try:
            with os.fdopen(
                os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
            ) as f:
                if p.suffix.lower() == ".iso":
                    f.seek(16 * 2048)
                    data = f.read(84)
                    sectors = int.from_bytes(data[80:84], "little")
                    return data[:6] == b"\x01CD001" and 16 < sectors <= size // 2048
                data = f.read(24)
                if p.suffix.lower() == ".cso":
                    return (
                        data[:4] == b"CISO" and int.from_bytes(data[8:16], "little") > 0
                    )
                return data[:8] == b"MComprHD" and int.from_bytes(
                    data[12:16], "big"
                ) in (3, 4, 5)
        except OSError:
            return False

    def scan(self, now=None):
        now = time.monotonic() if now is None else now
        found, current, settling = [], {}, False
        art = {}
        for folder in reversed(self.covers):
            try:
                for p in folder.iterdir():
                    if p.suffix.lower() in (".png", ".jpg", ".jpeg") and regular(p):
                        art[p.stem.casefold()] = p
            except OSError:
                continue
        if self.games.is_symlink():
            raise OSError()
        for p in self.games.iterdir():
            stamp = self.valid(p)
            if not stamp:
                continue
            since = current[stamp] = self.observed.get(stamp, now)
            if now - since < 2:
                settling = True
                continue
            identity = (stamp, p.suffix.lower())
            if identity not in self.checked:
                if not self.header(p, stamp[2]):
                    continue
                self.checked.add(identity)
            meta = metadata(p.with_suffix(".json"))
            title = meta.get("title") or p.stem
            match = SERIAL.search(meta.get("serial", "") + " " + p.stem)
            keys = [p.stem.casefold(), title.casefold()]
            if match:
                keys.append(match[0].lower())
            cover = next(
                (
                    art[k]
                    for d in self.covers
                    for k in keys
                    if k in art and art[k].parent == d
                ),
                None,
            )
            found.append(
                Game(
                    p,
                    stamp,
                    title,
                    meta,
                    cover,
                    p.stat().st_ctime,
                    cover.stat().st_mtime_ns if cover else 0,
                )
            )
        self.checked = {x for x in self.checked if x[0] in current}
        self.observed = current
        return sorted(found, key=lambda g: g.title.casefold()), settling

    def history(self, game=None, seconds=None):
        self.db.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with closing(sqlite3.connect(self.db, timeout=0.25)) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS games(id TEXT PRIMARY KEY, fav INTEGER DEFAULT 0, last INTEGER DEFAULT 0, seconds INTEGER DEFAULT 0)"
            )
            if game:
                db.execute("INSERT OR IGNORE INTO games(id) VALUES (?)", (game.key,))
                if seconds is None:
                    db.execute("UPDATE games SET fav=1-fav WHERE id=?", (game.key,))
                else:
                    db.execute(
                        "UPDATE games SET last=?, seconds=seconds+? WHERE id=?",
                        (int(time.time()), seconds, game.key),
                    )
            return {k: (f, t, s) for k, f, t, s in db.execute("SELECT * FROM games")}

    def installed(self):
        return bool(
            Path(FLATPAK).exists()
            and subprocess.run(
                [FLATPAK, "info", APP], capture_output=True, timeout=5
            ).returncode
            == 0
        )

    def argv(self, game):
        args = [FLATPAK, "run"]
        if game is None:
            return args + [APP, "-fullscreen", "-bigpicture"]
        if (
            self.valid(game.path) != game.stamp
            or game.path.resolve() != game.path
            or not self.header(game.path, game.stamp[2])
        ):
            raise ValueError("O ficheiro mudou. Atualiza a biblioteca.")
        if not any(
            regular(p)
            and p.suffix.lower() not in (".mec", ".nvm")
            and p.stat().st_size >= 1024 * 1024
            for d in self.bios
            if d.is_dir() and os.access(d, os.R_OK | os.X_OK)
            for p in d.iterdir()
        ):
            raise ValueError("BIOS não encontrada. Confirma a pasta no PCSX2.")
        if shutil.disk_usage(self.db.parent).free < 32 * 1024**2:
            raise ValueError("Espaço insuficiente para gravações.")
        if ":" in str(game.path):
            raise ValueError("O nome do ficheiro contém dois pontos.")
        return args + [
            f"--filesystem={game.path}:ro",
            APP,
            "-batch",
            "-fullscreen",
            "--",
            str(game.path),
        ]

    def prepare(self, game):
        if not self.installed():
            raise ValueError("PCSX2 indisponível nesta sessão.")
        running = subprocess.check_output(
            [FLATPAK, "ps", "--columns=application"], text=True, timeout=4
        )
        if APP in running.split():
            raise ValueError("O PCSX2 já está aberto.")
        return self.argv(game)
