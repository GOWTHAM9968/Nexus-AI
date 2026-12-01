"""Additional desktop studios, integrated with the original worker and navigation."""
import json
from html import escape
from pathlib import Path
from PySide6.QtWidgets import QLabel,QComboBox,QHBoxLayout,QFileDialog,QInputDialog,QLineEdit,QCheckBox
from studio_tools import run_task,slide_plan,export_ppt,inspect_zip
from final_tools import export_document

GROUPS={
 'Project Studio':['Project ideas','Project build guide','Project quality review','Project abstract','Project report','Internship report','Architecture diagram','GitHub README','Deployment guide','Project resume bullets','Project viva'],
 'Interview Studio':['Interview questions','Interview answer feedback','Project viva','Group discussion practice','Salary negotiation practice'],
 'Learning Studio':['Learning roadmap','Skill gap simulator','Aptitude practice','Coding practice','Exam preparation','Professional communication'],
 'Career Agent':['Career agent','Job compatibility','Job scam indicators','Offer letter review','Company research checklist','LinkedIn and GitHub review','Job readiness']}

def add_studios(self):
    self.extra_editors=[]
    for name,tasks in GROUPS.items():
        l=self.page(name,name,'1. Choose a task.  2. Add your information.  3. Generate and review the result.')
        picker=QComboBox(); picker.addItems(tasks); l.addWidget(picker)
        lang=QComboBox(); lang.addItems(['English','Telugu','Hindi']); l.addWidget(lang)
        role=self.editor(l,'Career goal / project title',height=50)
        facts=self.editor(l,'Your verified resume, project details or source code',height=160)
        job=self.editor(l,'Job description or offer details (optional)',height=110)
        extra=self.editor(l,'Additional context / practice question and your answer',height=100)
        row=QHBoxLayout(); l.addLayout(row)
        self.button(row,'Use current resume',lambda e=facts:e.setPlainText(self.resume.toPlainText()))
        self.button(row,'Use current job',lambda e=job:e.setPlainText(self.job.toPlainText()))
        if name=='Project Studio': self.button(l,'Inspect project ZIP (text only)',lambda e=facts:load_zip(self,e))
        output=self.editor(l,'Your result will appear here. Review before using.',height=260)
        self.extra_editors.extend([role,facts,job,extra,output])
        def generate(p=picker,r=role,f=facts,j=job,x=extra,o=output,la=lang):
            task=p.currentText()
            callback=(lambda value: show_interview(o,value)) if task in ('Interview questions','Project viva') else o.setPlainText
            if self.consent(): self.start(run_task,callback,task,r.toPlainText(),f.toPlainText(),j.toPlainText(),x.toPlainText(),la.currentText())
        self.button(l,'Generate guidance',generate)
        row=QHBoxLayout(); l.addLayout(row)
        self.button(row,'Copy',lambda e=output:self.copy(e))
        self.button(row,'Save text / Markdown',lambda e=output:save_text(self,e))
        self.button(row,'Export report PDF',lambda e=output:save_report(self,e,'pdf'))
        self.button(row,'Export Word',lambda e=output:save_report(self,e,'docx'))
    l=self.page('Presentation Studio','Create a project presentation','Enter actual project details, generate editable slides, review the outline, then export PowerPoint.')
    self.ppt_title=self.editor(l,'Project title',height=50); self.ppt_facts=self.editor(l,'Actual project details: problem, technologies, architecture, implementation, tests and results',height=200)
    self.ppt_count=QComboBox(); self.ppt_count.addItems(['6','8','10','15','20']); l.addWidget(QLabel('Number of slides')); l.addWidget(self.ppt_count)
    self.ppt_theme=QComboBox(); self.ppt_theme.addItems(['Ocean','Forest','Ink','Midnight','Minimal']); l.addWidget(QLabel('Slide theme')); l.addWidget(self.ppt_theme)
    self.ppt_language=QComboBox(); self.ppt_language.addItems(['English','Telugu','Hindi']); l.addWidget(self.ppt_language)
    self.ppt_output=self.editor(l,'Editable slide outline (JSON): includes diagram nodes and connections',height=260)
    self.extra_editors.extend([self.ppt_title,self.ppt_facts,self.ppt_output])
    self.button(l,'Generate slide outline',lambda:generate_ppt(self))
    self.button(l,'Export editable PowerPoint (.pptx)',lambda:save_ppt(self))
    l=self.page('Progress Studio','Track your preparation','Check off completed milestones. This is a self-reported progress measure, not a hiring probability.')
    milestones=['Choose a target role','Review resume','Identify missing skills','Complete a learning module','Build a relevant project','Test and document project','Practice technical interview','Practice HR interview','Prepare application documents','Submit a reviewed application']
    self.progress_boxes=[]; path=Path.home()/'AI-Career-Assistant-Data'/'progress_v8.json'
    try: saved=json.loads(path.read_text(encoding='utf-8'))
    except Exception: saved={}
    label=QLabel(); l.addWidget(label)
    def update(*args):
        data={b.text():b.isChecked() for b in self.progress_boxes}; label.setText(f'{sum(data.values())} / {len(milestones)} milestones completed')
        try: path.parent.mkdir(parents=True,exist_ok=True); path.write_text(json.dumps(data),encoding='utf-8')
        except OSError as e: self.statusBar().showMessage(str(e))
    for m in milestones:
        b=QCheckBox(m); b.setChecked(bool(saved.get(m))); l.addWidget(b); self.progress_boxes.append(b); b.toggled.connect(update)
    update(); l.addStretch()

