"""Local browser app and password-protected Vercel demo; not production authentication."""
import os, sqlite3, secrets, hashlib, hmac, time, base64, binascii
from pathlib import Path
from html import escape
from contextlib import contextmanager
from fastapi import FastAPI, Request, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from ats_engine import analyze_resume
from career_tools import TASKS, career_task, portfolio_html
from studio_tools import TASKS as STUDIO_TASKS, run_task

CLOUD = os.getenv('VERCEL') == '1' or os.getenv('NEXUS_CLOUD') == '1'
DATA = Path('/tmp/nexus_ai/web') if CLOUD else Path.home()/'AI-Career-Assistant-Data'/'web'
DATA.mkdir(parents=True, exist_ok=True)
DB=DATA/'accounts.sqlite3'
@contextmanager
def db():
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row
    try:
        yield c; c.commit()
    finally: c.close()
with db() as c:
    c.executescript('''CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE, salt TEXT NOT NULL, password TEXT NOT NULL, role TEXT DEFAULT '', facts TEXT DEFAULT '', job TEXT DEFAULT '', requests INTEGER DEFAULT 0); CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, uid INTEGER NOT NULL, expires INTEGER NOT NULL);''')
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
def digest(password,salt): return hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=2**14,r=8,p=1).hex()
def current(req):
    token=req.cookies.get('nexus_session','')
    with db() as c: return c.execute('SELECT users.* FROM users JOIN sessions ON users.id=sessions.uid WHERE token=? AND expires>?',(token,int(time.time()))).fetchone()
def csrf(req): return hmac.new(req.cookies.get('nexus_session','').encode(),b'nexus-form',hashlib.sha256).hexdigest()
def protect(req,token):
    if not hmac.compare_digest(csrf(req),token): raise HTTPException(403,'Invalid form. Reload the page.')
