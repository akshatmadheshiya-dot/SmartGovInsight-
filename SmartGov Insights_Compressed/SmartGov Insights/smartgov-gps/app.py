import os, sqlite3, math, uuid, io, secrets
from datetime import datetime, timezone
from pathlib import Path
from functools import wraps
from flask import Flask, render_template, request, jsonify, send_from_directory, session, abort
from PIL import Image, ImageDraw, ImageFont, ImageOps, UnidentifiedImageError

BASE=Path(__file__).resolve().parent
DATA=BASE/'data'; UP=DATA/'uploads'; DATA.mkdir(exist_ok=True); UP.mkdir(exist_ok=True)
app=Flask(__name__); app.secret_key=os.environ.get('SMARTGOV_SECRET') or secrets.token_hex(32)
app.config['MAX_CONTENT_LENGTH']=10*1024*1024
DB=DATA/'smartgov.sqlite3'
def now(): return datetime.now(timezone.utc).isoformat(timespec='seconds')
def db():
 c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c
def init():
 with db() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS vendors(id INTEGER PRIMARY KEY,name TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,title TEXT NOT NULL,vendor_id INTEGER NOT NULL REFERENCES vendors(id));
  CREATE TABLE IF NOT EXISTS milestones(id INTEGER PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),name TEXT NOT NULL,lat REAL,lon REAL,radius REAL NOT NULL DEFAULT 100);
  CREATE TABLE IF NOT EXISTS evidence(id TEXT PRIMARY KEY,milestone_id INTEGER NOT NULL REFERENCES milestones(id),vendor_id INTEGER NOT NULL REFERENCES vendors(id),original TEXT NOT NULL,watermarked TEXT NOT NULL,lat REAL,lon REAL,accuracy REAL,area TEXT,captured TEXT NOT NULL,submitted TEXT NOT NULL,distance REAL,status TEXT NOT NULL,reason TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS audits(id INTEGER PRIMARY KEY AUTOINCREMENT,evidence_id TEXT NOT NULL REFERENCES evidence(id),official TEXT NOT NULL,decision TEXT NOT NULL,previous TEXT NOT NULL,comments TEXT NOT NULL,at TEXT NOT NULL);''')
  c.execute('INSERT OR IGNORE INTO vendors(id,name) VALUES(1,?)',('Demo Vendor',))
  c.execute('INSERT OR IGNORE INTO projects(id,title,vendor_id) VALUES(?,?,1)',('SG-001','Road Repair Demonstration'))
  c.execute('INSERT OR IGNORE INTO milestones(id,project_id,name) VALUES(1,?,?)',('SG-001','Site Inspection'))
init()
def rows(sql,args=()):
 with db() as c: return [dict(x) for x in c.execute(sql,args).fetchall()]
def hav(a,b,c,d):
 r=6371000; x=math.radians(c-a); y=math.radians(d-b)
 h=math.sin(x/2)**2+math.cos(math.radians(a))*math.cos(math.radians(c))*math.sin(y/2)**2
 return 2*r*math.asin(min(1,math.sqrt(h)))
def verify(m,lat,lon,acc):
 if lat is None or lon is None or acc is None or m['lat'] is None or m['lon'] is None: return None,'NEEDS_REVIEW','Location or approved worksite coordinates are missing. Manual review required.'
 distance=hav(lat,lon,m['lat'],m['lon'])
 if acc>50: return distance,'NEEDS_REVIEW',f'Distance from worksite: {distance:.2f} m. GPS accuracy: ±{acc:.1f} m. Accuracy exceeds 50 m; manual review required.'
 if distance>m['radius']: return distance,'LOCATION_MISMATCH',f'Distance {distance:.2f} m exceeds approved radius {m["radius"]:.1f} m with reported accuracy ±{acc:.1f} m.'
 return distance,'LOCATION_VERIFIED',f'Distance {distance:.2f} m is within {m["radius"]:.1f} m; reported GPS accuracy ±{acc:.1f} m. Awaiting official review.'
def official_required(fn):
 @wraps(fn)
 def wrapper(*a,**kw):
  if not session.get('official'): return jsonify(error='Official login required'),403
  return fn(*a,**kw)
 return wrapper
@app.after_request
def headers(r):
 r.headers['X-Content-Type-Options']='nosniff'; r.headers['Cache-Control']='no-store'; r.headers['X-Frame-Options']='DENY'; return r
@app.get('/')
def home(): return render_template('vendor.html')
@app.get('/official')
def official(): return render_template('official.html')
@app.get('/api/config')
def config(): return jsonify(milestones=rows('SELECT m.*,p.title,v.name vendor FROM milestones m JOIN projects p ON p.id=m.project_id JOIN vendors v ON v.id=p.vendor_id'),official=bool(session.get('official')),official_name=session.get('official'))
@app.post('/api/worksite')
def worksite():
 try:
  j=request.get_json(); mid=int(j['milestone_id']); lat=float(j['lat']); lon=float(j['lon']); radius=float(j.get('radius',100))
  if not(-90<=lat<=90 and -180<=lon<=180 and 1<=radius<=10000): raise ValueError()
  with db() as c:
   cur=c.execute('UPDATE milestones SET lat=?,lon=?,radius=? WHERE id=?',(lat,lon,radius,mid))
   if not cur.rowcount: return jsonify(error='Unknown milestone'),404
  return jsonify(ok=True)
 except (TypeError,ValueError,KeyError): return jsonify(error='Invalid coordinates or radius (1–10000 m)'),400
@app.get('/api/evidence')
def evidence_list():
 return jsonify(rows('''SELECT e.*,m.project_id,m.name milestone,v.name vendor FROM evidence e JOIN milestones m ON e.milestone_id=m.id JOIN vendors v ON e.vendor_id=v.id ORDER BY e.submitted DESC'''))
@app.get('/api/audits/<eid>')
def audits(eid): return jsonify(rows('SELECT * FROM audits WHERE evidence_id=? ORDER BY id DESC',(eid,)))
@app.get('/media/<path:filename>')
def media(filename):
 if '/' in filename or '\\' in filename: abort(404)
 return send_from_directory(UP,filename)
@app.post('/api/evidence')
def submit():
 try:
  mid=int(request.form['milestone_id']); m=rows('SELECT * FROM milestones WHERE id=?',(mid,))
  if not m: return jsonify(error='Unknown milestone'),404
  m=m[0]; f=request.files.get('photo')
  if not f or not f.filename: return jsonify(error='Select a photo'),400
  if Path(f.filename).suffix.lower() not in ('.jpg','.jpeg','.png','.webp'): return jsonify(error='Only JPG, PNG and WEBP photos are accepted'),400
  raw=f.read(10*1024*1024+1)
  if len(raw)>10*1024*1024: return jsonify(error='Image exceeds 10 MB'),413
  im=Image.open(io.BytesIO(raw)); im.verify(); im=Image.open(io.BytesIO(raw)); im=ImageOps.exif_transpose(im).convert('RGB')
  if im.width*im.height>25000000: return jsonify(error='Image dimensions too large'),400
  def numeric(key,lo,hi):
   s=request.form.get(key,'').strip()
   if not s: return None
   n=float(s)
   if not math.isfinite(n) or not lo<=n<=hi: raise ValueError(key)
   return n
  lat=numeric('lat',-90,90); lon=numeric('lon',-180,180); acc=numeric('accuracy',0,100000)
  captured=request.form['captured']; datetime.fromisoformat(captured.replace('Z','+00:00'))
  area=request.form.get('area','Unknown')[:180]; eid=uuid.uuid4().hex
  dist,status,reason=verify(m,lat,lon,acc)
  original=eid+'_original.jpg'; marked=eid+'_watermarked.jpg'
  im.save(UP/original,'JPEG',quality=90)
  output=im.copy(); output.thumbnail((1600,1600)); w,h=output.size
  lines=['SMARTGOV INSIGHT • WORK EVIDENCE',f'Project: {m["project_id"]} | {m["name"]}',f'Area: {area}',f'GPS: {lat}, {lon} | ±{acc} m',f'Captured: {captured}']
  if lat is None or lon is None: lines[3]='GPS: Unavailable — NOT VERIFIED'
  size=max(14,min(26,w//28)); font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',size) if Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf').exists() else ImageFont.load_default()
  lineheight=size+10; bar=min(h, len(lines)*lineheight+18); d=ImageDraw.Draw(output,'RGBA'); d.rectangle((0,h-bar,w,h),fill=(0,22,48,220))
  d=ImageDraw.Draw(output)
  for i,line in enumerate(lines): d.text((12,h-bar+8+i*lineheight),line[:110],font=font,fill='white')
  output.save(UP/marked,'JPEG',quality=90)
  with db() as c: c.execute('INSERT INTO evidence VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(eid,mid,1,original,marked,lat,lon,acc,area,captured,now(),dist,status,reason))
  return jsonify(ok=True,id=eid,status=status,reason=reason)
 except (ValueError,KeyError,TypeError,UnidentifiedImageError,OSError) as e: return jsonify(error='Invalid evidence: '+str(e)),400
@app.post('/api/login')
def login():
 j=request.get_json(silent=True) or {}; pin=os.environ.get('SMARTGOV_OFFICIAL_PIN')
 if not pin: return jsonify(error='Set SMARTGOV_OFFICIAL_PIN in Termux before starting'),503
 if not secrets.compare_digest(str(j.get('pin','')),pin): return jsonify(error='Incorrect official PIN'),403
 session['official']='Demo Government Official'; return jsonify(ok=True)
@app.post('/api/logout')
def logout(): session.clear(); return jsonify(ok=True)
@app.post('/api/review/<eid>')
@official_required
def review(eid):
 j=request.get_json(silent=True) or {}; decision=j.get('decision'); comment=str(j.get('comments','')).strip()
 statuses={'approve':'APPROVED','reject':'REJECTED','resubmit':'RESUBMISSION_REQUIRED'}
 if decision not in statuses: return jsonify(error='Invalid decision'),400
 if decision!='approve' and not comment: return jsonify(error='Reason required'),400
 if len(comment)>2000: return jsonify(error='Comment too long'),400
 with db() as c:
  old=c.execute('SELECT status FROM evidence WHERE id=?',(eid,)).fetchone()
  if not old: return jsonify(error='Evidence not found'),404
  if old['status'] in ('APPROVED','REJECTED','RESUBMISSION_REQUIRED'): return jsonify(error='Already reviewed; submit new evidence'),409
  status=statuses[decision]; c.execute('UPDATE evidence SET status=?,reason=? WHERE id=?',(status,comment or 'Approved by official; milestone not automatically completed.',eid))
  c.execute('INSERT INTO audits(evidence_id,official,decision,previous,comments,at) VALUES(?,?,?,?,?,?)',(eid,session['official'],status,old['status'],comment,now()))
 return jsonify(ok=True,status=status)
@app.errorhandler(413)
def too_large(e): return jsonify(error='File exceeds 10 MB'),413
if __name__=='__main__': app.run(host='127.0.0.1',port=5000,debug=False)
