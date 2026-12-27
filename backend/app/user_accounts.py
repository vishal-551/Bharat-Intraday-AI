"""Multi-user accounts and tenant-scoped saved workspaces.

Requires APP_SESSION_SECRET (32+ chars) for signed sessions. Passwords use PBKDF2.
MongoDB Atlas is preferred; local SQLite fallback is not durable on ephemeral hosts.
"""
from __future__ import annotations
import base64, hashlib, hmac, json, os, secrets, sqlite3, time
from pathlib import Path
from threading import Lock
from .learning_memory import _mongo

_lock=Lock()


def _secret():
    value=os.getenv("APP_SESSION_SECRET","")
    if len(value)<32:
        raise RuntimeError("APP_SESSION_SECRET must be configured with at least 32 characters")
    return value.encode()


def _b64(data:bytes)->str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(value:str)->bytes:
    return base64.urlsafe_b64decode(value+"="*((4-len(value)%4)%4))


def _db():
    path=Path(os.getenv("LEARNING_DB_PATH","./data/learning_memory.sqlite3"))
    path.parent.mkdir(parents=True,exist_ok=True)
    conn=sqlite3.connect(path,timeout=10)
    conn.execute("CREATE TABLE IF NOT EXISTS app_users (id TEXT PRIMARY KEY,email TEXT UNIQUE NOT NULL,password_hash TEXT NOT NULL,created_at INTEGER NOT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS user_workspaces (id TEXT PRIMARY KEY,user_id TEXT NOT NULL,name TEXT NOT NULL,payload TEXT NOT NULL,updated_at INTEGER NOT NULL)")
    conn.commit()
    return conn


def _hash_password(password:str,salt:bytes|None=None)->str:
    salt=salt or secrets.token_bytes(16)
    digest=hashlib.pbkdf2_hmac("sha256",password.encode(),salt,310000)
    return _b64(salt)+":"+_b64(digest)


def _verify_password(password:str,stored:str)->bool:
    try:
        salt,digest=stored.split(":",1)
        actual=hashlib.pbkdf2_hmac("sha256",password.encode(),_unb64(salt),310000)
        return hmac.compare_digest(actual,_unb64(digest))
    except Exception:
        return False


def register(email:str,password:str)->dict:
    email=email.strip().lower()
    if len(email)>254 or "@" not in email or email.startswith("@") or email.endswith("@"):
        raise ValueError("Enter a valid email address")
    if len(password)<12 or len(password)>128:
        raise ValueError("Password must be 12–128 characters")
    user={"id":secrets.token_urlsafe(18),"email":email,"password_hash":_hash_password(password),"created_at":int(time.time())}
    db=_mongo()
    if db is not None:
        try:
            db.app_users.create_index("email",unique=True)
            db.app_users.insert_one(user)
        except Exception as exc:
            if type(exc).__name__=="DuplicateKeyError": raise ValueError("An account with this email already exists")
            raise RuntimeError("Account storage unavailable") from exc
    else:
        conn=_db()
        try: conn.execute("INSERT INTO app_users VALUES(?,?,?,?)",(user["id"],email,user["password_hash"],user["created_at"]));conn.commit()
        except sqlite3.IntegrityError as exc: raise ValueError("An account with this email already exists") from exc
        finally: conn.close()
    return {"id":user["id"],"email":email,"created_at":user["created_at"]}


def authenticate(email:str,password:str)->dict|None:
    email=email.strip().lower();db=_mongo()
    if db is not None: user=db.app_users.find_one({"email":email})
    else:
        conn=_db()
        try:
            row=conn.execute("SELECT id,email,password_hash,created_at FROM app_users WHERE email=?",(email,)).fetchone()
            user={"id":row[0],"email":row[1],"password_hash":row[2],"created_at":row[3]} if row else None
        finally: conn.close()
    if not user or not _verify_password(password,user.get("password_hash","")): return None
    return {"id":user["id"],"email":user["email"],"created_at":user["created_at"]}


