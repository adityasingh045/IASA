"""IASA foundation. No project or LLM network execution is enabled."""
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request, Response, Depends
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

ROOT = Path(__file__).parent
DB = os.environ.get('IASA_DB', str(ROOT / 'iasa.sqlite3'))
app = FastAPI(title='IASA Foundation', version='0.1.0')

def now(): return datetime.now(timezone.utc).isoformat()
def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA foreign_keys=ON')
    return c

def init_db():
    with db() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL, password TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, user_id TEXT REFERENCES users(id), expires REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS workspaces(id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS members(workspace_id TEXT REFERENCES workspaces(id), user_id TEXT REFERENCES users(id), role TEXT NOT NULL, PRIMARY KEY(workspace_id,user_id));
        CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY, workspace_id TEXT REFERENCES workspaces(id), name TEXT NOT NULL, description TEXT NOT NULL, created TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS messages(id TEXT PRIMARY KEY, workspace_id TEXT REFERENCES workspaces(id), user_id TEXT REFERENCES users(id), role TEXT NOT NULL, content TEXT NOT NULL, created TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS activity(id TEXT PRIMARY KEY, workspace_id TEXT REFERENCES workspaces(id), actor TEXT NOT NULL, event TEXT NOT NULL, created TEXT NOT NULL);
        ''')
init_db()

def audit(c,w,u,event): c.execute('INSERT INTO activity VALUES(?,?,?,?,?)',(secrets.token_hex(12),w,u,event,now()))
def defaults(c,w):
    for name,desc in [('Campus Guardian','Campus safety and incident monitoring'),('DietSense','Meals, nutrition and grocery assistance')]:
        c.execute('INSERT INTO projects VALUES(?,?,?,?,?)',(secrets.token_hex(12),w,name,desc,now()))

def password_hash(p,salt=None):
    salt=salt or secrets.token_hex(16)
    return salt+':'+hashlib.scrypt(p.encode(),salt=salt.encode(),n=16384,r=8,p=1).hex()

def user(req: Request):
    token=req.cookies.get('iasa_session','')
    import time
    with db() as c:
        row=c.execute('SELECT u.id,u.name,u.email FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.expires>?',(hashlib.sha256(token.encode()).hexdigest(),time.time())).fetchone()
    if not row: raise HTTPException(401,'Sign in required')
    if req.method not in ('GET','HEAD','OPTIONS') and req.headers.get('x-iasa-request')!='1': raise HTTPException(403,'Missing request protection header')
    return dict(row)

def access(c,w,u,owner=False):
    r=c.execute('SELECT role FROM members WHERE workspace_id=? AND user_id=?',(w,u['id'])).fetchone()
    if not r: raise HTTPException(404,'Workspace not found')
    if owner and r['role']!='owner': raise HTTPException(403,'Owner permission required')
    return r['role']

class Credentials(BaseModel):
    email: str = Field(min_length=3,max_length=254)
    password: str = Field(min_length=12,max_length=256)
    name: str = Field(default='Member',min_length=1,max_length=80)
class Workspace(BaseModel):
    name: str = Field(min_length=1,max_length=80)
class Member(BaseModel):
    email: str = Field(min_length=3,max_length=254)
class Project(BaseModel):
    name: str = Field(min_length=1,max_length=80)
    description: str = Field(default='',max_length=500)
class Message(BaseModel):
    content: str = Field(min_length=1,max_length=4000)

# Small, in-process authentication throttle; distributed rate limiting is a production prerequisite.
ATTEMPTS={}
def throttle(req):
    import time
    key=req.client.host if req.client else 'unknown'
    t=time.time(); recent=[x for x in ATTEMPTS.get(key,[]) if t-x<60]
    if len(recent)>=20: raise HTTPException(429,'Too many attempts. Wait one minute.')
    ATTEMPTS[key]=recent+[t]

def session(c,uid,response):
    import time
    token=secrets.token_urlsafe(32)
    c.execute('INSERT INTO sessions VALUES(?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),uid,time.time()+43200))
    response.set_cookie('iasa_session',token,httponly=True,samesite='strict',secure=os.getenv('IASA_SECURE_COOKIE','0')=='1',max_age=43200)

@app.post('/api/v1/auth/register')
def register(data: Credentials, req: Request, response: Response):
    throttle(req)
    uid=secrets.token_hex(12); w=secrets.token_hex(12)
    with db() as c:
        try: c.execute('INSERT INTO users VALUES(?,?,?,?)',(uid,data.name.strip(),data.email.strip().lower(),password_hash(data.password)))
        except sqlite3.IntegrityError: raise HTTPException(409,'Account cannot be created with this email')
        c.execute('INSERT INTO workspaces VALUES(?,?,?)',(w,'Personal workspace','private'))
        c.execute('INSERT INTO members VALUES(?,?,?)',(w,uid,'owner'))
        defaults(c,w); audit(c,w,uid,'Account and private workspace created'); session(c,uid,response)
    return {'id':uid,'name':data.name,'email':data.email.strip().lower()}

@app.post('/api/v1/auth/login')
def login(data: Credentials, req: Request, response: Response):
    throttle(req)
    with db() as c:
        row=c.execute('SELECT * FROM users WHERE email=?',(data.email.strip().lower(),)).fetchone()
        if not row or not hmac.compare_digest(row['password'],password_hash(data.password,row['password'].split(':')[0])): raise HTTPException(401,'Invalid email or password')
        session(c,row['id'],response)
    return {'id':row['id'],'name':row['name'],'email':row['email']}

@app.post('/api/v1/auth/logout')
def logout(req:Request,response:Response,u=Depends(user)):
    with db() as c: c.execute('DELETE FROM sessions WHERE token=?',(hashlib.sha256(req.cookies.get('iasa_session','').encode()).hexdigest(),))
    response.delete_cookie('iasa_session'); return {'ok':True}
@app.get('/api/v1/me')
def me(u=Depends(user)): return u
@app.get('/api/v1/workspaces')
def workspaces(u=Depends(user)):
    with db() as c: return [dict(r) for r in c.execute('SELECT w.*,m.role FROM workspaces w JOIN members m ON w.id=m.workspace_id WHERE m.user_id=?',(u['id'],))]
@app.post('/api/v1/workspaces')
def create_workspace(data:Workspace,u=Depends(user)):
    w=secrets.token_hex(12)
    with db() as c:
        c.execute('INSERT INTO workspaces VALUES(?,?,?)',(w,data.name.strip(),'shared')); c.execute('INSERT INTO members VALUES(?,?,?)',(w,u['id'],'owner')); defaults(c,w); audit(c,w,u['id'],'Shared workspace created')
    return {'id':w}
@app.post('/api/v1/workspaces/{w}/members')
def add_member(w:str,data:Member,u=Depends(user)):
    with db() as c:
        access(c,w,u,True)
        workspace=c.execute('SELECT kind FROM workspaces WHERE id=?',(w,)).fetchone()
        if workspace['kind']!='shared': raise HTTPException(403,'Private workspaces cannot have additional members')
        member=c.execute('SELECT id FROM users WHERE email=?',(data.email.strip().lower(),)).fetchone()
        if not member: raise HTTPException(404,'Ask this person to create an account first')
        c.execute('INSERT OR IGNORE INTO members VALUES(?,?,?)',(w,member['id'],'member')); audit(c,w,u['id'],'Workspace access granted to registered member')
    return {'ok':True}

@app.get('/api/v1/workspaces/{w}/projects')
def projects(w:str,u=Depends(user)):
    with db() as c:
        access(c,w,u)
        return [dict(r)|{'status':'not_configured','last_checked':None,'tools':[],'reason':'Source/API audit and adapter configuration required. No connection attempted.'} for r in c.execute('SELECT * FROM projects WHERE workspace_id=? ORDER BY created,name',(w,))]
@app.post('/api/v1/workspaces/{w}/projects')
def create_project(w:str,data:Project,u=Depends(user)):
    pid=secrets.token_hex(12)
    with db() as c:
        access(c,w,u,True); c.execute('INSERT INTO projects VALUES(?,?,?,?,?)',(pid,w,data.name.strip(),data.description,now())); audit(c,w,u['id'],'Project registered: '+data.name)
    return {'id':pid,'status':'not_configured'}
@app.get('/api/v1/workspaces/{w}/activity')
def activity(w:str,u=Depends(user)):
    with db() as c:
        access(c,w,u); return [dict(r) for r in c.execute('SELECT a.*,u.name AS actor_name FROM activity a JOIN users u ON a.actor=u.id WHERE workspace_id=? ORDER BY created DESC LIMIT 100',(w,))]
@app.get('/api/v1/workspaces/{w}/messages')
def messages(w:str,u=Depends(user)):
    with db() as c:
        access(c,w,u); return [dict(r) for r in c.execute('SELECT * FROM (SELECT * FROM messages WHERE workspace_id=? ORDER BY created DESC LIMIT 200) ORDER BY created',(w,))]
@app.post('/api/v1/workspaces/{w}/messages')
def send(w:str,data:Message,u=Depends(user)):
    reply='This is the IASA foundation, not an AI-generated answer. No LLM provider or live project connectors are configured. Your message is saved in this workspace. You can register projects and manage workspace membership; project queries and actions are unavailable until verified adapters are installed.'
    with db() as c:
        access(c,w,u)
        for role,content in [('user',data.content),('system',reply)]: c.execute('INSERT INTO messages VALUES(?,?,?,?,?,?)',(secrets.token_hex(12),w,u['id'],role,content,now()))
        audit(c,w,u['id'],'Message saved; no model or project tool executed')
    return {'content':reply,'source':'foundation_system','tools_executed':[]}
@app.get('/api/v1/capabilities')
def capabilities(u=Depends(user)):
    return {'version':'0.1.0','llm':'not_configured','voice':'not_implemented','memory':'not_implemented','approvals':'not_implemented','project_execution':'disabled','storage':'SQLite','authentication':'local_sessions'}
@app.middleware('http')
async def headers(request,call_next):
    r=await call_next(request)
    r.headers['X-Content-Type-Options']='nosniff'
    r.headers['Referrer-Policy']='no-referrer'
    r.headers['Cache-Control']='no-store'
    r.headers['Content-Security-Policy']="default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'"
    return r
@app.get('/')
def home(): return FileResponse(ROOT/'static'/'index.html')
