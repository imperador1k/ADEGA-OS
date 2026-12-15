import unittest
from unittest.mock import patch
from adega_ui import web_connect as w

class WebConnect(unittest.TestCase):
    def test_no_network(self):
        with patch.object(w.system,'command') as cmd:
            self.assertEqual(w.probe(None),('Sem rede local',b''))
            cmd.assert_not_called()
    def test_tls_unavailable(self):
        with patch.object(w.system,'command',return_value='') as cmd:
            self.assertEqual(w.probe('192.168.1.20'),('HTTPS web indisponível',b''))
            self.assertIn('--resolve',cmd.call_args.args)
    def test_dns_mismatch(self):
        health='{"status":"ok","target":"adega-kiosk","bridge":true}'
        with patch.object(w.system,'command',side_effect=[health,'192.168.1.21 STREAM x']):
            self.assertEqual(w.probe('192.168.1.20'),('DNS da ADEGA por configurar',b''))
    def test_ready(self):
        health='{"status":"ok","target":"adega-kiosk","bridge":true}'
        with patch.object(w.system,'command',side_effect=[health,'192.168.1.20 STREAM x\n192.168.1.20 DGRAM x',b'png']) as cmd:
            self.assertEqual(w.probe('192.168.1.20'),('HTTPS e DNS local validados',b'png'))
            self.assertEqual(cmd.call_args.args[-1],w.URL)
    def test_android_preserved(self):
        with patch.object(w.system,'connect',return_value=('192.168.1.20',True,True,b'android')),patch.object(w,'probe',return_value=('DNS da ADEGA por configurar',b'')):
            self.assertEqual(w.connect(),('192.168.1.20',True,True,b'android','DNS da ADEGA por configurar',b''))