def show_interview(editor,value):
    # Keep the underlying text available for copy and document export.
    import re
    parts=[]
    for line in value.splitlines():
        safe=escape(line)
        if not line.strip():
            parts.append('<p style="margin:3px">&nbsp;</p>')
        elif re.match(r'^Q\d+\.',line):
            parts.append('<p style="font-weight:600;color:#145ca5;margin:12px 0 6px">'+safe+'</p>')
        elif line.startswith('─'):
            continue
        elif line.isupper():
            parts.append('<p style="font-size:16px;font-weight:600;color:#145ca5;margin:10px 0 5px">'+safe+'</p>')
        elif ':' in line and line.split(':',1)[0] in ('Answer','Example','Tip','సమాధానం','ఉదాహరణ','సూచన','उत्तर','उदाहरण','सुझाव'):
            label,body=line.split(':',1)
            parts.append('<p style="margin:5px 0"><b>'+escape(label)+':</b>'+escape(body)+'</p>')
        else:
            parts.append('<p>'+safe+'</p>')
    editor.setHtml(''.join(parts))

def load_zip(self,e):
    path,_=QFileDialog.getOpenFileName(self,'Select project ZIP','','ZIP (*.zip)')
    if path:
        try: e.setPlainText(inspect_zip(path))
        except Exception as exc: self.error(exc)

def save_text(self,e):
    if not e.toPlainText().strip(): return self.error('Generate or enter text first.')
    path,_=QFileDialog.getSaveFileName(self,'Save draft','Draft.md','Markdown (*.md);;Text (*.txt)')
    if path:
        try: Path(path).write_text(e.toPlainText(),encoding='utf-8')
        except Exception as exc: self.error(exc)

def save_report(self,e,ext):
    if not e.toPlainText().strip(): return self.error('Generate or enter text first.')
    path,_=QFileDialog.getSaveFileName(self,'Save report','Report.'+ext,ext.upper()+' (*.'+ext+')')
    if path:
        try: export_document(e.toPlainText(),path if path.lower().endswith('.'+ext) else path+'.'+ext,'Modern Blue')
        except Exception as exc: self.error(exc)

def generate_ppt(self):
    if self.consent(): self.start(slide_plan,lambda s:self.ppt_output.setPlainText(json.dumps(json.loads(s),ensure_ascii=False,indent=2)),self.ppt_title.toPlainText(),self.ppt_facts.toPlainText(),int(self.ppt_count.currentText()),self.ppt_language.currentText())

def save_ppt(self):
    if not self.confirm('Have you reviewed titles, bullets, diagram connections and speaker notes for accuracy?'): return
    try:
        slides=json.loads(self.ppt_output.toPlainText()); path,_=QFileDialog.getSaveFileName(self,'Save presentation','Project.pptx','PowerPoint (*.pptx)')
        if path: export_ppt(slides,path if path.lower().endswith('.pptx') else path+'.pptx',self.ppt_theme.currentText())
    except Exception as exc: self.error(exc)
