"""Read-only probes. Run on a worker, never in the GTK event loop."""
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from .approval import BSSID, parse

QR = '/usr/bin/qrencode'
STATUS = Path('/run/adega-connect/status.json')
PRIVATE = tuple(map(ipaddress.ip_network, ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')))


def command(*args, binary=False):
    try:
        data = subprocess.run(args, timeout=4, check=True, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              env={**os.environ, 'LC_ALL':'C'}).stdout
        return data if binary else data.decode('utf8', 'replace').strip()
    except (OSError, subprocess.SubprocessError):
        return b'' if binary else ''


def read(path):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return ''


def endpoint(address):
    try:
        ip = ipaddress.IPv4Address(address)
        if any(ip in net for net in PRIVATE):
            return 'ADEGA:1:' + str(ip)
    except ValueError:
        pass
    return None


def current_ip():
    try:
        routes = [r for r in json.loads(command('/usr/bin/ip','-j','route','show','default'))
                  if r.get('dev') and r.get('type','unicast') == 'unicast']
        best = min(r.get('metric', 0) for r in routes)
        matches = [r for r in routes if r.get('metric', 0) == best]
        dev, = {r['dev'] for r in matches}
        ips = {a['local'] for link in json.loads(command('/usr/bin/ip','-j','addr','show'))
               if link.get('ifname') == dev for a in link.get('addr_info', [])
               if a.get('scope') == 'global' and a.get('family') == 'inet' and endpoint(a.get('local'))
               and not any(a.get(k) for k in ('tentative','dadfailed','deprecated'))}
        sources = {r['prefsrc'] for r in matches if r.get('prefsrc')}
        if sources and not sources <= ips:
            return None
        address, = sources or ips
        return address
    except (KeyError, ValueError, TypeError):
        return None


def connect():
    ip = current_ip()
    code = endpoint(ip)
    try:
        status = json.loads(read(STATUS))
        if not isinstance(status, dict) or status.get('ip') != ip or time.time()-STATUS.stat().st_mtime > 12:
            status = {}
    except (ValueError, OSError):
        status = {}
    ready = status.get('stage') in ('ready','ready-pinned')
    avahi = command('/usr/bin/systemctl','is-active','avahi-daemon.service') == 'active'
    return ip, ready, avahi and status.get('advertising') is True, (
        command(QR, '-t','PNG','-s','8','-m','4','-o','-',code, binary=True) if code else b'')


def networks(scan=False):
    ip = current_ip()
    if command('/usr/bin/systemctl','is-active','NetworkManager.service') != 'active':
        return ip, {}, [], False
    def nm(fields, *args):
        return command('/usr/bin/nmcli','-t','-e','no','-f',fields,'device',*args).splitlines()
    devices = {}
    for line in nm('TYPE,STATE,DEVICE','status'):
        kind, _, rest = line.partition(':')
        if kind in ('ethernet','wifi'):
            state, _, name = rest.partition(':')
            if kind not in devices or state == 'connected':
                devices[kind] = name + (' · ligado' if state == 'connected' else ' · sem ligação')
    points = []
    for line in nm('IN-USE,BSSID,SIGNAL,SSID','wifi','list','--rescan','yes' if scan else 'no'):
        match = re.fullmatch(r'(\*?):(' + BSSID + r'):(\d{1,3}):(.+)',line)
        if match:
            used, mac, signal, name = match.groups()
            name = ''.join(c for c in name if c.isprintable())[:32]
            points.append((bool(used), mac, signal, name))
    return ip, devices, points, True


def audio():
    volume = re.search(r'(\d+)%', command('/usr/bin/pactl','get-sink-volume','@DEFAULT_SINK@'))
    default = command('/usr/bin/pactl','get-default-sink')
    try:
        sinks = json.loads(command('/usr/bin/pactl','-f','json','list','sinks'))
    except ValueError:
        sinks = []
    return (int(volume[1]) if volume else None,
            [(s['index'],s['description'],s['name'] == default) for s in sinks])


def change_sound(request):
    kind, value = parse(request)
    args = {'sink':['set-default-sink',value], 'volume':['set-sink-volume','@DEFAULT_SINK@',value+'%']}
    subprocess.run(['/usr/bin/pactl',*args[kind]],timeout=4,check=True,stderr=subprocess.DEVNULL)


def displays():
    return re.findall(r'^(\S+) connected (?:primary )?(\d+x\d+)[+-]',command('/usr/bin/xrandr','--current'),re.M)


def metrics():
    cpu = list(map(int,read('/proc/stat').splitlines()[0].split()[1:9]))
    ram = {k:int(v) for k,v in re.findall(r'(\w+):\s+(\d+)',read('/proc/meminfo'))}
    disk = shutil.disk_usage('/')
    temps = [int(n)/1000 for p in Path('/sys/class/thermal').glob('thermal_zone*/temp')
             if (n:=read(p)).isdigit() and 0 < int(n) < 150000]
    return (sum(cpu),sum(cpu[3:5])), (ram['MemTotal']-ram['MemAvailable'])/1048576, ram['MemTotal']/1048576, disk.free/2**30, max(temps,default=None), connect()[1:3]
