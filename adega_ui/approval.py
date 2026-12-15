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
LABELS = {'maintenance': 'Terminar a sessão ADEGA', 'reboot': 'Reiniciar o Acer', 'poweroff': 'Desligar o Acer',
          'wifi': 'Ligar ao ponto de acesso', 'volume': 'Volume (%)', 'sink': 'Saída de som (índice)'}


def parse(request):
    if not re.fullmatch(r'(?:maintenance|reboot|poweroff|wifi ' + BSSID +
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
        if action == 'wifi':
            subprocess.run(['/usr/bin/systemctl', 'is-active', '--quiet', 'NetworkManager.service'],
                           check=True, env=env, timeout=5)
            subprocess.run(['/usr/bin/nmcli', '--ask', '--wait', '35', 'device', 'wifi', 'connect', value],
                           check=True, env=env, timeout=75)
        elif action in ('reboot', 'poweroff'):
            subprocess.run(['/usr/bin/systemctl', action], check=True, env=env, timeout=10)
        conn.sendall(b'approved')


if __name__ == '__main__':
    try:
        approve()
    except (OSError, EOFError, ValueError, KeyError, subprocess.SubprocessError):
        sys.exit('Sem pedido válido ou operação não concluída.')
