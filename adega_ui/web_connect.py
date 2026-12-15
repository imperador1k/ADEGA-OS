"""Read-only readiness for the iOS QR; no DNS modifications or secrets."""
import json
from . import system

HOST = 'adega-connect.duckdns.org'
PORT = 9445
URL = f'https://{HOST}:{PORT}/'

def probe(ip):
    if not system.endpoint(ip):
        return 'Sem rede local', b''
    # Validate the actual local HTTPS listener, even before DNS is configured.
    raw = system.command('/usr/bin/curl','--noproxy','*','--silent','--fail',
                         '--max-time','2','--resolve',f'{HOST}:{PORT}:{ip}',
                         URL+'api/v2/kiosk/health')
    try:
        data = json.loads(raw)
        if not isinstance(data,dict) or data.get('status')!='ok' or data.get('target')!='adega-kiosk' or data.get('bridge') is not True:
            return 'Servidor web indisponível', b''
    except (ValueError,TypeError):
        return 'HTTPS web indisponível', b''
    # The public name must resolve exclusively to the current private address.
    # This is the Acer's resolver; phones may use different DNS or be isolated.
    resolved = system.command('/usr/bin/getent','ahosts',HOST)
    addresses = {line.split()[0] for line in resolved.splitlines() if line.split()}
    if addresses != {ip}:
        return 'DNS da ADEGA por configurar', b''
    png = system.command(system.QR,'-t','PNG','-s','8','-m','4','-o','-',URL,binary=True)
    return ('HTTPS e DNS local validados',png) if png else ('QR indisponível',b'')

def connect():
    ip,ready,published,android=system.connect()
    status,ios=probe(ip)
    return ip,ready,published,android,status,ios