def issue_token(user:dict)->str:
    now=int(time.time());payload={"sub":user["id"],"email":user["email"],"iat":now,"exp":now+43200}
    body=_b64(json.dumps(payload,separators=(",",":")).encode())
    signature=_b64(hmac.new(_secret(),body.encode(),hashlib.sha256).digest())
    return body+"."+signature


def verify_token(token:str)->dict:
    try:
        body,signature=token.split(".",1)
        expected=_b64(hmac.new(_secret(),body.encode(),hashlib.sha256).digest())
        if not hmac.compare_digest(signature,expected): raise ValueError
        payload=json.loads(_unb64(body))
        if int(payload["exp"])<int(time.time()): raise ValueError
        return {"id":payload["sub"],"email":payload["email"]}
    except RuntimeError: raise
    except Exception as exc: raise ValueError("Invalid or expired session") from exc


def save_workspace(user_id:str,name:str,payload:dict)->dict:
    if not name.strip() or len(name)>80: raise ValueError("Workspace name must be 1–80 characters")
    if len(json.dumps(payload,default=str))>20000: raise ValueError("Workspace payload is too large")
    item={"id":secrets.token_urlsafe(12),"user_id":user_id,"name":name.strip(),"payload":payload,"updated_at":int(time.time())}
    db=_mongo()
    if db is not None:
        db.user_workspaces.create_index([("user_id",1),("updated_at",-1)])
        db.user_workspaces.insert_one(item)
    else:
        conn=_db()
        try: conn.execute("INSERT INTO user_workspaces VALUES(?,?,?,?,?)",(item["id"],user_id,item["name"],json.dumps(payload),item["updated_at"]));conn.commit()
        finally: conn.close()
    return {k:v for k,v in item.items() if k!="user_id"}


def list_workspaces(user_id:str)->list:
    db=_mongo()
    if db is not None:
        return [{k:v for k,v in x.items() if k not in {"_id","user_id"}} for x in db.user_workspaces.find({"user_id":user_id}).sort("updated_at",-1).limit(50)]
    conn=_db()
    try:
        rows=conn.execute("SELECT id,name,payload,updated_at FROM user_workspaces WHERE user_id=? ORDER BY updated_at DESC LIMIT 50",(user_id,)).fetchall()
        return [{"id":x[0],"name":x[1],"payload":json.loads(x[2]),"updated_at":x[3]} for x in rows]
    finally: conn.close()


def get_chart_preferences(user_id:str)->dict:
    db=_mongo()
    if db is not None:
        item=db.user_chart_preferences.find_one({"user_id":user_id})
        return (item or {}).get("payload",{})
    conn=_db()
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS user_chart_preferences (user_id TEXT PRIMARY KEY,payload TEXT NOT NULL,updated_at INTEGER NOT NULL)")
        row=conn.execute("SELECT payload FROM user_chart_preferences WHERE user_id=?",(user_id,)).fetchone()
        return json.loads(row[0]) if row else {}
    finally: conn.close()


def save_chart_preferences(user_id:str,payload:dict)->dict:
    encoded=json.dumps(payload,separators=(",",":"),default=str)
    if len(encoded)>50000: raise ValueError("Chart preferences payload is too large")
    now=int(time.time());db=_mongo()
    if db is not None:
        db.user_chart_preferences.create_index("user_id",unique=True)
        db.user_chart_preferences.update_one({"user_id":user_id},{"$set":{"payload":payload,"updated_at":now}},upsert=True)
    else:
        conn=_db()
        try:
            conn.execute("CREATE TABLE IF NOT EXISTS user_chart_preferences (user_id TEXT PRIMARY KEY,payload TEXT NOT NULL,updated_at INTEGER NOT NULL)")
            conn.execute("INSERT INTO user_chart_preferences(user_id,payload,updated_at) VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET payload=excluded.payload,updated_at=excluded.updated_at",(user_id,encoded,now));conn.commit()
        finally: conn.close()
    return {"saved":True,"updated_at":now}
