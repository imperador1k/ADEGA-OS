#!/usr/bin/python -I
"""After Hours incremental update. No service/policy or boot changes."""
import argparse
import fcntl
import os
from pathlib import Path
import runpy
import tempfile
import time

D = runpy.run_path(str(Path(__file__).resolve().with_name('deploy.py')))
BASE = {'adega_ui/screen.py': 'ff799925144109d04cf7088e2209a0cd5db6c9fb46f23747209dd85a502687ee', 'adega_ui/theme.css': 'c86ea041834de1974f350c5a9376d68f61748c129b698128c9f49e3b1616adab'}
NEW = ('adega_ui/afterhours.py',)
require, verify, protected = (D[k] for k in ('require','verify','protected'))

def replace(path,data):
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        stage = Path(tmp)/'file'
        D['write'](stage,data)
        os.replace(stage,path)

def apply(root, action, owner=0):
    base, new = BASE, NEW
    upgrade = root/'.integration-backup'
    if upgrade.exists() or (action in ('check','install') and (root/'adega_ui/afterhours.py').exists()):
        files=D['manifest']()
        base={k:files[k] for k in ('adega_ui/screen.py','adega_ui/theme.css')}
        base['adega_ui/afterhours.py']='057db1d5c7407827730d3480d5f7d89ed997f84d69ec1d0533b9b03e683d6db2'
        new=()
        backup=upgrade
    else:
        backup=root/'.after-hours-backup'
    files = D['manifest']()
    target = {key:files[key] for key in (*base,*new)}
    protected(root,True,owner)
    protected(root/'adega_ui',True,owner)
    # Require the actual iOS bridge and UI imports. A missing module would
    # prevent the whole launcher starting. Never block recovery on these files.
    if action != 'rollback':
        dependencies = ('catalog.py', 'system.py', 'widgets.py', 'picker.py', 'web_connect.py')
        verify(root, {k: files[k] for k in ('adega_ui/'+name for name in dependencies)}, owner)
    if action in ('check','install'):
        verify(root,base,owner)
        require(not os.path.lexists(backup),'Já existe uma cópia After Hours.')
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
        backup.rename(root/('.after-hours-restored-'+str(time.time_ns())))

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
    print('ADEGA After Hours · OK')
