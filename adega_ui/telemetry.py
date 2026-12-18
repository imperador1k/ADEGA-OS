"""Small, read-only snapshots. Call from the existing launcher worker pool."""
import http.client
import json
from pathlib import Path
import re
import socket
import ssl
import time

from . import system, smart_controls as smart
from .web_connect import HOST, PORT, URL

UNKNOWN = 'Desconhecido'
NM = '/usr/bin/nmcli'


def number(path):
    value = system.read(path)
    return int(value) if value.isdecimal() else None


def battery(root=Path('/sys/class/power_supply')):
    try:
        supplies = sorted(root.iterdir())
    except OSError:
        return {'state': 'Sem dados', 'ac': None}
    mains, cells = [], []
    for item in supplies:
        kind = system.read(item/'type')
        if kind in ('Mains', 'USB', 'USB_C', 'USB_PD', 'Wireless'):
            online = number(item/'online')
            if online in (0, 1):
                mains.append(bool(online))
        if (kind == 'Battery' and system.read(item/'scope') != 'Device'
                and number(item/'present') != 0):
            cells.append(item)
    result = dict(ac=any(mains) if mains else None, state='Sem bateria')
    if not cells:
        return result
    cell = cells[0]
    state = system.read(cell/'status')
    result['state'] = {'Charging':'A carregar', 'Discharging':'Em descarga',
                       'Full':'Carga completa', 'Not charging':'Sem carregar'}.get(state,UNKNOWN)
    if state == 'Charging' and not mains:
        result['ac'] = True
    pct = number(cell/'capacity')
    if pct is not None and 0 <= pct <= 100:
        result['pct'] = pct
    for family, scale, unit in [('energy', 1000000, 'Wh'), ('charge', 1000, 'mAh')]:
        full = number(cell/(family+'_full'))
        design = number(cell/(family+'_full_design'))
        if not (full or design):
            continue
        for key, value in [('full',full),('design',design)]:
            if value:
                result[key] = (f'{value/scale:.1f} {unit}').replace('.',',')
        if full and design:
            result['health'] = f'{round(full*100/design)}%'
        break
    if state == 'Discharging':
        seconds = number(cell/'time_to_empty_now') or number(cell/'time_to_empty_avg')
        if seconds and seconds < 7*86400:
            result['left'] = f'{seconds//3600} h {seconds//60%60:02d} min'
    return result


def low(data, warned):
    if data.get('ac') or data.get('pct',0) >= 20:
        return False
    return warned or (data.get('pct',101) <= 15 and data.get('state') == 'Em descarga')


def rows(fields,*args):
    return [smart.fields(line) for line in system.command(NM,'-t','-e','yes','-f',fields,*args).splitlines()]


def indicators():
    level = re.search(r'(\d+)%',system.command('/usr/bin/pactl','get-sink-volume','@DEFAULT_SINK@'))
    mute = system.command('/usr/bin/pactl','get-sink-mute','@DEFAULT_SINK@')
    signal = next((int(s) for row in rows('IN-USE,SIGNAL','device','wifi','list','--rescan','no')
                   if len(row)==2 for used,s in [row] if used=='*' and s.isdecimal() and int(s)<=100),None)
    wired = ['ethernet','connected'] in rows('TYPE,STATE','device','status')
    radio = system.command(NM,'radio','wifi')
    return battery(), None if radio=="disabled" else signal, wired, radio, level[1] if level else None, mute.endswith('yes')


def internet(state, connected):
    if state=='full' and connected:
        return 'Com Internet'
    if connected and state in ('limited','none','portal'):
        return 'Portal de acesso' if state=='portal' else 'Rede local · sem Internet'
    return UNKNOWN if connected else 'Sem ligação'


