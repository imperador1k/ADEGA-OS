"""Owner-only journal summary. Do not select MESSAGE, command lines or environment."""
import argparse
import datetime as dt
import json
import os
import pwd
import subprocess

UNITS=('adega-kiosk-core','adega-kiosk-tls','adega-discovery','adega-remote-web')

def render(unit,raw):
    try:
        row=json.loads(raw)
        level=int(row['PRIORITY'])
        when=dt.datetime.fromtimestamp(int(row['__REALTIME_TIMESTAMP'])/1e6).astimezone()
        if unit not in UNITS or level not in range(5): return
        return f"{when:%Y-%m-%d %H:%M:%S%z} · {unit} · {'AVISO' if level==4 else 'ERRO'} · SYS-{level}"
    except (ValueError,TypeError,KeyError,OSError,OverflowError):
        return

if __name__=='__main__':
    if pwd.getpwuid(os.getuid()).pw_name!='imperador1k':
        raise SystemExit('Usa a conta de manutenção.')
    parser=argparse.ArgumentParser()
    parser.add_argument('--service',choices=UNITS)
    parser.add_argument('--errors',action='store_true')
    args=parser.parse_args()
    for unit in (args.service,) if args.service else UNITS:
        status=subprocess.run(['systemctl','--user','is-active','--quiet',unit],timeout=5)
        print(unit,'· ativo' if not status.returncode else '· sem confirmação')
        rows=subprocess.check_output(['journalctl','--user','-u',unit,'-b','-p',
            'err' if args.errors else 'warning','-n','16','-o','json',
            '--output-fields=PRIORITY','--no-pager'],timeout=8)
        for line in rows.splitlines():
            item=render(unit,line)
            if item:print(item)
    print('Confirma a sessão, o DNS e o certificado em Definições → ADEGA Connect.')