def layout(title,body):
    return HTMLResponse('''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Nexus AI</title><style>body{font:16px system-ui;background:#f5f5f7;color:#202124;max-width:900px;margin:32px auto;padding:0 20px}header{display:flex;justify-content:space-between;align-items:center}section{background:white;padding:24px;border:1px solid #e1e4eb;border-radius:18px;margin:16px 0}input,textarea,select{box-sizing:border-box;width:100%;padding:12px;margin:7px 0 14px;border:1px solid #cbd2dc;border-radius:8px;font:inherit}button{background:#0069d9;color:white;border:0;border-radius:9px;padding:12px 18px;font:inherit;cursor:pointer;margin:4px}label{font-weight:600}p{line-height:1.6}pre{white-space:pre-wrap;overflow-wrap:anywhere}small{color:#526071}a{color:#005ab8}</style><header><strong>NEXUS AI / Browser edition</strong><small>'+('Private cloud demo — temporary data' if CLOUD else 'Local prototype')+'</small></header><h1>'''+escape(title)+'</h1>'+body+'</html>',headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"})
def hidden(req): return '<input type="hidden" name="token" value="'+csrf(req)+'">'
def login_page(msg=''):
    return layout('Your career workspace', '<p>'+escape(msg)+'</p><section><h2>Sign in or create an account</h2><p>Use a new password of at least 10 characters. '+('Demo only: accounts and data may disappear at any time or between requests. Use fictional sample data and a disposable password; do not enter real resumes.' if CLOUD else 'Accounts and resumes stay on this computer; data is not encrypted.')+'</p><form method="post" action="/auth"><label>Username</label><input name="username" required maxlength="40"><label>Password</label><input name="password" type="password" required maxlength="128"><button name="action" value="login">Sign in</button><button name="action" value="register">Create account</button></form></section>')
@app.middleware('http')
async def local_only(req,call_next):
    host = req.headers.get('host','')
    if CLOUD:
        password = os.getenv('NEXUS_DEMO_PASSWORD','')
        if len(password) < 24:
            return Response('Private demo disabled. Configure NEXUS_DEMO_PASSWORD (24+ random characters).',503,headers={'Cache-Control':'no-store'})
        try:
            scheme, encoded = req.headers.get('authorization','').split(' ',1)
            supplied = base64.b64decode(encoded,validate=True) if scheme.lower() == 'basic' else b''
        except (ValueError, binascii.Error):
            supplied = b''
        if not hmac.compare_digest(supplied, ('demo:'+password).encode()):
            return Response('Private demo: authentication required',401,headers={'WWW-Authenticate':'Basic realm="Nexus private demo", charset="UTF-8"','Cache-Control':'no-store'})
        if req.method == 'POST' and req.headers.get('origin') != 'https://'+host:
            return Response('Invalid origin',403)
    else:
        if host.split(':')[0] not in ('127.0.0.1','localhost'): return Response('Local access only',403)
        if req.method=='POST' and req.headers.get('origin') not in ('http://'+host,None): return Response('Invalid origin',403)
    response = await call_next(req)
    if CLOUD:
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Robots-Tag'] = 'noindex, nofollow'
    return response
@app.post('/auth')
def auth(req:Request,username:str=Form(...),password:str=Form(...),action:str=Form(...)):
    username=username.strip().casefold()
    if not 3<=len(username)<=40 or not 10<=len(password)<=128: return login_page('Use a username of 3–40 characters and password of 10–128 characters.')
    with db() as c:
        u=c.execute('SELECT * FROM users WHERE username=?',(username,)).fetchone()
        if action=='register':
            if u: return login_page('That username is unavailable.')
            salt=secrets.token_hex(16); uid=c.execute('INSERT INTO users(username,salt,password) VALUES(?,?,?)',(username,salt,digest(password,salt))).lastrowid
        else:
            if not u or not hmac.compare_digest(u['password'],digest(password,u['salt'])): return login_page('Incorrect username or password.')
            uid=u['id']
        token=secrets.token_urlsafe(32); c.execute('DELETE FROM sessions WHERE expires<?',(int(time.time()),)); c.execute('INSERT INTO sessions VALUES(?,?,?)',(token,uid,int(time.time())+28800))
    res=RedirectResponse('/',303); res.set_cookie('nexus_session',token,httponly=True,samesite='strict',secure=CLOUD,max_age=28800); return res
@app.get('/')
def home(req:Request):
    u=current(req)
    if not u: return login_page()
    options=''.join('<option>'+escape(x)+'</option>' for x in dict.fromkeys([*TASKS,*STUDIO_TASKS]))
    return layout('Welcome, '+u['username'],'<section><h2>1. Tell us about your career</h2><form method="post" action="/work">'+hidden(req)+'<label>Target role</label><input name="role" value="'+escape(u['role'],quote=True)+'" placeholder="e.g. Data Analyst"><label>Verified resume information</label><textarea name="facts" rows="9" placeholder="Paste your own resume or real education, skills, experience">'+escape(u['facts'])+'</textarea><label>Job description (optional for general guidance)</label><textarea name="job" rows="5">'+escape(u['job'])+'</textarea><h2>2. Choose what you need</h2><select name="task">'+options+'</select><p><small>Only use AI with information you consent to send to Gemini. Suggestions are not verified qualifications.</small></p><button name="action" value="save">Save profile</button><button name="action" value="ats">Check estimated ATS</button><button name="action" value="ai">Send to AI &amp; get guidance</button><button name="action" value="portfolio">Download portfolio HTML</button></form></section><section><p>AI requests made: '+str(u['requests'])+'</p><form method="post" action="/logout">'+hidden(req)+'<button>Sign out</button></form></section>')
@app.post('/work')
def work(req:Request,token:str=Form(...),role:str=Form(''),facts:str=Form(''),job:str=Form(''),task:str=Form('Resume review'),action:str=Form(...)):
    u=current(req)
    if not u: return RedirectResponse('/',303)
    protect(req,token)
    if len(role)>300 or len(facts)>40000 or len(job)>40000: return layout('Input too long','<a href="/">Return and shorten the input</a>')
    try:
        if action=='save':
            with db() as c: c.execute('UPDATE users SET role=?,facts=?,job=? WHERE id=?',(role,facts,job,u['id']))
            return RedirectResponse('/',303)
        if action=='portfolio':
            if not role.strip() or not facts.strip(): raise ValueError('Enter your role and verified facts.')
            return Response(portfolio_html(role,facts),media_type='text/html',headers={'Content-Disposition':'attachment; filename="portfolio.html"','X-Content-Type-Options':'nosniff'})
        if action=='ats':
            r=analyze_resume(facts,job); output='Estimated ATS: '+str(r['ats_score'])+'/100\nMatched terms: '+', '.join(r['matched_skills'])+'\nTerms to review: '+', '.join(r['missing_skills'])+'\n'+'\n'.join(r['suggestions'])+'\n'+r['limitations']
        elif action=='ai':
            output=run_task(task,role,facts,job) if task in STUDIO_TASKS else career_task(task,role,facts,job)
            with db() as c: c.execute('UPDATE users SET requests=requests+1 WHERE id=?',(u['id'],))
        else: raise ValueError('Choose an action.')
        return layout('Your result','<section><pre>'+escape(output)+'</pre><p>Review every claim before using it.</p><a href="/">Return to saved profile</a></section>')
    except Exception as e: return layout('Let’s fix this','<section><p>'+escape('Request failed. Check server configuration and try again.' if CLOUD else str(e))+'</p><a href="/">Return to saved profile</a></section>')
@app.post('/logout')
def logout(req:Request,token:str=Form(...)):
    protect(req,token)
    with db() as c: c.execute('DELETE FROM sessions WHERE token=?',(req.cookies.get('nexus_session',''),))
    res=RedirectResponse('/',303); res.delete_cookie('nexus_session'); return res
if __name__=='__main__':
    import uvicorn
    uvicorn.run(app,host='127.0.0.1',port=8765)
