#!/usr/bin/python3 -I
"""Install only the reviewed GTK delta. No services, user data or policies."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
from xml.etree import ElementTree

SOURCE = Path(__file__).resolve().parents[1]
TARGET = Path('/opt/adega-kiosk-pilot')
BACKUP = '.adega-cinematic-rollback'
ORIGINAL = {
    'launcher.py': '728a82e5159691d4e482c3dcd815828630fbafcbe2d95c464d149dbda5dd42c4',
    'kiosk_remote.py': '2d75b2e24a154a327fdf08857c866056197efa13c007de6ba0762e6b5ef0d5b5',
}
REQUIRED = ('session.py', 'app_windows.py', 'backend/core_v2/kiosk_bridge.py',
            'backend/core_v2/linux_adapter.py', 'backend/core_v2/identity.py',
            'backend/core_v2/remote.py', 'firefox-restricted/firefox')


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def protected(path, directory=False, owner=0):
    info = path.lstat()
    correct = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
    require(correct and info.st_uid == owner and not info.st_mode & 0o7022,
            f'Tipo, permissões ou proprietário inesperados em {path}')
    return info


def manifest():
    files = json.loads((SOURCE / 'scripts/release.json').read_text())
    require(all(key in files for key in (*ORIGINAL, 'adega_ui/theme.css', 'adega_ui/__init__.py')),
            'Manifesto incompleto')
    for key in files:
        path = Path(key)
        require(not path.is_absolute() and '..' not in path.parts and
                (key in ORIGINAL or key.startswith('adega_ui/')), f'Ficheiro fora do âmbito: {key}')
    return files


def payload(files):
    result = {}
    for key, checksum in files.items():
        path = SOURCE / key
        require(path.resolve() == path and path.is_file(), f'Recurso inválido: {key}')
        data = path.read_bytes()
        require(data and digest(data) == checksum, f'Versão inesperada: {key}')
        if key.endswith('.py'):
            compile(data, key, 'exec')
        elif key.endswith('.svg'):
            ElementTree.fromstring(data)
        elif key.endswith('.jpg'):
            require(data.startswith(b'\xff\xd8') and data.endswith(b'\xff\xd9'), key)
        elif key.endswith('.ttf'):
            require(data.startswith(b'\0\1\0\0'), key)
        result[key] = data
    return result


def verify(root, files, owner=0):
    protected(root, True, owner)
    for key, checksum in files.items():
        path = root / key
        for parent in path.relative_to(root).parents:
            if parent != Path('.'):
                protected(root / parent, True, owner)
        protected(path, False, owner)
        require(digest(path.read_bytes()) == checksum, f'Conteúdo diferente do previsto: {path}')


def write(path, data, original=None):
    with path.open('xb') as fp:
        fp.write(data)
        if original:
            if os.geteuid() == 0:
                os.fchown(fp.fileno(), original.st_uid, original.st_gid)
            mode = stat.S_IMODE(original.st_mode)
        else:
            mode = 0o644
        os.fchmod(fp.fileno(), mode)
        fp.flush()
        os.fsync(fp.fileno())


def restore(root, files, owner=0):
    backup = root / BACKUP
    verify(backup, ORIGINAL, owner)
    protected(root, True, owner)
    ui = root / 'adega_ui'
    for key in ORIGINAL:
        protected(root / key, False, owner)
        require(digest((root / key).read_bytes()) in (ORIGINAL[key], files[key]),
                f'Alteração posterior em {key}. Rever antes de reverter.')
    if os.path.lexists(ui):
        verify(root, {k: v for k, v in files.items() if k not in ORIGINAL}, owner)
        expected = {root / k for k in files if k not in ORIGINAL}
        for path in ui.rglob('*'):
            require(not path.is_symlink() and (path in expected or
                    (path.is_dir() and any(path in item.parents for item in expected))),
                    f'Ficheiro alheio encontrado: {path}')
    with tempfile.TemporaryDirectory(dir=root) as temp:
        stage = Path(temp)
        for key in ORIGINAL:
            source = backup / key
            write(stage / key, source.read_bytes(), source.stat())
            os.replace(stage / key, root / key)
        verify(root, ORIGINAL, owner)
        if ui.exists():
            os.rename(ui, stage / 'adega_ui')
        os.rename(backup, stage / 'restored')


def check_base(root, owner=0):
    verify(root, ORIGINAL, owner)
    for child in ('adega_ui', BACKUP):
        require(not os.path.lexists(root / child), f'Já existe {child}. Verificar antes de instalar.')


def install(root, files, data, owner=0):
    check_base(root, owner)
    with tempfile.TemporaryDirectory(dir=root) as temp:
        stage = Path(temp)
        backup = stage / BACKUP
        backup.mkdir(mode=0o700)
        for key, content in data.items():
            dest = stage / key
            dest.parent.mkdir(parents=True, exist_ok=True)
            original = None
            if key in ORIGINAL:
                original = protected(root / key, False, owner)
                write(backup / key, (root / key).read_bytes(), original)
            write(dest, content, original)
        for folder in (stage / 'adega_ui', *(stage / 'adega_ui').rglob('*')):
            if folder.is_dir():
                folder.chmod(0o755)
        verify(stage, files, owner)
        verify(backup, ORIGINAL, owner)
        os.rename(backup, root / BACKUP)
        try:
            os.rename(stage / 'adega_ui', root / 'adega_ui')
            for key in ('kiosk_remote.py', 'launcher.py'):
                os.replace(stage / key, root / key)
            verify(root, files, owner)
        except BaseException:
            restore(root, files, owner)
            raise


def prerequisites():
    for key in REQUIRED:
        path = TARGET / key
        require(path.is_file() and path.resolve().is_relative_to(TARGET), f'Em falta ou externo: {path}')
        if key.endswith('.py'):
            compile(path.read_bytes(), key, 'exec')
    require(os.access(TARGET / REQUIRED[-1], os.X_OK), 'Firefox restrito sem permissão de execução')
    for name in ('wmctrl', 'xfwm4', 'xdotool', 'pactl', 'xfconf-query'):
        require(shutil.which(name, path='/usr/bin:/bin'), f'Dependência em falta: {name}')
    subprocess.run(['/usr/bin/python', '-I', '-B', '-c',
                    'import gi, sys; gi.require_version("Gtk","3.0"); '
                    'from gi.repository import Gtk, GdkPixbuf; '
                    'formats = {f.get_name() for f in GdkPixbuf.Pixbuf.get_formats()}; '
                    'sys.exit(0 if {"svg", "jpeg"} <= formats else 1)'], check=True, timeout=15)


def offline():
    import pwd
    uid = pwd.getpwnam('adega-kiosk').pw_uid
    require(uid != 0, 'Conta kiosk inválida')
    for process in Path('/proc').glob('[0-9]*'):
        try:
            require(process.stat().st_uid != uid, 'Termina primeiro a sessão adega-kiosk.')
        except FileNotFoundError:
            continue


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('source', 'check', 'install', 'verify', 'rollback'))
    action = parser.parse_args().action
    files = manifest()
    if action == 'source':
        print(f'{len(payload(files))} ficheiros validados.')
        return
    require(sys.platform == "linux", "No Windows apenas é possível validar com source.")
    import fcntl
    protected(TARGET.parent, True)
    protected(TARGET, True)
    fd = os.open(TARGET, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if action in ('install', 'rollback'):
            require(os.geteuid() == 0, 'A alteração requer o administrador do sistema.')
            offline()
        if action == 'rollback':
            restore(TARGET, files)
        elif action == 'verify':
            verify(TARGET, files)
            verify(TARGET / BACKUP, ORIGINAL)
        else:
            data = payload(files)
            check_base(TARGET)
            prerequisites()
            if action == 'install':
                install(TARGET, files, data)
    finally:
        os.close(fd)
    print(f'{action} concluído.')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError, SyntaxError, ElementTree.ParseError,
            subprocess.SubprocessError) as error:
        sys.exit(f'Operação interrompida. {error}')
