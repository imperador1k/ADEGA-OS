"""Simulated Linux interfaces. No permission prompts or changes to the host."""
import os
from pathlib import Path
import ssl
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from adega_ui import approval, telemetry as t


class Battery(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)

    def supply(self,name,**values):
        path=self.root/name
        path.mkdir()
        for key,value in values.items():
            (path/key).write_text(str(value))

    def test_absent(self):
        self.supply('BAT0',type='Battery',present=0)
        self.supply('mouse',type='Battery',scope='Device')
        self.supply('AC',type='Mains',online=1)
        self.assertEqual(t.battery(self.root),dict(state='Sem bateria',ac=True))
        self.assertEqual(t.battery(self.root/'gone')['state'],'Sem dados')

    def test_charging(self):
        self.supply('BAT0',type='Battery',capacity=71,status='Charging',
                    energy_full=36000000,energy_full_design=48000000)
        data=t.battery(self.root)
        self.assertEqual((data['health'],data['full'],data['pct']),('75%','36,0 Wh',71))
        self.assertTrue(data['ac'])
        self.assertNotIn('left',data)

    def test_hysteresis(self):
        self.supply('BAT0',type='Battery',capacity=15,status='Discharging',
                    charge_full=3400000,time_to_empty_now=4200)
        data=t.battery(self.root)
        self.assertEqual(data['left'],'1 h 10 min')
        self.assertEqual(data['full'],'3400,0 mAh')
        self.assertTrue(t.low(data,False))
        self.assertTrue(t.low(dict(data,pct=17),True))
        self.assertFalse(t.low(dict(data,pct=20),True))
        self.assertFalse(t.low(dict(data,ac=True),True))


class Connectivity(unittest.TestCase):
    def test_internet(self):
        self.assertEqual(t.internet('limited',True),'Rede local · sem Internet')
        self.assertEqual(t.internet('full',True),'Com Internet')
        self.assertEqual(t.internet('full',False),'Sem ligação')
        self.assertEqual(t.internet('unknown',True),t.UNKNOWN)
        self.assertEqual(t.internet('portal',True),'Portal de acesso')

    def test_radio(self):
        with patch.object(t,'rows',return_value=[]),patch.object(t.system,'command',return_value=''):
            for state,title in [('Desativado','Wi-Fi desligado'),('Ativo','Wi-Fi ativo · sem ligação'),('Indisponível',t.UNKNOWN)]:
                with patch.object(t.smart,'wifi',return_value=(None,{},[],(),state)):
                    self.assertEqual(t.network()[-1]['title'],title)

    def test_wired(self):
        rows=[[],[],[['GENERAL.DEVICE','eth0'],['GENERAL.TYPE','ethernet'],['IP4.ADDRESS[1]','10.1.1.8/24'],
                    ['IP4.DNS[1]','10.1.1.1'],['IP4.GATEWAY','10.1.1.1']]]
        with patch.object(t,'rows',side_effect=rows),patch.object(t,'number',return_value=1000),patch.object(
                t.smart,'wifi',return_value=('10.1.1.8',{},[],(),'Desativado')),patch.object(
                t.system,'command',side_effect=['b true','full']):
            d=t.network()[-1]
            self.assertEqual((d['route'],d['dns'],d['speed']),('Ethernet','10.1.1.1','1000 Mbit/s'))

    def test_public_dns_no_public_request(self):
        health=b'{"status":"ok","target":"adega-kiosk","bridge":true}'
        with patch.object(t.system,'connect',return_value=('10.1.1.8',True,True,b'android')),patch.object(
                t.system,'command',return_value='8.8.8.8 STREAM example'),patch.object(
                t,'secure_get',side_effect=[(None,b'ADEGA app.js'),(None,health),(None,b'{"games":{"quiz":"Quiz"}}')]) as get:
            result=t.diagnostics()
            self.assertEqual(result[-1],b'')
            self.assertTrue(all(c.args[0]=='10.1.1.8' for c in get.call_args_list))
            self.assertEqual(result[4]['dns'],'Aponta para IP público')
            self.assertEqual(result[4]['party'],'Catálogo acessível')
            self.assertEqual(result[4]['web'],'Operacional')

    def test_unavailable(self):
        for exc in (TimeoutError(),ssl.SSLCertVerificationError()):
            with patch.object(t.system,'connect',return_value=('10.1.1.8',False,False,b'')),patch.object(
                    t.system,'command',return_value=''),patch.object(t,'secure_get',side_effect=exc):
                result=t.diagnostics()
                self.assertEqual(result[4]['dns'],'Nome não resolvido')
                self.assertFalse(result[-1])
                self.assertNotEqual(result[4]['cert'],'Válido')
        with patch.object(t.system,'connect',return_value=(None,False,False,b'')),patch.object(t,'secure_get') as get:
            self.assertEqual(t.diagnostics()[4]['dns'],'Sem rede')
            get.assert_not_called()


class Actions(unittest.TestCase):
    def test_invalid(self):
        for req in ('radio-on x','radio-off\n','disconnect --help','disconnect en0;id','profile 01','profile ../etc'):
            with self.assertRaises(ValueError):
                approval.parse(req)

    def test_offline_and_wrong_device(self):
        with patch.object(subprocess,'run') as run:
            approval.network_action('radio-on','',{})
            self.assertEqual(run.call_args.args[0],['/usr/bin/nmcli','radio','wifi','on'])
            run.return_value.stdout='ethernet'
            with self.assertRaises(ValueError):
                approval.network_action('disconnect','eth0',{})
            with self.assertRaises(ValueError):
                approval.network_action('profile','ad4ad810-7723-40cf-9da2-d5243afa4557',{})

    def test_session_only(self):
        with patch.object(subprocess,'run') as run:
            run.return_value.stdout='WPA2:Casa:Wi-Fi'
            approval.network_action('wifi','01:23:AB:EF:AB:CD',{})
            add=run.call_args_list[-2].args[0]
            self.assertEqual(add[add.index('save')+1],'no')
            self.assertEqual(add[add.index('wifi-sec.psk-flags')+1],'2')
            self.assertIn('--ask',run.call_args.args[0])
