"""Install only the reviewed rule. Never overwrite another policy."""
from pathlib import Path
import hashlib, os, stat, sys, tempfile

RULE='48-adega-rc8.rules'
SHA='76e9ebe57e400c02c92d9d58f6f4fab117e7e0723ba444ce2deb831847982538'

def require(ok):
    if not ok: raise SystemExit('Política em conflito ou permissões incorretas. Operação interrompida.')

def manage(action,folder,uid):
    info=folder.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid==uid and not info.st_mode & 0o022)
    path=folder/RULE
    data=Path(__file__).with_name(RULE).read_bytes()
    require(hashlib.sha256(data).hexdigest()==SHA)
    if action in ('check','install'):
        require(not os.path.lexists(path))
        if action=='check':return
        with tempfile.NamedTemporaryFile(dir=folder) as temp:
            temp.write(data)
            temp.flush()
            os.fchmod(temp.fileno(),0o644)
            os.fsync(temp.fileno())
            os.link(temp.name,path)
    info=path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid==uid and info.st_mode & 0o7777==0o644 and path.read_bytes()==data)
    if action=='rollback':
        path.unlink()

if __name__=='__main__':
    require(os.getuid()==0 and len(sys.argv)==2 and sys.argv[1] in ('check','install','verify','rollback'))
    manage(sys.argv[1],Path('/etc/polkit-1/rules.d'),0)
    print('Política RC8 · OK')
