import os, tempfile, unittest, re, json, io
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from pptx import Presentation
from pypdf import PdfReader
from docx import Document
os.environ['NEXUS_CLOUD']='1'
os.environ['NEXUS_DEMO_PASSWORD']='test-only-disposable-password-000000'
os.environ.pop('NEXUS_DATABASE_URL',None)
import cloud_db
folder=tempfile.TemporaryDirectory(); cloud_db.DB=Path(folder.name)/'test.sqlite3'
import web_app
class CloudTest(unittest.TestCase):
 def setUp(self):
  self.client=TestClient(web_app.app,base_url='https://testserver',headers={'authorization':'Basic '+__import__('base64').b64encode(('demo:'+os.environ['NEXUS_DEMO_PASSWORD']).encode()).decode()})
  self.origin={'origin':'https://testserver'}
  import secrets
  r=self.client.post('/auth',data={'username':'test'+secrets.token_hex(4),'password':'test-password-unique','action':'register'},headers=self.origin)
  self.assertIn('Welcome,',r.text)
  self.token=re.search('name="token" value="([a-f0-9]+)"',r.text).group(1)
 def work(self,action,**kwargs):
  return self.client.post('/work',data=dict(token=self.token,action=action,role='Developer',facts='Sample Person\nSkills\nPython',job='Python and SQL')|kwargs,headers=self.origin)
 def test_dashboard(self):
  r=self.client.get('/'); self.assertIn('Private cloud demo · temporary data',r.text); self.assertIn('Presentation Studio',r.text); self.assertNotIn("if CLOUD else",r.text)
 def test_gate(self):
  self.assertEqual(TestClient(web_app.app,base_url='https://testserver').get('/').status_code,401)
 def test_csrf(self): self.assertEqual(self.work('ats',token='bad').status_code,403)
 def test_ats(self): self.assertIn('Estimated ATS:',self.work('ats').text)
 def test_exports(self):
  self.assertTrue(PdfReader(io.BytesIO(self.work('pdf').content)).pages)
  self.assertTrue(Document(io.BytesIO(self.work('docx').content)).paragraphs)
 def test_upload(self):
  r=self.client.post('/work',data={'token':self.token,'action':'import'},files={'upload':('resume.txt',b'Sample uploaded resume','text/plain')},headers=self.origin); self.assertIn('Sample uploaded resume',r.text)
 def test_ai(self):
  self.assertIn('Confirm consent',self.work('ai',task='Interview questions').text)
  with patch('studio_tools.ask_ai',return_value=json.dumps([dict(category='Technical',question='What is SQL?',answer='SQL queries data.')])):
   self.assertIn('Q01. What is SQL?',self.work('ai',task='Interview questions',consent='yes').text)
 def test_ppt(self):
  slides=Path('examples/Sample_Project_Outline.json').read_text()
  with patch('studio_tools.ask_ai',return_value=slides):
   r=self.work('ppt',consent='yes',theme='Midnight',ppt_topic='Sample project',ppt_kind='Project Presentation'); self.assertEqual(len(Presentation(io.BytesIO(r.content)).slides),6)
 def test_independent_ppt(self):
  self.assertIn('name="ppt_topic" required',self.client.get('/').text)
  self.assertIn('Enter a presentation topic',self.work('ppt',consent='yes').text)
  self.assertIn('Confirm consent',self.work('ppt',ppt_topic='Photosynthesis').text)
  plan=[dict(title='Photosynthesis',layout='content',bullets=['Light and energy']) for _ in range(6)]
  with patch('studio_tools.ask_ai',return_value=json.dumps(plan)) as ai:
   r=self.work('ppt',ppt_topic='Photosynthesis',ppt_details='',consent='yes',facts='PRIVATE_RESUME_SENTINEL')
   self.assertEqual(len(Presentation(io.BytesIO(r.content)).slides),6)
   prompt=ai.call_args.args[0]; self.assertIn('Photosynthesis',prompt); self.assertNotIn('PRIVATE_RESUME_SENTINEL',prompt)
 def test_tool_pages(self):
  from cloud_ui import TOOL_FIELDS
  from career_tools import TASKS
  from studio_tools import TASKS as STUDIO_TASKS
  self.assertEqual(set(TOOL_FIELDS),set(TASKS)|set(STUDIO_TASKS)|{'Portfolio','ATS analysis'})
  for task,fields in TOOL_FIELDS.items():
   r=self.client.get('/tool',params={'task':task}); self.assertEqual(r.status_code,200,task)
   for name,label in fields: self.assertIn('name="'+name+'"',r.text,task)
   for name in {'role','facts','job','extra'}-{f[0] for f in fields}: self.assertNotIn('name="'+name+'"',r.text,task)
   self.assertEqual('Download portfolio HTML' in r.text,task=='Portfolio')
  self.assertEqual(self.client.get('/tool',params={'task':'invalid'}).status_code,404)
 def test_independent_tool(self):
  self.work('save',facts='PRIVATE_PROFILE_SENTINEL')
  with patch('studio_tools.ask_ai',return_value='Sample explanation') as ai:
   r=self.client.post('/work',data={'token':self.token,'action':'ai','task':'Offer letter review','facts':'Sample offer terms','consent':'yes'},headers=self.origin)
   self.assertIn('Sample explanation',r.text)
   self.assertIn('Sample offer terms',ai.call_args.args[0]); self.assertNotIn('PRIVATE_PROFILE_SENTINEL',ai.call_args.args[0])
 def test_language(self):
  with patch('career_tools.ask_ai',return_value='Sample output') as ai:
   self.work('ai',task='Resume review',consent='yes',language='Telugu')
   self.assertIn('Respond in Telugu',ai.call_args.args[0])
 def test_records(self):
  r=self.client.post('/records',data=dict(token=self.token,action='add_job',company='Example Co',role='Intern',status='Applied'),headers=self.origin); self.assertIn('Example Co',r.text)
  r=self.client.post('/records',data=dict(token=self.token,action='save_history',facts='Sample saved output'),headers=self.origin); self.assertIn('Saved result #',r.text)
  link=re.search(r'href="(/history/\d+)"',r.text).group(1); self.assertIn('Sample saved output',self.client.get(link).text)
  other=TestClient(web_app.app,base_url='https://testserver',headers={'authorization':'Basic '+__import__('base64').b64encode(('demo:'+os.environ['NEXUS_DEMO_PASSWORD']).encode()).decode()}); import secrets
  other.post('/auth',data={'username':'other'+secrets.token_hex(4),'password':'test-password-unique','action':'register'},headers=self.origin); self.assertEqual(other.get(link).status_code,404)
if __name__=='__main__': unittest.main(verbosity=2)
