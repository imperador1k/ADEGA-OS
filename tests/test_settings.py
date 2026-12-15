import os
import unittest
from unittest.mock import patch
from adega_ui import system
from adega_ui.approval import parse


class Safety(unittest.TestCase):
    def test_requests(self):
        for req in ('wifi 01:23:AB:EF:AB:CD','volume 100','sink 2','poweroff','reboot','maintenance'):
            self.assertTrue(parse(req))
        for req in ('reboot now','poweroff\n','volume 101','sink -1','wifi --help','wifi x; reboot','sh','maintenance now','maintenance\n'):
            with self.assertRaises(ValueError):
                parse(req)

    def test_network(self):
        with patch.object(system,'command',side_effect=['active','wifi:connected:wlan0',
                   '*:AA:BB:CC:DD:EE:FF:75:Casa:Wi-Fi']), patch.object(system,'current_ip',return_value=None):
            self.assertEqual(system.networks()[2],[(True,'AA:BB:CC:DD:EE:FF','75','Casa:Wi-Fi')])
        for ip in ('127.0.0.1','169.254.1.1','8.8.8.8',None,'10.0.0.1/'):
            self.assertIsNone(system.endpoint(ip))
        self.assertEqual(system.endpoint('10.0.0.1'),'ADEGA:1:10.0.0.1')

    def test_change(self):
        with patch.object(system,'current_ip',side_effect=['10.0.0.1','10.0.0.2',None]), patch.object(system,'command') as run:
            for n in (1,2):
                system.connect()
                self.assertEqual(run.call_args.args[-1],f'ADEGA:1:10.0.0.{n}')
            self.assertEqual(system.connect()[-1],b'')

class Upgrade(unittest.TestCase):
    def test_roundtrip(self):
        import tempfile
        import os
        from pathlib import Path
        from scripts import connect
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'adega_ui/assets/art').mkdir(parents=True)
            before = {k:b'original' for k in connect.BASE}
            for k, data in before.items():
                (root/k).write_bytes(data)
            hashes = {k:connect.D['digest'](data) for k,data in before.items()}
            with patch.object(connect,'BASE',hashes):
                for step in ('check','install','verify','rollback'):
                    connect.apply(root,step,os.getuid())
                for k,v in before.items():
                    self.assertEqual((root/k).read_bytes(),v)
                for k in connect.NEW:
                    self.assertFalse((root/k).exists())

class Approval(unittest.TestCase):
    def test_denied_and_confirmed_peer(self):
        import socket, threading, time
        from concurrent.futures import ThreadPoolExecutor
        from adega_ui import approval
        address = b'\0adega-test-'+os.urandom(10)
        cancel = threading.Event()
        with patch.object(approval,'ADDRESS',address), patch.object(approval,'uid',side_effect=[1000,0]), ThreadPoolExecutor(1) as pool:
            result = pool.submit(approval.request_host,'volume 15',cancel)
            try:
                def client():
                    for attempt in range(50):
                        conn = socket.socket(socket.AF_UNIX,socket.SOCK_SEQPACKET)
                        try:
                            conn.settimeout(1)
                            conn.connect(address)
                            return conn
                        except ConnectionRefusedError:
                            conn.close()
                            time.sleep(.01)
                    self.fail('Sem pedido')
                with client() as stranger:
                    self.assertEqual(stranger.recv(64),b'')
                with client() as host:
                    self.assertEqual(host.recv(64),b'volume 15')
                    host.sendall(b'approved')
                self.assertTrue(result.result(timeout=2))
            finally:
                cancel.set()
