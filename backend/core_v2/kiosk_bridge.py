"""Bounded local Unix-socket protocol; no pickle, shell or arbitrary commands."""
import json
import os
import pwd
import socket
import stat
import struct
import threading
from pathlib import Path
from .identity import ApiError
from .remote import validate_action

SOCKET = Path('/run/adega-kiosk-bridge/input.sock')
LIMIT = 8192
# Only these coarse, reviewed outcomes cross the desktop trust boundary.
LAUNCH_ERRORS = {
    'APP_ALREADY_OPEN': 409, 'APP_OTHER_OPEN': 409, 'APP_STARTING': 409,
    'APP_CLOSING': 409, 'APP_BUSY': 409, 'APPLICATION_UNAVAILABLE': 503,
    'LAUNCH_UNCONFIRMED': 503, 'ADAPTER_UNAVAILABLE': 503,
}


def peer_uid(sock):
    return struct.unpack('3i', sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[1]


def send(sock, data):
    raw = json.dumps(data, ensure_ascii=True, separators=(',', ':')).encode() + b'\n'
    if len(raw) > LIMIT:
        raise ValueError('frame too long')
    sock.sendall(raw)


def receive(sock):
    raw = bytearray()
    while len(raw) < LIMIT:
        part = sock.recv(min(1024, LIMIT - len(raw)))
        if not part:
            break
        raw.extend(part)
        if b'\n' in raw:
            line, rest = raw.split(b'\n', 1)
            if rest:
                raise ValueError('extra data')
            value = json.loads(line)
            if not isinstance(value, dict):
                raise ValueError('invalid frame')
            return value
    raise ValueError('incomplete frame')


class KioskAdapter:
    mode = 'linux-pilot'

    def __init__(self, path=SOCKET, expected_uid=None):
        self.path = Path(path)
        self.uid = pwd.getpwnam('adega-kiosk').pw_uid if expected_uid is None else expected_uid

    def _exchange(self, request):
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.settimeout(4.5)
                s.connect(str(self.path))
                if peer_uid(s) != self.uid:
                    raise ValueError('unexpected peer')
                send(s, request)
                reply = receive(s)
        except (OSError, ValueError, RecursionError):
            raise ApiError(503, 'ADAPTER_UNAVAILABLE') from None
        if reply == {'status':'ok','result':'ready'} or reply == {'status':'ok','result':'dispatched'} or reply == {'status':'ok','result':'launched'}:
            return reply['result']
        if request.get('action') == 'app.launch' and set(reply) == {'status', 'code'}:
            code = reply['code']
            if reply['status'] == 'error' and isinstance(code, str) and code in LAUNCH_ERRORS:
                raise ApiError(LAUNCH_ERRORS[code], code)
        raise ApiError(503, 'ACTION_FAILED')

    def preflight(self):
        if self._exchange({'ping': True}) != 'ready':
            raise ApiError(503, 'ADAPTER_UNAVAILABLE')

    def dispatch(self, action, args):
        _, action, args = validate_action({'generation':1,'action':action,'args':args})
        result = self._exchange({'action':action,'args':args})
        if result != ('launched' if action == 'app.launch' else 'dispatched'):
            raise ApiError(503, 'ACTION_FAILED')
        return result


class KioskAgent:
    def __init__(self, dispatch, path=SOCKET, allowed_uid=None):
        self.path = Path(path)
        self.uid = pwd.getpwnam('imperador1k').pw_uid if allowed_uid is None else allowed_uid
        self.dispatch = dispatch
        self.stop = threading.Event()
        self.listener = None
        self.thread = None
        self.inode = None

    def start(self):
        # Only the kiosk owns this directory; the owner group can traverse it.
        info = self.path.parent.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o027:
            raise RuntimeError('Unsafe bridge directory')
        if self.path.exists() or self.path.is_symlink():
            info = self.path.lstat()
            if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.getuid():
                raise RuntimeError('Unexpected bridge path')
            # Refuse to replace a live listener.
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
                probe.settimeout(.3)
                try:
                    probe.connect(str(self.path))
                except ConnectionRefusedError:
                    self.path.unlink()
                else:
                    raise RuntimeError('Bridge already running')
        self.listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            self.listener.bind(str(self.path))
            self.inode = self.path.lstat().st_ino
            self.path.chmod(0o660)
            self.listener.listen(4)
            self.listener.settimeout(.2)
            self.thread = threading.Thread(target=self._loop, daemon=True)
            self.thread.start()
        except BaseException:
            self.close()
            raise
        return self

    def _loop(self):
        while not self.stop.is_set():
            try:
                conn, _ = self.listener.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            with conn:
                conn.settimeout(.75)
                try:
                    if peer_uid(conn) != self.uid or self.stop.is_set():
                        continue
                    request = receive(conn)
                    if request == {'ping':True}:
                        result = 'ready'
                    else:
                        if set(request) != {'action','args'}:
                            raise ValueError('invalid request')
                        _, action, args = validate_action({'generation':1, **request})
                        if self.stop.is_set():
                            continue
                        try:
                            result = self.dispatch(action,args)
                        except ApiError as error:
                            if action == 'app.launch' and error.code in LAUNCH_ERRORS:
                                send(conn, {'status':'error','code':error.code})
                                continue
                            raise
                        if result != ('launched' if action == 'app.launch' else 'dispatched'):
                            raise ValueError('invalid result')
                    send(conn, {'status':'ok','result':result})
                except (OSError, ValueError, ApiError, RuntimeError, RecursionError):
                    try:
                        send(conn, {'status':'error'})
                    except OSError:
                        pass

    def close(self):
        self.stop.set()
        if self.listener is not None:
            self.listener.close()
        if self.thread is not None:
            self.thread.join(timeout=4)
        try:
            if self.inode is not None and self.path.lstat().st_ino == self.inode:
                self.path.unlink()
        except FileNotFoundError:
            pass
        finally:
            self.inode = None