def network(scan=False):
    ip, devices, points, saved, radio = smart.wifi(scan)
    active = next((p for p in points if p[0]),None)
    wifi = next((r[0] for r in rows('DEVICE,TYPE,STATE','device','status')
                 if len(r)==3 and r[1:] == ['wifi','connected']),None)
    if radio=="Desativado":
        active=wifi=None
    profiles = [(uid,smart.clean(name)) for r in rows('UUID,TYPE,NAME','connection','show')
                if len(r)==3 for uid,kind,name in [r] if kind in ('wifi','802-11-wireless')]
    current = {}
    links = []
    for line in rows('GENERAL,IP4','device','show'):
        if len(line)!=2:
            continue
        key,value=line
        if key=='GENERAL.DEVICE':
            current={}
            links.append(current)
        current[key]=value
    link = next((l for l in links if ip and any(k.startswith('IP4.ADDRESS') and
                v.split('/')[0]==ip for k,v in l.items())),{})
    dev=link.get('GENERAL.DEVICE','')
    dns=', '.join(v for k,v in link.items() if k.startswith('IP4.DNS'))
    speed=None
    if re.fullmatch('[a-zA-Z0-9_.-]{1,15}',dev) and dev not in ('.','..'):
        if link.get('GENERAL.TYPE')=='ethernet':
            value=number(Path('/sys/class/net')/dev/'speed')
            if value and value<10000000:
                speed=f'{value} Mbit/s'
        elif dev==wifi:
            match=re.search(r'tx bitrate:\s*([0-9.]+ MBit/s)',system.command('/usr/bin/iw','dev',dev,'link'),re.I)
            if match:
                speed=match[1]
    enabled=system.command('/usr/bin/busctl','--system','get-property','org.freedesktop.NetworkManager',
        '/org/freedesktop/NetworkManager','org.freedesktop.NetworkManager','ConnectivityCheckEnabled')
    state=system.command(NM,'networking','connectivity') if enabled=='b true' else 'unknown'
    connected=bool(ip or wifi or active or devices.get('ethernet','').endswith(' · ligado'))
    title=(active[3] if active else 'Wi-Fi ligado' if wifi else
           {'Ativo':'Wi-Fi ativo · sem ligação','Desativado':'Wi-Fi desligado'}.get(radio,UNKNOWN))
    return (ip,devices,points,saved,radio,dict(title=title,signal=f'{active[2]}%' if active else '—',
            wifi=wifi, profiles=profiles, internet=internet(state,connected) if devices or ip else UNKNOWN,
            gateway=link.get('IP4.GATEWAY') or '—',dns=dns or '—',speed=speed or '—',
            route={'ethernet':'Ethernet','wifi':'Wi-Fi'}.get(link.get('GENERAL.TYPE'),dev or '—')))


def dns_status(ip,hosts):
    if hosts=={ip}:
        return 'Endereço local correto'
    if not hosts:
        return 'Nome não resolvido'
    import ipaddress
    try:
        if any(ipaddress.ip_address(h).is_global for h in hosts):
            return 'Aponta para IP público'
    except ValueError:
        pass
    return 'Endereço diferente do Acer'


def secure_get(ip,path,context):
    with socket.create_connection((ip,PORT),timeout=2) as raw:
        with context.wrap_socket(raw,server_hostname=HOST) as tls:
            expires=tls.getpeercert().get('notAfter')
            tls.sendall(f'GET {path} HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nConnection: close\r\n\r\n'.encode())
            with http.client.HTTPResponse(tls) as response:
                response.begin()
                data=response.read(65536)
                return expires, data if response.status==200 else b''


def diagnostics():
    ip,ready,published,android=system.connect()
    details=dict(dns='Sem rede',https='Sem rede',cert='Por validar',web='Sem confirmação',
                 party='Sem confirmação',core='Operacional' if ready else 'Sem confirmação')
    web_health=False
    ios=b''
    if system.endpoint(ip):
        hosts={line.split()[0] for line in system.command('/usr/bin/getent','ahosts',HOST).splitlines() if line.split()}
        details['dns']=dns_status(ip,hosts)
        context=ssl.create_default_context()
        details['https']='Indisponível'
        for path in ('/','/api/v2/kiosk/health','/api/party/catalog'):
            try:
                expiry,body=secure_get(ip,path,context)
                details['https']='Ligação privada validada'
                details['cert']='Válido' if not expiry else time.strftime('Válido até %d/%m/%Y',time.gmtime(ssl.cert_time_to_seconds(expiry)))
                if path=='/':
                    if b'ADEGA' in body and b'app.js' in body:
                        details['web']='Operacional'
                elif path.endswith('health'):
                    data=json.loads(body)
                    if isinstance(data,dict) and data.get('target')=='adega-kiosk' and data.get('bridge') is True and data.get('status')=='ok':
                        web_health=True
                        details['core']='Operacional'
                else:
                    data=json.loads(body)
                    if isinstance(data,dict) and isinstance(data.get('games'),dict) and 'quiz' in data['games']:
                        details['party']='Catálogo acessível'
            except ssl.SSLCertVerificationError:
                details.update(cert='Inválido ou não fiável',https='Ligação recusada',web='Sem confirmação')
                break
            except (OSError,http.client.HTTPException):
                break
            except (ValueError,TypeError):
                continue
        if hosts=={ip} and details['web']=='Operacional' and web_health:
            ios=system.command(system.QR,'-t','PNG','-s','8','-m','4','-o','-',URL,binary=True)
    return ip,ready,published,android,details,ios
