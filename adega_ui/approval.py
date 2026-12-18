"""One local request per authenticated, interactive host invocation. No daemon."""
import os
import pwd
import re
import socket
import struct
import subprocess
import sys
import time

ADDRESS = b'\0adega.settings.v1'
BSSID = r'(?:[0-9A-F]{2}:){5}[0-9A-F]{2}'
UUID = r'[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}'
LABELS = {'radio-on':'Ligar o Wi-Fi','radio-off':'Desligar o Wi-Fi e interromper ligações',
          'disconnect':'Desligar da rede Wi-Fi','profile':'Ativar perfil Wi-Fi guardado','maintenance': 'Terminar a sessão ADEGA', 'reboot': 'Reiniciar o Acer', 'poweroff': 'Desligar o Acer',
          'wifi': 'Ligar ao ponto de acesso', 'volume': 'Volume (%)', 'sink': 'Saída de som (índice)'}


def parse(request):
    if not re.fullmatch(r'(?:maintenance|reboot|poweroff|wifi ' + BSSID +
                        r'|radio-on|radio-off|disconnect [A-Za-z0-9][A-Za-z0-9_.-]{0,14}|profile ' + UUID +
                        r'|volume (?:100|[1-9]?[0-9])|sink [0-9]{1,6})', request):
        raise ValueError('Pedido inválido')
    return request.partition(' ')[::2]


def uid(conn):
    return struct.unpack('3i', conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[1]


def request_host(request, cancelled):
    """Kiosk side. No root command can be run here, even with a forged reply."""
    parse(request)
    deadline = time.monotonic() + 120
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as server:
        server.bind(ADDRESS)
        server.listen(1)
        server.settimeout(.4)
        while not cancelled.is_set() and time.monotonic() < deadline:
            try:
                conn, _ = server.accept()
            except TimeoutError:
                continue
            with conn:
                if uid(conn) != 0:
                    continue
                conn.sendall(request.encode('ascii'))
                conn.settimeout(.4)
                while not cancelled.is_set() and time.monotonic() < deadline:
                    try:
                        return conn.recv(32) == b'approved'
                    except TimeoutError:
                        continue
    return False


def network_action(action, value, env):
    """Fixed nmcli operations, validated again on the authenticated side."""
    import uuid
    parse(action + (' '+value if value else ''))
    subprocess.run(['/usr/bin/systemctl','is-active','--quiet','NetworkManager.service'],
                   check=True,env=env,timeout=5)

    def nm(*args, ask=False):
        result=subprocess.run(['/usr/bin/nmcli',*args],check=True,env=env,
                              stdout=None if ask else subprocess.PIPE,text=True,timeout=75 if ask else 10)
        return (result.stdout or '').rstrip('\n')

    if action in ('radio-on','radio-off'):
        nm('radio','wifi','on' if action=='radio-on' else 'off')
    elif action=='disconnect':
        if nm('-g','GENERAL.TYPE','device','show',value)!='wifi':
            raise ValueError
        nm('--wait','6','device','disconnect',value)
    elif action=='profile':
        if nm('-g','connection.type','connection','show','uuid',value) not in ('802-11-wireless','wifi'):
            raise ValueError
        nm('--ask','--wait','35','connection','up','uuid',value,ask=True)
    elif action=='wifi':
        # A new network is session-only. No password in argv, files or the GTK process.
        record=nm('-t','-e','no','-f','SECURITY,SSID','device','wifi','list','--rescan','no','bssid',value)
        security,sep,ssid=record.partition(':')
        if not sep or not ssid.isprintable() or not 1<=len(ssid.encode())<=32 or '802.1X' in security:
            raise ValueError
        props=[]
        if security not in ('','--'):
            mode='wpa-psk' if 'WPA2' in security else 'sae' if 'WPA3' in security else None
            if not mode:
                raise ValueError
            props=['wifi-sec.key-mgmt',mode,'wifi-sec.psk-flags','2']
        uid=str(uuid.uuid4())
        nm('connection','add','save','no','type','wifi','ifname','*','con-name','ADEGA temporária',
           'connection.uuid',uid,'connection.autoconnect','no','wifi.ssid',ssid,'wifi.bssid',value,*props)
        try:
            nm('--ask','--wait','35','connection','up','uuid',uid,ask=True)
        except subprocess.SubprocessError:
            nm('connection','delete','uuid',uid)
            raise
    else:
        raise ValueError


def approve():
    if os.getuid() != 0 or os.getenv('SUDO_USER') != 'imperador1k' or not sys.stdin.isatty():
        raise PermissionError
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as conn:
        conn.settimeout(3)
        conn.connect(ADDRESS)
        if uid(conn) != pwd.getpwnam('adega-kiosk').pw_uid:
            raise PermissionError
        action, value = parse(conn.recv(128).decode('ascii'))
        print(LABELS[action], value)
        if input('Para autorizar apenas esta operação, escreva CONFIRMO: ') != 'CONFIRMO':
            return
        # A closed settings panel invalidates a request still awaiting approval.
        import select
        if select.select([conn], [], [], 0)[0]:
            raise TimeoutError
        env = {'PATH': '/usr/bin', 'LANG': 'C.UTF-8', 'TERM': 'dumb'}
        if action in ('wifi','profile','disconnect','radio-on','radio-off'):
            network_action(action,value,env)
        elif action in ('reboot', 'poweroff'):
            subprocess.run(['/usr/bin/systemctl', action], check=True, env=env, timeout=10)
        conn.sendall(b'approved')


if __name__ == '__main__':
    try:
        approve()
    except (OSError, EOFError, ValueError, KeyError, subprocess.SubprocessError):
        sys.exit('Sem pedido válido ou operação não concluída.')
