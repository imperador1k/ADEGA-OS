"""Local development identity service; no desktop or network side effects."""
import hashlib
import hmac
import secrets
import sqlite3
import time
import threading
from contextlib import closing, contextmanager
from pathlib import Path

ITERATIONS = 600_000
SESSION_TTL = 8 * 3600
RESUME_GRACE = 30 * 24 * 3600
SCHEMA = Path(__file__).resolve().parents[1] / 'migrations' / '001_initial.sql'

class ApiError(Exception):
    def __init__(self, status, code, **details):
        super().__init__(code)
        self.status, self.code, self.details = status, code, details

def verifier(secret):
    return hashlib.sha256(secret.encode()).hexdigest()

def password_hash(password):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), ITERATIONS).hex()
    return f'pbkdf2_sha256${ITERATIONS}${salt}${digest}'

def verify_password(password, encoded):
    try:
        kind, rounds, salt, expected = encoded.split('$')
        if kind != 'pbkdf2_sha256' or int(rounds) != ITERATIONS:
            return False
        actual = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), int(rounds)).hex()
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False

class IdentityService:
    def __init__(self, path, clock=time.time):
        self.path, self.clock = Path(path), clock
        self.attempts = []
        self.lock = threading.Lock()
        self.dummy_hash = password_hash(secrets.token_urlsafe(32))

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(str(self.path), timeout=5)
        try:
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def bootstrap(self, owner_password, admin_password):
        if any(not isinstance(p, str) or not 12 <= len(p) <= 128 for p in (owner_password, admin_password)) or owner_password == admin_password:
            raise ValueError('Use distinct passwords, 12–128 characters.')
        # Exclusive creation; never overwrite any existing database.
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open('xb'):
            pass
        try:
            # Commit or rollback does not close a SQLite connection.
            with closing(sqlite3.connect(str(self.path))) as db, db:
                db.executescript(SCHEMA.read_text(encoding='utf-8'))
                db.executemany('INSERT INTO accounts VALUES (?,?,?,?,?,?)', [
                    ('owner','Owner','OWNER',password_hash(owner_password),'ACTIVE',int(self.clock())),
                    ('admin','Administrator','ADMIN',password_hash(admin_password),'ACTIVE',int(self.clock()))])
        except BaseException:
            self.path.unlink(missing_ok=True)
            raise

    def audit(self, db, actor, event, target=None, outcome='OK'):
        db.execute('INSERT INTO audit_events(actor_account_id,event_type,target_ref,outcome,occurred_at) VALUES (?,?,?,?,?)', (actor,event,target,outcome,int(self.clock())))

    def end_session(self, db, sid, state, reason, now):
        db.execute('UPDATE control_leases SET ended_at=?,end_reason=? WHERE session_id=? AND ended_at IS NULL', (now,reason,sid))
        db.execute("UPDATE sessions SET status=?,ended_at=?,reason=? WHERE id=? AND status='ACTIVE'", (state,now,reason,sid))

    def expire(self, db, now):
        for row in db.execute("SELECT id FROM sessions WHERE status='ACTIVE' AND expires_at<=?", (now,)).fetchall():
            self.end_session(db,row['id'],'EXPIRED','TIMEOUT',now)

    def login(self, data):
        if not isinstance(data, dict): raise ApiError(400,'INVALID_REQUEST')
        account, password = data.get('account'), data.get('password')
        label, device_id, credential = data.get('device_label'), data.get('device_id'), data.get('device_credential')
        expected = data.get('replace_session_id')
        if not all(isinstance(v,str) for v in (account,password)) or not 1<=len(password)<=128 or len(account)>32:
            raise ApiError(400,'INVALID_REQUEST')
        if device_id is None:
            if not isinstance(label,str) or not 1<=len(label.strip())<=60 or credential is not None: raise ApiError(400,'INVALID_DEVICE')
        elif not isinstance(device_id,str) or len(device_id)>128 or not isinstance(credential,str) or not 1<=len(credential)<=128:
            raise ApiError(400,'INVALID_DEVICE')
        if expected is not None and (not isinstance(expected,str) or len(expected)>128): raise ApiError(400,'INVALID_REQUEST')
        # Bounded global development limiter, not the final LAN security policy.
        with self.lock:
            t=time.monotonic(); self.attempts=[a for a in self.attempts if t-a<60]
            if len(self.attempts)>=10: raise ApiError(429,'RATE_LIMITED')
            self.attempts.append(t)
        # Read and verify outside write transaction; check snapshot again inside.
        with self.transaction() as db:
            row=db.execute('SELECT * FROM accounts WHERE id=?',(account,)).fetchone()
        valid=verify_password(password,row['password_hash'] if row else self.dummy_hash)
        if not valid or not row or row['status']!='ACTIVE': raise ApiError(401,'INVALID_CREDENTIALS')
        with self.transaction() as db:
            now=int(self.clock()); self.expire(db,now)
            fresh=db.execute('SELECT * FROM accounts WHERE id=?',(account,)).fetchone()
            if not fresh or fresh['status']!='ACTIVE' or fresh['password_hash']!=row['password_hash']: raise ApiError(401,'INVALID_CREDENTIALS')
            if device_id is not None:
                device=db.execute('SELECT * FROM devices WHERE id=? AND account_id=? AND revoked_at IS NULL',(device_id,account)).fetchone()
                if not device or not hmac.compare_digest(device['credential_verifier'],verifier(credential)): raise ApiError(401,'INVALID_DEVICE')
            active=db.execute("SELECT id,device_id FROM sessions WHERE account_id=? AND status='ACTIVE'",(account,)).fetchone()
            # Any existing session requires deliberate confirmation; stale confirmation cannot revoke a newer session.
            if active and active['id']!=expected: raise ApiError(409,'SESSION_ACTIVE',active_session_id=active['id'])
            if expected is not None and not active: raise ApiError(409,'SESSION_CHANGED')
            if active: self.end_session(db,active['id'],'REVOKED','DEVICE_SWITCH',now)
            new_credential=None
            if device_id is None:
                device_id=secrets.token_hex(16); new_credential=secrets.token_urlsafe(32)
                db.execute('INSERT INTO devices VALUES (?,?,?,?,?,NULL)',(device_id,account,label.strip(),verifier(new_credential),now))
            sid=secrets.token_hex(16); token=secrets.token_urlsafe(32)
            db.execute("INSERT INTO sessions VALUES (?,?,?,NULL,?,'ACTIVE',?,?,NULL,NULL)",(sid,account,device_id,verifier(token),now,now+SESSION_TTL))
            self.audit(db,account,'SESSION_SWITCH' if active else 'LOGIN',sid)
            result={'session_id':sid,'access_token':token,'expires_at':now+SESSION_TTL,'device_id':device_id,'role':fresh['role'],'display_name':fresh['display_name']}
            if new_credential: result['device_credential']=new_credential
            return result

    def resume(self, data):
        """Renew only the most recent, naturally expired session of a trusted device.

        A revoked/signed-out session cannot be resurrected. Never take over
        another device automatically. The old token and device secret are both required.
        """
        if not isinstance(data, dict): raise ApiError(400,'INVALID_REQUEST')
        sid, token, device_id, credential = (data.get(k) for k in ('session_id','access_token','device_id','device_credential'))
        if not all(isinstance(v,str) and 1<=len(v)<=128 for v in (sid,token,device_id,credential)):
            raise ApiError(400,'INVALID_REQUEST')
        with self.transaction() as db:
            now=int(self.clock())
            row=db.execute("""SELECT s.*, s.rowid AS sequence, a.role, a.display_name,
                a.status AS account_status, d.credential_verifier, d.revoked_at
                FROM sessions s JOIN accounts a ON a.id=s.account_id
                JOIN devices d ON d.id=s.device_id AND d.account_id=a.id
                WHERE s.id=? AND s.device_id=?""",(sid,device_id)).fetchone()
            if (not row or row['account_status']!='ACTIVE' or row['revoked_at'] is not None
                or not hmac.compare_digest(row['token_verifier'],verifier(token))
                or not hmac.compare_digest(row['credential_verifier'],verifier(credential))
                or row['status'] not in ('ACTIVE','EXPIRED')
                or not row['expires_at']<=now<row['expires_at']+RESUME_GRACE):
                raise ApiError(401,'RESUME_DENIED')
            if db.execute('SELECT 1 FROM sessions WHERE account_id=? AND rowid>? LIMIT 1', (row['account_id'],row['sequence'])).fetchone():
                raise ApiError(401,'RESUME_DENIED')
            self.expire(db,now)
            if db.execute("SELECT 1 FROM sessions WHERE account_id=? AND status='ACTIVE'",(row['account_id'],)).fetchone():
                raise ApiError(401,'RESUME_DENIED')
            new_sid=secrets.token_hex(16); new_token=secrets.token_urlsafe(32)
            new_credential=secrets.token_urlsafe(32)
            db.execute('UPDATE devices SET credential_verifier=? WHERE id=?',(verifier(new_credential),device_id))
            db.execute("INSERT INTO sessions VALUES (?,?,?,NULL,?,'ACTIVE',?,?,NULL,NULL)", (new_sid,row['account_id'],device_id,verifier(new_token),now,now+SESSION_TTL))
            self.audit(db,row['account_id'],'SESSION_RESUME',new_sid)
            return {'session_id':new_sid,'access_token':new_token,'expires_at':now+SESSION_TTL,
                'device_id':device_id,'device_credential':new_credential,'role':row['role'],'display_name':row['display_name']}

    def authenticated(self, db, token):
        if not isinstance(token,str) or not 1<=len(token)<=128: raise ApiError(401,'UNAUTHENTICATED')
        row=db.execute('''SELECT s.*, a.role, a.display_name FROM sessions s JOIN accounts a ON a.id=s.account_id JOIN devices d ON d.id=s.device_id AND d.account_id=a.id WHERE s.token_verifier=? AND s.status='ACTIVE' AND s.expires_at>? AND a.status='ACTIVE' AND d.revoked_at IS NULL''',(verifier(token),int(self.clock()))).fetchone()
        if not row: raise ApiError(401,'UNAUTHENTICATED')
        return row

    def me(self,token):
        with self.transaction() as db:
            row=self.authenticated(db,token)
            return {k:row[k] for k in ('account_id','device_id','role','display_name','expires_at')} | {'session_id':row['id']}

    def logout(self,token):
        with self.transaction() as db:
            row=self.authenticated(db,token)
            self.end_session(db,row['id'],'SIGNED_OUT','LOGOUT',int(self.clock()))
            self.audit(db,row['account_id'],'LOGOUT',row['id'])

    def audit_history(self,token):
        with self.transaction() as db:
            row=self.authenticated(db,token)
            if row['role']!='OWNER': raise ApiError(403,'FORBIDDEN')
            return [dict(r) for r in db.execute('SELECT * FROM audit_events ORDER BY id DESC LIMIT 100')]
