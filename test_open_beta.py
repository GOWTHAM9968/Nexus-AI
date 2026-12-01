import os, unittest, secrets
from unittest.mock import patch
from test_cloud import web_app, TestClient
class OpenBetaTest(unittest.TestCase):
 def test_no_database(self):
  with patch.dict(os.environ,{'NEXUS_OPEN_BETA':'1'}):
   self.assertEqual(TestClient(web_app.app,base_url='https://testserver').get('/').status_code,503)
 def test_open_beta(self):
  with patch.dict(os.environ,{'NEXUS_OPEN_BETA':'1','NEXUS_REGISTRATION_OPEN':'1','NEXUS_ADMIN_USERNAME':'reserved-admin'}),patch.object(web_app,'PERSISTENT',True):
   c=TestClient(web_app.app,base_url='https://testserver'); origin={'origin':'https://testserver'}
   r=c.get('/'); self.assertEqual(r.status_code,200); self.assertIn('Create account',r.text); self.assertNotIn('www-authenticate',r.headers)
   self.assertEqual(c.get('/admin').status_code,403)
   self.assertEqual(c.post('/auth',data={'username':'someuser','password':'test-password-long','action':'register'}).status_code,403)
   self.assertIn('unavailable',c.post('/auth',data={'username':'reserved-admin','password':'test-password-long','action':'register'},headers=origin).text)
   name='open'+secrets.token_hex(4)
   self.assertIn('Welcome,',c.post('/auth',data={'username':name,'password':'test-password-long','action':'register'},headers=origin).text)
   self.assertEqual(c.get('/admin').status_code,403)
   c.cookies.clear()
   self.assertIn('Welcome,',c.post('/auth',data={'username':name,'password':'test-password-long','action':'login'},headers=origin).text)
   c.cookies.clear()
   for _ in range(9): c.post('/auth',data={'username':name,'password':'wrong-password-long','action':'login'},headers=origin)
   self.assertEqual(c.post('/auth',data={'username':name,'password':'wrong-password-long','action':'login'},headers=origin).status_code,429)
   with patch.dict(os.environ,{'NEXUS_REGISTRATION_OPEN':'0'}): self.assertNotIn('>Create account</button>',c.get('/').text)
if __name__=='__main__': unittest.main()
