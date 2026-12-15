"""Incremental, offline upgrade of the cinematic UI. Never runs as the kiosk."""
import argparse
import fcntl
import os
from pathlib import Path
import runpy
import tempfile
import time

D = runpy.run_path(str(Path(__file__).resolve().with_name('deploy.py')))
BASE = {'adega_ui/screen.py':'f2b221fb5ae4adb77c5d84955a507c7d18cb6e2668cc9352a1025f7b61784df3',
        'adega_ui/theme.css':'41eeadaa81a07113aa2fe2c243c964a8e64c91e6395a7aba6a6217f7fc4e7d4d'}
NEW = ('adega_ui/approval.py','adega_ui/settings.py','adega_ui/system.py','adega_ui/assets/art/settings.svg')
require, verify, protected = (D[key] for key in ('require','verify','protected'))


def replace(path, data):
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        stage = Path(tmp)/'file'
        D['write'](stage,data)
        os.replace(stage,path)


def apply(root, action, owner=0):
    backup = root/'.connect-backup'
    files = D['manifest']()
    target = {key:files[key] for key in (*BASE,*NEW)}
    protected(root,True,owner)
    protected(root/'adega_ui',True,owner)
    protected(root/'adega_ui/assets',True,owner)
    protected(root/'adega_ui/assets/art',True,owner)
    if action in ('check','install'):
        verify(root,BASE,owner)
        require(not os.path.lexists(backup),'Já existe uma cópia Connect.')
        for key in NEW:
            require(not os.path.lexists(root/key),'Ficheiro novo já existe.')
        source = D['payload'](target)
        if action == 'check':
            return
        (backup/'adega_ui').mkdir(parents=True,mode=0o700)
        for key in BASE:
            D['write'](backup/key,(root/key).read_bytes())
        verify(backup,BASE,owner)
        try:
            for key in (*NEW,*BASE):
                replace(root/key,source[key])
            verify(root,target,owner)
        except Exception:
            apply(root,'rollback',owner)
            raise
    else:
        verify(backup,BASE,owner)
        if action == 'verify':
            verify(root,target,owner)
            return
        require(action == 'rollback','Operação inválida')
        for key in target:
            path = root/key
            if key in NEW and not os.path.lexists(path):
                continue
            protected(path,False,owner)
            require(D['digest'](path.read_bytes()) in (target[key],BASE.get(key)), 'Alteração local: '+key)
        for key in BASE:
            replace(root/key,(backup/key).read_bytes())
        for key in NEW:
            (root/key).unlink(missing_ok=True)
        verify(root,BASE,owner)
        backup.rename(root/('.connect-restored-'+str(time.time_ns())))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action',choices=['check','install','verify','rollback'])
    action = parser.parse_args().action
    require(os.getuid()==0,'Usar a conta de manutenção com sudo.')
    root = D['TARGET']
    protected(root.parent,True)
    protected(root,True)
    fd = os.open(root,os.O_DIRECTORY|os.O_NOFOLLOW)
    fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    if action in ('install','rollback'):
        D['offline']()
    apply(root,action)
    print('ADEGA Connect · OK')
