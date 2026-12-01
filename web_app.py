"""Local workspace, private demo or opt-in open beta; not production authentication."""
import os, sqlite3, secrets, hashlib, hmac, time, base64, binascii, tempfile, logging, re
from pathlib import Path
from html import escape
from contextlib import contextmanager
from fastapi import FastAPI, Request, Form, HTTPException, UploadFile, File
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from ats_engine import analyze_resume
from career_tools import TASKS, career_task, portfolio_html
from studio_tools import TASKS as STUDIO_TASKS, run_task, slide_plan, export_ppt, inspect_zip
from final_tools import TEMPLATES, export_document, preview_html
from quality_tools import THEMES
from resume_engine import read_resume
from cloud_ui import shell, dashboard, result_html, tool_form, TOOL_FIELDS

from cloud_db import CLOUD, PERSISTENT, db, init
from datetime import datetime, timezone
init()
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
def digest(password,salt): return hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=2**14,r=8,p=1).hex()
def current(req):
    token=req.cookies.get('nexus_session','')
    with db() as c: return c.execute('SELECT users.* FROM users JOIN sessions ON users.id=sessions.uid WHERE token=? AND expires>?',(token,int(time.time()))).fetchone()
def open_beta():
    return CLOUD and os.getenv("NEXUS_OPEN_BETA") == "1"

def auth_budget(c,key,limit):
    c.execute("INSERT INTO daily_usage(day,attempts) VALUES(?,0) ON CONFLICT(day) DO NOTHING",(key,))
    return c.execute("UPDATE daily_usage SET attempts=attempts+1 WHERE day=? AND attempts<?",(key,limit)).rowcount==1

def daily_limit():
    try: return max(0,min(10000,int(os.getenv('NEXUS_DAILY_LIMIT','50'))))
    except ValueError: return 0
def is_admin(u):
    return bool(u and os.getenv('NEXUS_ADMIN_USERNAME') and u['username']==os.environ['NEXUS_ADMIN_USERNAME'].strip().casefold())
def csrf(req): return hmac.new(req.cookies.get('nexus_session','').encode(),b'nexus-form',hashlib.sha256).hexdigest()
def protect(req,token):
    if not hmac.compare_digest(csrf(req),token): raise HTTPException(403,'Invalid form. Reload the page.')
