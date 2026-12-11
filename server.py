import os, json, sqlite3, hashlib, secrets, hmac, re, datetime as dt, mimetypes
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from http.cookies import SimpleCookie
from contextlib import contextmanager

ROOT=Path(__file__).resolve().parent
DB=Path(os.environ.get('MEDIORA_DB',ROOT/'data'/'mediora.sqlite3'))
PUBLIC=ROOT/'public'
SECURE=os.environ.get('MEDIORA_SECURE_COOKIE')=='1'
DEMO=os.environ.get('MEDIORA_DEMO','1')=='1'
UTC=dt.timezone.utc

def now(): return dt.datetime.now(UTC)
def today(): return dt.date.today().isoformat()
def password_hash(p,salt=None):
    salt=salt or secrets.token_hex(16)
    return salt+':'+hashlib.pbkdf2_hmac('sha256',p.encode(),bytes.fromhex(salt),600000).hex()
def verify(p,stored):
    return hmac.compare_digest(password_hash(p,stored.split(':')[0]),stored)
def conn():
    c=sqlite3.connect(DB,timeout=10); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c
@contextmanager
def database():
    c=conn()
    try:
        with c: yield c
    finally: c.close()

def init():
    DB.parent.mkdir(parents=True,exist_ok=True)
    with database() as c:
        c.executescript('''PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,name TEXT NOT NULL,email TEXT UNIQUE NOT NULL,password TEXT NOT NULL,role TEXT NOT NULL CHECK(role IN ('patient','doctor','admin')),created TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS doctors(id INTEGER PRIMARY KEY,user_id INTEGER UNIQUE REFERENCES users(id),name TEXT NOT NULL,specialty TEXT NOT NULL,city TEXT NOT NULL,clinic TEXT NOT NULL,price INTEGER NOT NULL CHECK(price>=0),bio TEXT NOT NULL,initials TEXT NOT NULL,color TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS slots(id INTEGER PRIMARY KEY,doctor_id INTEGER NOT NULL REFERENCES doctors(id),day TEXT NOT NULL,hour TEXT NOT NULL,UNIQUE(doctor_id,day,hour));
        CREATE TABLE IF NOT EXISTS appointments(id INTEGER PRIMARY KEY,patient_id INTEGER NOT NULL REFERENCES users(id),slot_id INTEGER NOT NULL REFERENCES slots(id),status TEXT NOT NULL CHECK(status IN ('confirmed','cancelled','completed')),created TEXT NOT NULL);
        CREATE UNIQUE INDEX IF NOT EXISTS unique_booked_slot ON appointments(slot_id) WHERE status IN ('confirmed','completed');
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id),expires TEXT NOT NULL);
        ''')
        if DEMO and not c.execute('SELECT 1 FROM users LIMIT 1').fetchone():
            for name,email,role in [('Amel Benali','patient@mediora.test','patient'),('Dr. Lina Amrane','medecin@mediora.test','doctor'),('Administration','admin@mediora.test','admin')]:
                c.execute('INSERT INTO users(name,email,password,role,created) VALUES(?,?,?,?,?)',(name,email,password_hash('Demo2026!'),role,now().isoformat()))
            doctor_user=c.execute("SELECT id FROM users WHERE role='doctor'").fetchone()[0]
            docs=[(doctor_user,'Dr. Lina Amrane','Médecine générale','Alger','Cabinet Horizon',2500,'Consultations de médecine générale et suivi de santé.','LA','mint'),(None,'Dr. Samir Haddad','Cardiologie','Alger','Clinique Atlas',4000,'Consultations et suivi cardiologique.','SH','blue'),(None,'Dr. Yasmine Kaci','Dermatologie','Oran','Cabinet Azur',3500,'Consultations dermatologiques pour adultes et enfants.','YK','rose'),(None,'Dr. Mehdi Belkacem','Pédiatrie','Laghouat','Cabinet Les Oliviers',3000,'Consultations pédiatriques et suivi de croissance.','MB','amber'),(None,'Dr. Sarah Mansouri','Dentaire','Alger','Centre Dentaire Nova',3000,'Consultations et soins bucco-dentaires.','SM','blue'),(None,'Dr. Nabil Rahmani','Ophtalmologie','Constantine','Cabinet Vision',3500,'Consultations et examens de la vision.','NR','mint')]
            for d in docs:
                cur=c.execute('INSERT INTO doctors(user_id,name,specialty,city,clinic,price,bio,initials,color) VALUES(?,?,?,?,?,?,?,?,?)',d)
                for i in range(1,22):
                    day=dt.date.today()+dt.timedelta(days=i)
                    if day.weekday() not in (4,5):
                        c.executemany('INSERT INTO slots(doctor_id,day,hour) VALUES(?,?,?)',[(cur.lastrowid,day.isoformat(),h) for h in ['09:00','10:00','11:30','14:00','15:30']])
        if not DEMO and c.execute("SELECT 1 FROM users WHERE email IN ('patient@mediora.test','medecin@mediora.test','admin@mediora.test')").fetchone():
            raise RuntimeError("Base de démonstration détectée : utilisez un nouveau fichier SQLite.")
        if not DEMO and not c.execute("SELECT 1 FROM users WHERE role='admin'").fetchone():
            email=os.environ.get('MEDIORA_ADMIN_EMAIL','').strip().lower(); pw=os.environ.get('MEDIORA_ADMIN_PASSWORD','')
            if not email or len(pw)<12: raise RuntimeError('Définir MEDIORA_ADMIN_EMAIL et MEDIORA_ADMIN_PASSWORD (12 caractères minimum).')
            c.execute('INSERT INTO users(name,email,password,role,created) VALUES(?,?,?,?,?)',('Administration',email,password_hash(pw),'admin',now().isoformat()))

