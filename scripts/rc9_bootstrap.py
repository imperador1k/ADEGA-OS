"""One-time root boundary. Never invoked by the update agent."""
import hashlib,json,os,pwd,sys,tempfile
from pathlib import Path
from stat import S_ISDIR,S_ISREG

KIOSK=Path('/opt/adega-kiosk-pilot')
BASE=Path('/opt/adega-update')
SOURCE=Path(__file__).resolve().parent
SHIM=b"""#!/usr/bin/python
import os,sys,runpy
from pathlib import Path
if os.getuid()==0:raise SystemExit(1)
root=Path('/opt/adega-update/runtime/current/tv').resolve(strict=True)
sys.path.insert(0,str(root))
sys.dont_write_bytecode=True
runpy.run_path(str(root/'launcher.py'),run_name='__main__')
"""

def require(value):
    if not value:raise SystemExit('Estado inesperado. Preserva a instalação e verifica as revisões e permissões.')

def secure(path,directory=False):
    st=path.lstat()
    require(st.st_uid==0 and not st.st_mode&0o022 and (S_ISDIR if directory else S_ISREG)(st.st_mode))

def replace(path,data):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        f.write(data)
        f.flush()
        os.fchmod(f.fileno(),0o755)
        os.fsync(f.fileno())
    os.replace(f.name,path)

def main(action):
    require(os.getuid()==0)
    secure(KIOSK.parent,True)
    secure(KIOSK,True)
    secure(KIOSK/'adega_ui',True)
    manifest=json.loads((SOURCE/'rc8-base.json').read_text())
    target=KIOSK/'launcher.py'
    backup=BASE/'original.py'
    for k,digest in manifest.items():
        p=KIOSK/k
        secure(p)
        require(p.resolve()==p)
        if p==target and p.read_bytes()==SHIM:continue
        require(hashlib.sha256(p.read_bytes()).hexdigest()==digest)
    if action=='check':return
    if action=='prepare' and not BASE.exists():
        BASE.mkdir(mode=0o755)
        BASE.chmod(0o755)
        require(target.read_bytes()!=SHIM)
        replace(backup,target.read_bytes())
        runtime=BASE/'runtime'
        runtime.mkdir(mode=0o711)
        runtime.chmod(0o711)
        user=pwd.getpwnam('imperador1k')
        os.chown(runtime,user.pw_uid,user.pw_gid)
    secure(BASE,True)
    secure(backup)
    require(hashlib.sha256(backup.read_bytes()).hexdigest()==manifest['launcher.py'])
    if action=='prepare':return
    if action=='verify':
        require(target.read_bytes()==SHIM)
        return
    require(not any(p.stat().st_uid==pwd.getpwnam('adega-kiosk').pw_uid for p in Path('/proc').glob('[0-9]*') if p.exists()))
    if action=='enable':
        require((BASE/'runtime/current/tv/launcher.py').is_file())
        replace(target,SHIM)
    elif action=='disable':
        replace(target,backup.read_bytes())
    else:require(False)

if __name__=='__main__':
    main(sys.argv[1])
    print('Base GTK verificada.')