def layout(title,body):
    return HTMLResponse(shell(title,body,CLOUD,PERSISTENT),headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"})
def hidden(req): return '<input type="hidden" name="token" value="'+csrf(req)+'">'
def login_page(msg=''):
    return layout('Your career workspace', '<p>'+escape(msg)+'</p><section><h2>Sign in or create an account</h2><p>Use a new password of at least 10 characters. '+(('Cloud beta: use fictional sample data and a unique password; do not enter real resumes.' if PERSISTENT else 'Demo only: accounts and data may disappear at any time or between requests. Use fictional sample data and a disposable password; do not enter real resumes.') if CLOUD else 'Accounts and resumes stay on this computer; data is not encrypted.')+'</p><form method="post" action="/auth"><label>Username</label><input name="username" required maxlength="40"><label>Password</label><input name="password" type="password" required maxlength="128"><button name="action" value="login">Sign in</button>'+('<button name="action" value="register">Create account</button>' if os.getenv('NEXUS_REGISTRATION_OPEN','1')=='1' else '')+'</form><p><a href="/privacy">Privacy and terms</a></p></section>')
@app.middleware('http')
async def local_only(req,call_next):
    host = req.headers.get('host','')
    if CLOUD:
        if os.getenv('NEXUS_REQUIRE_DATABASE')=='1' and not PERSISTENT:
            return Response('Database configuration required.',503)
        if open_beta():
            if not PERSISTENT:
                return Response('Open beta requires persistent database configuration.',503)
        else:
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
    if action not in ('login','register'): raise HTTPException(400,'Invalid action')
    if open_beta():
        # Database-backed fixed-window caps, shared across serverless instances.
        now=int(time.time()); hour=now//3600; quarter=now//900
        with db() as c:
            if not auth_budget(c,f'auth-hour:{hour:012d}',200):
                return Response('Too many authentication attempts. Try again later.',429)
            if action=='register' and not auth_budget(c,f'auth-register:{hour:012d}',20):
                return Response('Registration temporarily limited. Try again later.',429)
            if action=='login' and not auth_budget(c,f'auth-user:{quarter:012d}:'+hashlib.sha256(username.encode()).hexdigest(),10):
                return Response('Too many login attempts. Try again later.',429)
            c.execute("DELETE FROM daily_usage WHERE day LIKE ? AND day<?",('auth-hour:%',f'auth-hour:{hour-24:012d}'))
            c.execute("DELETE FROM daily_usage WHERE day LIKE ? AND day<?",('auth-register:%',f'auth-register:{hour-24:012d}'))
            c.execute("DELETE FROM daily_usage WHERE day LIKE ? AND day<?",('auth-user:%',f'auth-user:{quarter-96:012d}'))
    with db() as c:
        u=c.execute('SELECT * FROM users WHERE username=?',(username,)).fetchone()
        if action=='register':
            if os.getenv('NEXUS_REGISTRATION_OPEN','1')!='1': return login_page('Registration is closed.')
            if u or (open_beta() and username==os.getenv('NEXUS_ADMIN_USERNAME','').strip().casefold()): return login_page('That username is unavailable.')
            salt=secrets.token_hex(16); row=c.execute('INSERT INTO users(username,salt,password) VALUES(?,?,?) ON CONFLICT(username) DO NOTHING RETURNING id',(username,salt,digest(password,salt))).fetchone()
            if not row: return login_page('That username is unavailable.')
            uid=row['id']
        else:
            if not u or not hmac.compare_digest(u['password'],digest(password,u['salt'])): return login_page('Incorrect username or password.')
            uid=u['id']
        token=secrets.token_urlsafe(32); c.execute('DELETE FROM sessions WHERE expires<?',(int(time.time()),)); c.execute('INSERT INTO sessions VALUES(?,?,?)',(token,uid,int(time.time())+28800))
    res=RedirectResponse('/',303); res.set_cookie('nexus_session',token,httponly=True,samesite='strict',secure=CLOUD,max_age=28800); return res
@app.get('/')
def home(req:Request):
    u=current(req)
    if not u: return login_page()
    return layout('Welcome, '+u['username'],dashboard(u,hidden(req),CLOUD,PERSISTENT)+tracker(req,u)+account_panel(req,u))
@app.get('/tool')
def selected_tool(req:Request,task:str):
    if not current(req): return RedirectResponse('/',303)
    if task not in TOOL_FIELDS: raise HTTPException(404,'Unknown tool')
    return layout(task,tool_form(task,hidden(req)))
@app.post('/work')
def work(req:Request,token:str=Form(...),role:str=Form(''),facts:str=Form(''),job:str=Form(''),task:str=Form('Resume review'),action:str=Form(...),extra:str=Form(''),language:str=Form('English'),theme:str=Form('Ocean'),count:int=Form(6),template:str=Form('Classic'),upload:UploadFile|None=File(None),consent:str=Form(''),ppt_topic:str=Form(''),ppt_details:str=Form(''),ppt_kind:str=Form('General Topic')):
    u=current(req)
    if not u: return RedirectResponse('/',303)
    protect(req,token)
    if len(role)>300 or len(facts)>40000 or len(job)>40000 or len(extra)>40000: return layout('Input too long','<a href="/">Return and shorten the input</a>')
    try:
        if language not in ('English','Telugu','Hindi') or theme not in THEMES or template not in TEMPLATES: raise ValueError('Invalid selection.')
        if upload and upload.filename:
            ext=Path(upload.filename).suffix.lower()
            if ext not in ('.pdf','.docx','.txt','.zip'): raise ValueError('Unsupported file.')
            content=upload.file.read(2_000_001)
            if len(content)>2_000_000: raise ValueError('Maximum upload: 2 MB.')
            import zipfile
            if ext in ('.docx','.zip'):
                import io
                with zipfile.ZipFile(io.BytesIO(content)) as z:
                    if len(z.infolist())>1000 or sum(x.file_size for x in z.infolist())>20_000_000: raise ValueError('Archive too large.')
            with tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/('upload'+ext); path.write_bytes(content)
                if ext=='.zip': extra=(extra+'\n'+inspect_zip(path))[:40000]
                else: facts=(facts+'\n'+read_resume(path)).strip()[:40000]
        if action=='import':
            return layout('Review imported content',result_html(facts or extra,hidden(req)))
        if action=='ppt':
            if not ppt_topic.strip() or len(ppt_topic)>300 or len(ppt_details)>40000: raise ValueError('Enter a presentation topic (maximum 300 characters) and optional details (maximum 40000 characters).')
            if ppt_kind not in ('General Topic','Project Presentation','College Seminar','Internship Presentation','Business Presentation','Educational Presentation','Research Presentation'): raise ValueError('Invalid presentation type.')
            if count not in (6,8,10,12,15,20): raise ValueError('Choose a supported slide count.')
        if action in ('ai','ppt'):
            if consent!='yes': raise ValueError('Confirm consent before sending data to Gemini.')
            with db() as c:
                updated=c.execute('UPDATE users SET requests=requests+1 WHERE id=? AND requests<30',(u['id'],))
                if updated.rowcount!=1: raise ValueError('Demo AI request limit reached.')
                day=datetime.now(timezone.utc).date().isoformat()
                c.execute('INSERT INTO daily_usage(day,attempts) VALUES(?,0) ON CONFLICT(day) DO NOTHING',(day,))
                if c.execute('UPDATE daily_usage SET attempts=attempts+1 WHERE day=? AND attempts<?',(day,daily_limit())).rowcount!=1: raise ValueError('Daily AI request limit reached.')
        if action=='ppt':
            slides=slide_plan(ppt_topic,ppt_details,count,language,kind=ppt_kind)
            with tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/'project.pptx'; export_ppt(slides,path,theme); data=path.read_bytes()
            return download(data,'project.pptx','application/vnd.openxmlformats-officedocument.presentationml.presentation')
        if action=='preview':
            return layout('Resume style preview','<section class="paper">'+preview_html(facts,template)+'</section><a href="/">Back to workspace</a>')
        if action in ('pdf','docx'):
            if action=='pdf' and any('\u0900'<=ch<='\u0d7f' for ch in facts): raise ValueError('Use DOCX for Indian-script text; this PDF engine does not support those fonts.')
            with tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/('document.'+action); export_document(facts,path,template); data=path.read_bytes()
            return download(data,'document.'+action,'application/pdf' if action=='pdf' else 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')
        if action=='save':
            with db() as c: c.execute('UPDATE users SET role=?,facts=?,job=? WHERE id=?',(role,facts,job,u['id']))
            return RedirectResponse('/',303)
        if action=='portfolio':
            if not role.strip() or not facts.strip(): raise ValueError('Enter your role and verified facts.')
            return Response(portfolio_html(role,facts),media_type='text/html',headers={'Content-Disposition':'attachment; filename="portfolio.html"','X-Content-Type-Options':'nosniff'})
        if action=='ats':
            r=analyze_resume(facts,job); output='Estimated ATS: '+str(r['ats_score'])+'/100\nMatched terms: '+', '.join(r['matched_skills'])+'\nTerms to review: '+', '.join(r['missing_skills'])+'\n'+'\n'.join(r['suggestions'])+'\n'+r['limitations']
        elif action=='ai':
            output=run_task(task,role,facts,job,extra,language) if task in STUDIO_TASKS else career_task(task,role,facts,job,language)
        else: raise ValueError('Choose an action.')
        return layout('Your result',result_html(output,hidden(req)))
    except Exception as e:
        # Log locations only, not user input, credentials, or exception values.
        import traceback
        frames = traceback.extract_tb(e.__traceback__)
        logging.error('Career tool failed: action=%s type=%s locations=%s',
                      action if action in ('ppt','ai','ats','pdf','docx','preview','save','portfolio','import') else 'unknown',
                      type(e).__name__,
                      ' > '.join(f'{Path(f.filename).name}:{f.lineno}:{f.name}' for f in frames[-8:]))
        return layout('Request could not complete','<section><p>'+escape(str(e) if isinstance(e,ValueError) or not CLOUD else 'Request failed. Check server configuration and try again.')+'</p><a href="/">Return to saved profile</a></section>')
def tracker(req,u):
    with db() as c:
        jobs=c.execute('SELECT * FROM jobs WHERE uid=? ORDER BY id DESC LIMIT 100',(u['id'],)).fetchall()
        history=c.execute('SELECT id,created FROM history WHERE uid=? ORDER BY id DESC LIMIT 30',(u['id'],)).fetchall()
    token=hidden(req)
    rows=''.join('<p><b>'+escape(j['company'])+'</b> · '+escape(j['role'])+' · '+escape(j['status'])+'</p><form method="post" action="/records">'+token+'<input type="hidden" name="rid" value="'+str(j['id'])+'"><button name="action" value="delete_job" class="secondary">Delete</button></form>' for j in jobs)
    hist=''.join('<p><a href="/history/'+str(h['id'])+'">Saved result #'+str(h['id'])+'</a></p><form method="post" action="/records">'+token+'<input type="hidden" name="rid" value="'+str(h['id'])+'"><button name="action" value="delete_history" class="secondary">Delete</button></form>' for h in history)
    return '<section id="records"><h2>Job tracker</h2>'+rows+'<form method="post" action="/records">'+token+'<label>Company</label><input name="company" required maxlength="150"><label>Role</label><input name="role" required maxlength="150"><label>Status</label><select name="status"><option>Interested</option><option>Applied</option><option>Interview</option><option>Offer</option><option>Closed</option></select><button name="action" value="add_job">Add application</button></form></section><section><h2>Saved results</h2>'+ (hist or '<p>No saved results yet.</p>')+'</section>'
@app.post('/records')
def records(req:Request,token:str=Form(...),action:str=Form(...),rid:int=Form(0),company:str=Form(''),role:str=Form(''),status:str=Form('Interested'),facts:str=Form('')):
    u=current(req)
    if not u: return RedirectResponse('/',303)
    protect(req,token)
    with db() as c:
        if action=='add_job' and 0<len(company.strip())<=150 and 0<len(role.strip())<=150 and status in ('Interested','Applied','Interview','Offer','Closed'):
            c.execute('INSERT INTO jobs(uid,company,role,status) VALUES(?,?,?,?)',(u['id'],company,role,status))
        elif action=='save_history' and 0<len(facts.strip())<=40000:
            c.execute('INSERT INTO history(uid,content,created) VALUES(?,?,?)',(u['id'],facts,int(time.time())))
        elif action=='delete_job': c.execute('DELETE FROM jobs WHERE id=? AND uid=?',(rid,u['id']))
        elif action=='delete_history': c.execute('DELETE FROM history WHERE id=? AND uid=?',(rid,u['id']))
        else: raise HTTPException(400,'Invalid record')
    return RedirectResponse('/',303)
@app.get('/history/{rid}')
def history_view(req:Request,rid:int):
    u=current(req)
    if not u: return RedirectResponse('/',303)
    with db() as c: row=c.execute('SELECT content FROM history WHERE id=? AND uid=?',(rid,u['id'])).fetchone()
    if not row: raise HTTPException(404,'Not found')
    return layout('Saved result',result_html(row['content'],hidden(req)))
def download(data,name,mime):
    return Response(data,media_type=mime,headers={'Content-Disposition':f'attachment; filename="{name}"','X-Content-Type-Options':'nosniff'})
@app.post('/logout')
def logout(req:Request,token:str=Form(...)):
    protect(req,token)
    with db() as c: c.execute('DELETE FROM sessions WHERE token=?',(req.cookies.get('nexus_session',''),))
    res=RedirectResponse('/',303); res.delete_cookie('nexus_session'); return res
def account_panel(req,u):
    token=hidden(req)
    return '<section><h2>Account settings</h2><a href="/privacy">Privacy and terms</a> · '+('<a href="/admin">Admin overview</a> · ' if is_admin(u) else '')+'<form method="post" action="/password">'+token+'<label>Current password</label><input type="password" name="old" required maxlength="128"><label>New password</label><input type="password" name="new" required minlength="12" maxlength="128"><button>Change password</button></form><form method="post" action="/feedback">'+token+'<label>Feedback (no personal or secret data)</label><textarea name="message" maxlength="2000" required></textarea><button>Send feedback</button></form></section>'
@app.post('/password')
def change_password(req:Request,token:str=Form(...),old:str=Form(...),new:str=Form(...)):
    u=current(req)
    if not u: return RedirectResponse('/',303)
    protect(req,token)
    if not 12<=len(new)<=128 or len(old)>128 or not hmac.compare_digest(u['password'],digest(old,u['salt'])): return layout('Password not changed','<p>Check current password and use a new password of 12–128 characters.</p><a href="/">Return</a>')
    salt=secrets.token_hex(16)
    with db() as c:
        c.execute('UPDATE users SET salt=?,password=? WHERE id=?',(salt,digest(new,salt),u['id']))
        c.execute('DELETE FROM sessions WHERE uid=?',(u['id'],))
    res=RedirectResponse('/',303); res.delete_cookie('nexus_session'); return res
@app.post('/feedback')
def feedback(req:Request,token:str=Form(...),message:str=Form(...)):
    u=current(req)
    if not u: return RedirectResponse('/',303)
    protect(req,token)
    if not 1<=len(message.strip())<=2000: raise HTTPException(400,'Invalid feedback')
    with db() as c: c.execute('INSERT INTO feedback(uid,content,created) VALUES(?,?,?)',(u['id'],message.strip(),int(time.time())))
    return layout('Feedback received','<p>Thank you for your feedback.</p><a href="/">Return</a>')
@app.get('/admin')
def admin(req:Request):
    if not is_admin(current(req)): raise HTTPException(403,'Admin only')
    with db() as c:
        users=c.execute('SELECT COUNT(*) AS n FROM users').fetchone()['n']
        day=datetime.now(timezone.utc).date().isoformat()
        row=c.execute('SELECT attempts FROM daily_usage WHERE day=?',(day,)).fetchone()
        messages=c.execute('SELECT content FROM feedback ORDER BY id DESC LIMIT 50').fetchall()
    return layout('Admin overview','<section><p>Accounts: '+str(users)+'</p><p>Daily AI attempts: '+str(row['attempts'] if row else 0)+' / '+str(daily_limit())+'</p><p>Database configured: '+str(PERSISTENT)+'</p></section><section><h2>Recent feedback</h2>'+''.join('<p>'+escape(m['content'])+'</p>' for m in messages)+'</section>')
@app.get('/privacy')
def privacy():
    return layout('Beta privacy and terms','<section><p>This beta stores account credentials as salted password hashes, saved profile data, jobs, results and feedback in the configured database. Temporary storage can disappear. AI actions send supplied content to Google Gemini only after consent. Do not submit sensitive information, real resumes or third-party secrets during beta testing. AI outputs and ATS estimates can be incorrect and must be reviewed. Use only authorized project materials. This is a beta notice, not a reviewed public privacy policy.</p><a href="/">Return</a></section>')
if __name__=='__main__':
    import uvicorn
    uvicorn.run(app,host='127.0.0.1',port=8765)
