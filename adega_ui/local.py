"""Fixed operations for the active kiosk seat. No privileged daemon or shell."""
import os
import pwd
import re
import subprocess
import time
from . import approval, system

NM='/usr/bin/nmcli'
BUS='org.freedesktop.NetworkManager'
ROOT='/org/freedesktop/NetworkManager'


def seat():
    if os.getuid()==0 or pwd.getpwuid(os.getuid()).pw_name!='adega-kiosk':
        return False
    info=system.command('/usr/bin/loginctl','show-session','self',
                        '-p','Active','-p','Remote','-p','Type','-p','Seat','-p','Name')
    return {'Active=yes','Remote=no','Type=x11','Seat=seat0','Name=adega-kiosk'} <= set(info.splitlines())


def properties(mac,ssid,security,password,save):
    from gi.repository import GLib
    v=GLib.Variant
    if not re.fullmatch(approval.BSSID,mac) or not ssid.isprintable() or not 1<=len(ssid.encode())<=32:
        raise ValueError
    profile={'connection':{'id':v('s','ADEGA · '+ssid),'permissions':v('as',['user:adega-kiosk:']),
              'type':v('s','802-11-wireless'),'autoconnect':v('b',save)},
             '802-11-wireless':{'ssid':v('ay',ssid.encode()),'mode':v('s','infrastructure')}}
    if security not in ('','--'):
        kind='wpa-psk' if 'WPA2' in security else 'sae' if 'WPA3' in security else None
        if not kind or '802.1X' in security or not password:
            raise ValueError
        profile['802-11-wireless-security']={'key-mgmt':v('s',kind),'psk':v('s',password)}
    elif password:
        raise ValueError
    return profile


def activate(mac,password,save):
    from gi.repository import Gio, GLib
    from .smart_controls import fields
    data=system.command(NM,'-t','-e','yes','-f','DEVICE,BSSID,SSID,SECURITY','device','wifi','list','--rescan','no')
    selected=next((r for r in map(fields,data.splitlines()) if len(r)==4 and r[1].upper()==mac),None)
    if not selected:
        return False
    dev,_,name,security=selected
    config=properties(mac,name,security,password,save)
    bus=Gio.bus_get_sync(Gio.BusType.SYSTEM,None)
    def call(method,signature,args):
        return bus.call_sync(BUS,ROOT,BUS,method,GLib.Variant(signature,args),None,
                             Gio.DBusCallFlags.NONE,12000,None).unpack()
    device,=call('GetDeviceByIpIface','(s)',(dev,))
    # Only use the selected access point.
    config['802-11-wireless']['bssid']=GLib.Variant('ay',bytes.fromhex(mac.replace(':','')))
    profile,active,_=call('AddAndActivateConnection2','(a{sa{sv}}ooa{sv})',
                (config,device,'/',{'persist':GLib.Variant('s','memory')}))
    for _ in range(25):
        state=bus.call_sync(BUS,active,'org.freedesktop.DBus.Properties','Get',
            GLib.Variant('(ss)',(BUS+'.Connection.Active','State')),None,
            Gio.DBusCallFlags.NONE,2500,None).unpack()[0]
        if state==2:
            if save:
                bus.call_sync(BUS,profile,BUS+'.Settings.Connection','Save',None,None,
                              Gio.DBusCallFlags.NONE,5000,None)
            return True
        if state>2: break
        time.sleep(1)
    return False


def execute(request,password='',save=False):
    if not seat(): return False
    if request.startswith('forget '):
        action,value=approval.parse('profile '+request[7:])
        action='forget'
    else:
        action,value=approval.parse(request)
    if action in ('reboot','poweroff'):
        # logind respects inhibitors and only permits explicitly authorised actions.
        args=['/usr/bin/busctl','--system','--allow-interactive-authorization=no','call','org.freedesktop.login1','/org/freedesktop/login1','org.freedesktop.login1.Manager','Reboot' if action=='reboot' else 'PowerOff','b','false']
    elif action in ('radio-on','radio-off'):
        args=[NM,'radio','wifi','on' if action=='radio-on' else 'off']
    elif action=='disconnect':
        if system.command(NM,'-g','GENERAL.TYPE','device','show',value)!='wifi':return False
        args=[NM,'device','disconnect',value]
    elif action in ('profile','forget'):
        def prop(key):
            return system.command(NM,'-e','no','-g','connection.'+key,'connection','show','uuid',value)
        if prop('type') not in ('802-11-wireless','wifi'):return False
        if action=='forget' and prop('permissions').rstrip(':')!='user:adega-kiosk':return False
        args=[NM,'--wait','30','connection','delete' if action=='forget' else 'up','uuid',value]
    elif action=='wifi':
        return activate(value,password,save)
    else:
        return False
    return subprocess.run(args,timeout=35,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode==0


def wake_monitor():
    # Do not change global timeouts, lid policy, or critical battery actions.
    from .telemetry import battery
    if seat() and battery().get('ac') is True:
        system.command('/usr/bin/xset','dpms','force','on')
