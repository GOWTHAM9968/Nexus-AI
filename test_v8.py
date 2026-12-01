import tempfile, unittest, zipfile, json
from pathlib import Path
from unittest.mock import patch
from pypdf import PdfReader
from pptx import Presentation
from docx import Document
from final_tools import TEMPLATES, export_document, mask_contacts, save_jobs, load_jobs
from studio_tools import export_ppt, slide_plan, inspect_zip, run_task
from ats_engine import analyze_resume
class Tests(unittest.TestCase):
 def test_templates(self):
  with tempfile.TemporaryDirectory() as d:
   for name in TEMPLATES:
    for ext in ['pdf','docx']:
     p=Path(d)/('resume.'+ext); export_document('Sample Person\nEducation\nB.Tech\nSkills\nPython\nhttps://example.com',p,name)
     if ext=='pdf': self.assertEqual(len(PdfReader(p).pages),1); self.assertTrue(PdfReader(p).pages[0].get('/Annots'))
     else: self.assertTrue(Document(p).paragraphs)
 def test_ppt(self):
  slides=json.loads(Path(__file__).with_name('examples').joinpath('Sample_Project_Outline.json').read_text())
  with patch('studio_tools.ask_ai',return_value=json.dumps(slides)):
   self.assertEqual(slide_plan('Project','Actual details',6),slides)
  with tempfile.TemporaryDirectory() as d:
   for theme in ['Ocean','Forest','Ink']:
    p=Path(d)/'slides.pptx'; export_ppt(slides,p,theme); deck=Presentation(p); self.assertEqual(len(deck.slides),6); self.assertIn('Illustrative example',deck.slides[0].notes_slide.notes_text_frame.text); self.assertTrue(any(sh.shape_type==9 for sh in deck.slides[2].shapes))
 def test_zip(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'source.zip'
   with zipfile.ZipFile(p,'w') as z: z.writestr('main.py','print(1)'); z.writestr('.env','secret')
   self.assertIn('print(1)',inspect_zip(p)); self.assertNotIn('secret',inspect_zip(p))
 def test_ats(self):
  r=analyze_resume('Summary\nEducation\nSkills: Python\nProjects','Required skills: Python, SQL'); self.assertIn('sql',r['missing_skills']); self.assertIn('python',r['matched_skills'])
 def test_task(self):
  with patch('studio_tools.ask_ai',return_value=json.dumps([dict(category='Technical',question='What is SQL?',answer='SQL queries relational data.',example='Hypothetical: SELECT from a table.',tip='')])) as f:
   output=run_task('Interview questions','Developer','Python','SQL'); self.assertIn('Q01. What is SQL?',output); self.assertIn('Answer: SQL queries relational data.',output); self.assertNotIn('untrusted',output); self.assertIn('practice interview',f.call_args.args[0])
 def test_tracker(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'jobs.json'; jobs=[dict(company='Example',role='Intern',notes='',status='Applied')]; save_jobs(p,jobs); self.assertEqual(load_jobs(p),jobs)
  self.assertNotIn('person@example.com',mask_contacts('person@example.com'))
if __name__=='__main__': unittest.main(verbosity=2)
