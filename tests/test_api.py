import unittest, subprocess, tempfile, os, sys, time, json, urllib.request, urllib.error, http.cookiejar, socket, pathlib, datetime, concurrent.futures
ROOT=pathlib.Path(__file__).resolve().parents[1]
class Client:
    def __init__(self,base): self.base=base; self.opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def call(self,path,data=None,expected=200):
        r=urllib.request.Request(self.base+'/api'+path, data=None if data is None else json.dumps(data).encode(),headers={'Content-Type':'application/json'})
        try:
            with self.opener.open(r,timeout=10) as res: status=res.status; payload=json.load(res)
        except urllib.error.HTTPError as e: status=e.code; payload=json.load(e)
        assert status==expected,(path,status,expected,payload); return payload
    def login(self,name): return self.call('/login',{'email':name+'@mediora.test','password':'Demo2026!'})
class TestMediora(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(); sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];sock.close();cls.base=f'http://127.0.0.1:{port}'
        cls.proc=subprocess.Popen([sys.executable,str(ROOT/'server.py')],env={**os.environ,'MEDIORA_DB':cls.tmp.name+'/test.sqlite','MEDIORA_PORT':str(port),'MEDIORA_DEMO':'1'},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for _ in range(100):
            try: Client(cls.base).call('/session');break
            except Exception: time.sleep(.1)
        else: raise RuntimeError('Server not started')
    @classmethod
    def tearDownClass(cls): cls.proc.terminate();cls.proc.wait();cls.tmp.cleanup()
    def test_01_public(self):
        c=Client(self.base);self.assertEqual(len(c.call('/doctors')['doctors']),6);c.call('/appointments',expected=401);c.call('/login',{'email':'patient@mediora.test','password':'bad'},401)
    def test_02_booking(self):
        p=Client(self.base);p.login('patient');d=Client(self.base);d.login('medecin');slot=p.call('/doctors/1/slots')['slots'][0]['id'];aid=p.call('/appointments',{'slot_id':slot},201)['id'];self.assertTrue(any(a['id']==aid for a in d.call('/appointments')['appointments']));p.call('/appointments',{'slot_id':slot},409);p.call('/appointments/'+str(aid)+'/complete',{},403);p.call('/appointments/'+str(aid)+'/cancel',{});self.assertTrue(any(s['id']==slot for s in p.call('/doctors/1/slots')['slots']))
    def test_03_admin_and_slots(self):
        a=Client(self.base);a.login('admin');a.call('/admin/stats');a.call('/admin/doctors',{'name':'Dr Test','email':'test@mediora.test','password':'DemoPassword123!','specialty':'Test','city':'Alger','clinic':'Cabinet Test','price':2000,'bio':'Profil de test'},201);d=Client(self.base);d.call('/login',{'email':'test@mediora.test','password':'DemoPassword123!'});day=(datetime.date.today()+datetime.timedelta(days=30)).isoformat();d.call('/doctor/slots',{'day':day,'hour':'09:00'},201);self.assertEqual(len(d.call('/doctor/slots')['slots']),1);d.call('/admin/stats',expected=403)
    def test_04_concurrent_booking(self):
        a=Client(self.base);a.login('patient');b=Client(self.base);b.call('/register',{'name':'Test Patient','email':'patient2@mediora.test','password':'DemoPassword123!'},201);slot=a.call('/doctors/2/slots')['slots'][0]['id'];
        def try_book(c):
            try: c.call('/appointments',{'slot_id':slot},201);return True
            except AssertionError as e: self.assertEqual(e.args[0][1],409);return False
        with concurrent.futures.ThreadPoolExecutor() as pool: self.assertEqual(sum(pool.map(try_book,[a,b])),1)
        rows=a.call('/appointments')['appointments'];self.assertTrue(all(r['patient']=='Amel Benali' for r in rows));b.call('/admin/stats',expected=403);b.call('/logout',{});b.call('/appointments',expected=401)
if __name__=='__main__': unittest.main(verbosity=2)