class Error(Exception):
    def __init__(self,status,message): self.status=status; self.message=message

def require(condition,message='Action interdite.',status=403):
    if not condition: raise Error(status,message)
def field(data,key,minlen=1,maxlen=120):
    v=data.get(key,''); require(isinstance(v,str) and minlen<=len(v.strip())<=maxlen,f'Champ invalide : {key}.',400); return v.strip()
def email_field(data):
    e=field(data,'email',3,254).lower(); require(re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',e),'Adresse e-mail invalide.',400); return e
def password_field(data,minlen=10):
    p=data.get('password',''); require(isinstance(p,str) and minlen<=len(p)<=128,f'Mot de passe : {minlen} caractères minimum.',400); return p
def num(data,key):
    v=data.get(key); require(type(v)==int and v>0,f'Identifiant invalide : {key}.',400); return v

def public_user(u): return {k:u[k] for k in ('id','name','email','role')} if u else None

class Handler(BaseHTTPRequestHandler):
    server_version='Mediora/1.0'
    def log_message(self,fmt,*args): print('%s %s'%(self.command,urlsplit(self.path).path))
    def headers_common(self):
        self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','no-referrer'); self.send_header('X-Frame-Options','DENY'); self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    def reply(self,status,data,cookie=None):
        raw=json.dumps(data,ensure_ascii=False).encode(); self.send_response(status); self.headers_common(); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Cache-Control','no-store'); self.send_header('Content-Length',str(len(raw)))
        if cookie: self.send_header('Set-Cookie',cookie)
        self.end_headers(); self.wfile.write(raw)
    def token(self):
        try:
            c=SimpleCookie(self.headers.get('Cookie','')); return c['mediora_session'].value if 'mediora_session' in c else ''
        except Exception: return ''
    def current(self,c):
        token=self.token(); return c.execute('SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.expires>?',(hashlib.sha256(token.encode()).hexdigest(),now().isoformat())).fetchone() if token else None
    def cookie(self,token,age=604800): return f'mediora_session={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={age}'+('; Secure' if SECURE else '')
    def login(self,c,u):
        token=secrets.token_urlsafe(32); c.execute('DELETE FROM sessions WHERE expires<=?',(now().isoformat(),)); c.execute('INSERT INTO sessions VALUES(?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),u['id'],(now()+dt.timedelta(days=7)).isoformat())); return self.cookie(token)
    def body(self):
        try:
            n=int(self.headers.get('Content-Length','0')); require(0<n<=32768,'Corps de requête invalide.',400); data=json.loads(self.rfile.read(n)); require(isinstance(data,dict),'JSON invalide.',400); return data
        except (ValueError,UnicodeError): raise Error(400,'JSON invalide.')
    def do_GET(self): self.dispatch('GET')
    def do_POST(self): self.dispatch('POST')
    def dispatch(self,method):
        p=urlsplit(self.path); path=p.path
        if not path.startswith('/api/'):
            if method!='GET': return self.reply(405,{'error':'Méthode non autorisée.'})
            name='index.html' if path=='/' else path.lstrip('/'); file=(PUBLIC/name).resolve()
            if not file.is_relative_to(PUBLIC) or not file.is_file(): return self.reply(404,{'error':'Page introuvable.'})
            raw=file.read_bytes(); self.send_response(200); self.headers_common(); self.send_header('Content-Type',mimetypes.guess_type(file)[0] or 'application/octet-stream'); self.send_header('Content-Length',str(len(raw))); self.send_header('Cache-Control','no-cache'); self.end_headers(); self.wfile.write(raw); return
        try:
            if method=='POST':
                origin=self.headers.get('Origin'); host=self.headers.get('Host'); require(not origin or urlsplit(origin).netloc==host,'Origine non autorisée.'); data=self.body()
            else: data={}
            with database() as c:
                u=self.current(c); status,result,cookie=self.api(c,u,method,path,parse_qs(p.query),data)
            self.reply(status,result,cookie)
        except Error as e: self.reply(e.status,{'error':e.message})
        except sqlite3.IntegrityError: self.reply(409,{'error':'Cette action est en conflit avec une donnée existante.'})
        except Exception as e: print(type(e).__name__,str(e)); self.reply(500,{'error':'Erreur interne. Réessayez.'})
    def api(self,c,u,m,p,q,d):
        def ok(x,status=200,cookie=None): return status,x,cookie
        if m=='GET' and p=='/api/session': return ok({'user':public_user(u),'demo':DEMO})
        if m=='POST' and p=='/api/register':
            name=field(d,'name',2); email=email_field(d); pw=password_field(d)
            require(not c.execute('SELECT 1 FROM users WHERE email=?',(email,)).fetchone(),'Cette adresse est déjà utilisée.',409)
            cur=c.execute('INSERT INTO users(name,email,password,role,created) VALUES(?,?,?,?,?)',(name,email,password_hash(pw),'patient',now().isoformat())); user=c.execute('SELECT * FROM users WHERE id=?',(cur.lastrowid,)).fetchone(); return ok({'user':public_user(user)},201,self.login(c,user))
        if m=='POST' and p=='/api/login':
            email=email_field(d); pw=password_field(d,1); user=c.execute('SELECT * FROM users WHERE email=?',(email,)).fetchone(); require(user and verify(pw,user['password']),'Identifiants incorrects.',401); return ok({'user':public_user(user)},200,self.login(c,user))
        if m=='POST' and p=='/api/logout':
            c.execute('DELETE FROM sessions WHERE token=?',(hashlib.sha256(self.token().encode()).hexdigest(),)); return ok({},200,self.cookie('',0))
        if m=='GET' and p=='/api/doctors':
            rows=c.execute('SELECT id,name,specialty,city,clinic,price,bio,initials,color FROM doctors WHERE active=1 ORDER BY id').fetchall(); return ok({'doctors':[dict(x) for x in rows]})
        if m=='GET' and re.fullmatch(r'/api/doctors/\d+/slots',p):
            did=int(p.split('/')[3]); rows=c.execute('SELECT s.id,s.day,s.hour FROM slots s JOIN doctors d ON d.id=s.doctor_id WHERE s.doctor_id=? AND d.active=1 AND s.day>=? AND NOT EXISTS(SELECT 1 FROM appointments a WHERE a.slot_id=s.id AND a.status IN (\'confirmed\',\'completed\')) ORDER BY s.day,s.hour',(did,today())).fetchall(); return ok({'slots':[dict(x) for x in rows if x['day']>today() or x['hour']>dt.datetime.now().strftime('%H:%M')]})
        require(u,'Connectez-vous pour continuer.',401)
        role=u['role']
        if m=='GET' and p=='/api/appointments':
            sql='SELECT a.id,a.status,s.day,s.hour,d.name AS doctor,d.specialty,d.clinic,d.city,d.price,u.name AS patient FROM appointments a JOIN slots s ON a.slot_id=s.id JOIN doctors d ON d.id=s.doctor_id JOIN users u ON u.id=a.patient_id'; args=[]
            if role=='patient': sql+=' WHERE a.patient_id=?'; args=[u['id']]
            elif role=='doctor': sql+=' WHERE d.user_id=?'; args=[u['id']]
            rows=c.execute(sql+' ORDER BY s.day DESC,s.hour DESC',args).fetchall(); return ok({'appointments':[dict(x) for x in rows]})
        if m=='POST' and p=='/api/appointments':
            require(role=='patient'); sid=num(d,'slot_id'); c.execute('BEGIN IMMEDIATE'); s=c.execute('SELECT s.*,d.active FROM slots s JOIN doctors d ON d.id=s.doctor_id WHERE s.id=?',(sid,)).fetchone(); require(s and s['active'] and (s['day'],s['hour'])>(today(),dt.datetime.now().strftime('%H:%M')),'Créneau non disponible.',409)
            require(not c.execute("SELECT 1 FROM appointments WHERE slot_id=? AND status IN ('confirmed','completed')",(sid,)).fetchone(),'Ce créneau est déjà réservé.',409)
            require(not c.execute("SELECT 1 FROM appointments a JOIN slots s ON s.id=a.slot_id WHERE a.patient_id=? AND a.status='confirmed' AND s.day=? AND s.hour=?",(u['id'],s['day'],s['hour'])).fetchone(),'Vous avez déjà un rendez-vous à cette heure.',409)
            cur=c.execute("INSERT INTO appointments(patient_id,slot_id,status,created) VALUES(?,?,'confirmed',?)",(u['id'],sid,now().isoformat())); return ok({'id':cur.lastrowid},201)
        if m=='POST' and re.fullmatch(r'/api/appointments/\d+/(cancel|complete)',p):
            aid=int(p.split('/')[3]); action=p.split('/')[-1]; c.execute('BEGIN IMMEDIATE'); a=c.execute('SELECT a.*,s.day,s.hour,d.user_id FROM appointments a JOIN slots s ON s.id=a.slot_id JOIN doctors d ON d.id=s.doctor_id WHERE a.id=?',(aid,)).fetchone(); require(a,'Rendez-vous introuvable.',404); require(role=='admin' or (role=='patient' and a['patient_id']==u['id'] and action=='cancel') or (role=='doctor' and a['user_id']==u['id'])); require(a['status']=='confirmed','Rendez-vous déjà traité.',409)
            if action=='complete': require((a['day'],a['hour'])<=(today(),dt.datetime.now().strftime('%H:%M')),'Ce rendez-vous n’a pas encore commencé.',400)
            if action=='cancel' and role=='patient': require((a['day'],a['hour'])>(today(),dt.datetime.now().strftime('%H:%M')),'Ce rendez-vous est passé.',400)
            c.execute('UPDATE appointments SET status=? WHERE id=?',('cancelled' if action=='cancel' else 'completed',aid)); return ok({})
        if p=='/api/doctor/slots':
            require(role=='doctor'); doc=c.execute('SELECT id FROM doctors WHERE user_id=?',(u['id'],)).fetchone(); require(doc,'Profil médecin manquant.',404)
            if m=='GET': return ok({'slots':[dict(x) for x in c.execute("SELECT s.id,s.day,s.hour,EXISTS(SELECT 1 FROM appointments a WHERE a.slot_id=s.id AND a.status IN ('confirmed','completed')) AS booked FROM slots s WHERE doctor_id=? AND day>=? ORDER BY day,hour",(doc['id'],today()))]})
            if m=='POST':
                day=field(d,'day',10,10); hour=field(d,'hour',5,5)
                try: when=dt.datetime.fromisoformat(day+'T'+hour)
                except ValueError: raise Error(400,'Date ou heure invalide.')
                require(when>dt.datetime.now() and when<dt.datetime.now()+dt.timedelta(days=366),'Choisissez une date future (moins d’un an).',400); c.execute('INSERT INTO slots(doctor_id,day,hour) VALUES(?,?,?)',(doc['id'],day,hour)); return ok({},201)
        if m=='GET' and p=='/api/admin/stats':
            require(role=='admin'); return ok({'patients':c.execute("SELECT COUNT(*) FROM users WHERE role='patient'").fetchone()[0],'doctors':c.execute('SELECT COUNT(*) FROM doctors WHERE active=1').fetchone()[0],'confirmed':c.execute("SELECT COUNT(*) FROM appointments WHERE status='confirmed'").fetchone()[0]})
        if m=='POST' and p=='/api/admin/doctors':
            require(role=='admin'); name=field(d,'name',2); email=email_field(d); pw=password_field(d,12); specialty=field(d,'specialty'); city=field(d,'city'); clinic=field(d,'clinic'); bio=field(d,'bio',1,1000); price=d.get('price'); require(type(price)==int and 0<=price<=1000000,'Tarif invalide.',400)
            cur=c.execute('INSERT INTO users(name,email,password,role,created) VALUES(?,?,?,?,?)',(name,email,password_hash(pw),'doctor',now().isoformat())); initials=''.join(x[0].upper() for x in name.replace('Dr.','').split()[:2]); c.execute('INSERT INTO doctors(user_id,name,specialty,city,clinic,price,bio,initials,color) VALUES(?,?,?,?,?,?,?,?,?)',(cur.lastrowid,name,specialty,city,clinic,price,bio,initials,'mint')); return ok({},201)
        raise Error(404,'Action introuvable.')

if __name__=='__main__':
    init(); host=os.environ.get('MEDIORA_HOST','127.0.0.1'); port=int(os.environ.get('MEDIORA_PORT','8000')); print(f'Mediora : http://{host}:{port} | mode démonstration : {DEMO}',flush=True); ThreadingHTTPServer((host,port),Handler).serve_forever()
