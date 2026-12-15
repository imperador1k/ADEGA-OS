#!/usr/bin/python -I
"""Visual Polish incremental update. No service/policy or boot changes."""
import argparse
import fcntl
import os
from pathlib import Path
import runpy
import tempfile
import time

D = runpy.run_path(str(Path(__file__).resolve().with_name('deploy.py')))
BASE = {
    "adega_ui/settings.py": "e4110911ffb0f274139ed4ad9630aa468d737e549757e6d79a7164e88efba2e9",
    "adega_ui/theme.css": "92229f65fcaac65b25ffa39c40b09ecfa2f4399e20177abbdca3946b5e415c2e"
}
NEW = ('adega_ui/picker.py',)
require, verify, protected = (D[k] for k in ('require','verify','protected'))

def replace(path,data):
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        stage = Path(tmp)/'file'
        D['write'](stage,data)
        os.replace(stage,path)

def apply(root, action, owner=0):
    backup = root/'.visual-backup'
    files = D['manifest']()
    target = {key:files[key] for key in (*BASE,*NEW)}
    protected(root,True,owner)
    protected(root/'adega_ui',True,owner)
    # Refuse unexpected installed catalogue, even though we never replace it.
    if action in ('check','install'):
        verify(root,{'adega_ui/catalog.py':files['adega_ui/catalog.py']},owner)
        verify(root,BASE,owner)
        require(not os.path.lexists(backup),'Já existe uma cópia Visual Polish.')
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
        except BaseException:
            apply(root,'rollback',owner)
            raise
    else:
        verify(backup,BASE,owner)
        if action == 'verify':
            verify(root,target,owner)
            return
        require(action=='rollback','Operação inválida')
        for key in target:
            path=root/key
            if key in NEW and not os.path.lexists(path):
                continue
            protected(path,False,owner)
            require(D['digest'](path.read_bytes()) in (target[key],BASE.get(key)), 'Alteração local: '+key)
        for key in BASE:
            replace(root/key,(backup/key).read_bytes())
        for key in NEW:
            (root/key).unlink(missing_ok=True)
        verify(root,BASE,owner)
        backup.rename(root/('.visual-restored-'+str(time.time_ns())))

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
    print('ADEGA Visual Polish · OK')
