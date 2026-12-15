"""Unprivileged controls for the graphical ADEGA session."""
import json
import os
from pathlib import Path
import tempfile
from . import system

SCENES = ('sala', 'cinema', 'musica', 'xadrez')
DELAYS = (0, 5, 10, 15)

def appearance_path():
    return Path(os.getenv('XDG_CONFIG_HOME') or Path.home()/'.config')/'adega'/'appearance.json'

def normalise(value):
    if not isinstance(value, dict):
        value = {}
    scene = value.get('scene')
    minutes = value.get('ambient')
    return {'scene': scene if scene in SCENES else 'sala',
            'ambient': minutes if type(minutes) is int and minutes in DELAYS else 0,
            'reduced': value.get('reduced') is True}

def load_appearance():
    default = {'reduced': os.getenv('ADEGA_REDUCED_MOTION') == '1',
               'ambient': int(os.getenv('ADEGA_AMBIENT_MINUTES', '0')) if os.getenv('ADEGA_AMBIENT_MINUTES','0') in ('5','10','15') else 0}
    try:
        return normalise(json.loads(appearance_path().read_text()))
    except (OSError, ValueError):
        return normalise(default)

def save_appearance(value):
    path = appearance_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as file:
        tmp = Path(file.name)
        try:
            json.dump(normalise(value), file)
            file.flush()
            os.fsync(file.fileno())
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)

def audio():
    volume, sinks = system.audio()
    muted = system.command('/usr/bin/pactl', 'get-sink-mute', '@DEFAULT_SINK@')
    return volume, muted.endswith('yes') if muted else None, sinks

def change_audio(kind, value):
    import subprocess
    if kind == 'volume' and type(value) is int and 0 <= value <= 100:
        system.change_sound('volume ' + str(value))
    elif kind == 'sink' and type(value) is int and 0 <= value <= 999999:
        if not any(index == value for index, _, _ in system.audio()[1]):
            raise ValueError('Saída de som indisponível')
        system.change_sound('sink ' + str(value))
    elif kind == 'mute' and type(value) is bool:
        subprocess.run(['/usr/bin/pactl','set-sink-mute','@DEFAULT_SINK@',
                        '1' if value else '0'], check=True, timeout=4,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        raise ValueError('Controlo de áudio inválido')

def fields(line):
    """Split nmcli terse escaped fields, keeping literal colons and backslashes."""
    parts, chars = [], []
    escape = False
    for char in line:
        if escape:
            chars.append(char)
            escape = False
        elif char == '\\':
            escape = True
        elif char == ':':
            parts.append(''.join(chars))
            chars = []
        else:
            chars.append(char)
    if escape:
        chars.append('\\')
    return parts + [''.join(chars)]

def clean(text, maximum=42):
    return ''.join(c for c in text if c.isprintable())[:maximum]

def wifi(scan=False):
    import re
    from .approval import BSSID
    ip = system.current_ip()
    if system.command('/usr/bin/systemctl','is-active','NetworkManager.service') != 'active':
        return ip, {}, [], (), 'Indisponível'
    def nm(columns, *args):
        return [fields(line) for line in system.command('/usr/bin/nmcli','-t','-e','yes','-f',columns,*args).splitlines()]
    devices = {}
    for parts in nm('TYPE,STATE,DEVICE','device','status'):
        if len(parts) == 3:
            kind, state, name = parts
            if kind in ('wifi','ethernet') and (kind not in devices or state == 'connected'):
                devices[kind] = clean(name) + (' · ligado' if state == 'connected' else ' · sem ligação')
    def access(rescan):
        return nm('IN-USE,BSSID,SIGNAL,SECURITY,SSID','device','wifi','list','--rescan',rescan)
    data = access('yes' if scan else 'no')
    if scan and not data:
        data = access('no')
    points = {}
    for parts in data:
        if len(parts) != 5:
            continue
        used, mac, signal, security, name = parts
        mac = mac.upper()
        if re.fullmatch(BSSID,mac) and signal.isdecimal() and 0 <= int(signal) <= 100 and name:
            points[mac] = (used == '*', mac, int(signal), clean(name), clean(security) if security not in ('','--') else 'Aberta')
    saved = tuple(sorted({clean(p[0]) for p in nm('NAME,TYPE','connection','show') if len(p)==2 and p[1] in ('wifi','802-11-wireless')}))
    radio = system.command('/usr/bin/nmcli','radio','wifi')
    return ip, devices, sorted(points.values(),key=lambda p:(not p[0],-p[2],p[3],p[1])), saved, (
        'Ativo' if radio == 'enabled' else 'Desativado' if radio == 'disabled' else 'Indisponível')
