#!/usr/bin/python -I
"""RC8 incremental update. No service/policy or boot changes."""
import argparse
import fcntl
import os
from pathlib import Path
import runpy
import tempfile
import time

D = runpy.run_path(str(Path(__file__).resolve().with_name('deploy.py')))
BASE = {'adega_ui/screen.py': 'e25af742483d5d9ba00213801837362830975e5301d286cb079ad3684edc6cf0', 'adega_ui/settings.py': '78c50a4ca0c2b727ffbb476e9f321ed118e519709b22d5942695ace791f4075e', 'adega_ui/approval.py': 'd9f783992833fe7ff93abda82049b6ae679ad502e833246b5621c67bf35eda4f', 'adega_ui/theme.css': 'b7a191e45ee9b4924fe184a91e495590f60cbc493ac253c19263ef02f18a2673'}
PARTY = {'adega_ui/screen.py': 'eb7cce92a033ec8d3d5ed0eb9e411e58a9976e7cb120a51201060fcaddb960f7', 'adega_ui/afterhours.py': '835df4385d4f6906a25e46eb1e8717f6ef9e27c6ec1ac3b50e574493468b10cb'}
NEW = ('adega_ui/telemetry.py','adega_ui/status_bar.py')
require, verify, protected = (D[k] for k in ('require','verify','protected'))

def replace(path,data):
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        stage = Path(tmp)/'file'
        D['write'](stage,data)
        os.replace(stage,path)

def apply(root, action, owner=0):
    rc7={'adega_ui/afterhours.py': '4d9b002a134ddd0eb9d128ac08543a53b53bee8eb255bef62aa41d2f9d37cc95', 'adega_ui/display_trial.py': '5be32d949a5418d29dd65d97bc2ed9bb6657f11da0488d64e91538390e356eda', 'adega_ui/screen.py': '3cb203c9f8726a241afbd4498242858e8684ca82c1215be38a6dc65128eaad11', 'adega_ui/settings.py': '77b28cf691a6b41e129aeea41bf09ae3eb4316cbe4f2b952e9c3e78728841801'}
    backup=root/'.rc8-backup'
    new=('adega_ui/local.py',)
    source_root=backup if backup.exists() else root
    current=D['digest']((source_root/'adega_ui/screen.py').read_bytes())
    if current==BASE['adega_ui/screen.py']:
        base={**rc7,**BASE,'adega_ui/afterhours.py':PARTY['adega_ui/afterhours.py']}
        new+=NEW
    elif current==PARTY['adega_ui/screen.py']:
        base={**rc7,**PARTY}
    else:
        base=rc7
    files=D['manifest']()
    target = {key:files[key] for key in (*base,*new)}
    protected(root,True,owner)
    protected(root/'adega_ui',True,owner)
    if action!='rollback':
        verify(root,{k:v for k,v in files.items() if k not in target},owner)
    if action in ('check','install'):
        verify(root,base,owner)
        require(not os.path.lexists(backup),'Já existe uma cópia RC8.')
        for key in new:
            require(not os.path.lexists(root/key),'Ficheiro novo já existe.')
        source = D['payload'](target)
        if action == 'check':
            return
        (backup/'adega_ui').mkdir(parents=True,mode=0o700)
        for key in base:
            D['write'](backup/key,(root/key).read_bytes())
        verify(backup,base,owner)
        try:
            for key in (*new,*base):
                replace(root/key,source[key])
            verify(root,target,owner)
        except BaseException:
            apply(root,'rollback',owner)
            raise
    else:
        verify(backup,base,owner)
        if action == 'verify':
            verify(root,target,owner)
            return
        require(action=='rollback','Operação inválida')
        for key in target:
            path=root/key
            if key in new and not os.path.lexists(path):
                continue
            protected(path,False,owner)
            require(D['digest'](path.read_bytes()) in (target[key],base.get(key)), 'Alteração local: '+key)
        for key in base:
            replace(root/key,(backup/key).read_bytes())
        for key in new:
            (root/key).unlink(missing_ok=True)
        verify(root,base,owner)
        backup.rename(root/('.rc8-restored-'+str(time.time_ns())))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['check','install','verify','rollback'])
    args=parser.parse_args()
    require(os.getuid()==0,'Usar a conta de manutenção com sudo.')
    root=D['TARGET']
    protected(root.parent,True)
    protected(root,True)
    fd=os.open(root,os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if args.action in ('install','rollback'):
            D['offline']()
        apply(root,args.action)
    finally:
        os.close(fd)
    print('ADEGA RC8 · OK')
