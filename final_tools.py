"""Local document exports, preview and application records."""
import json, re
from pathlib import Path
from html import escape
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from resume_engine import HEADINGS, URL, linkify

TEMPLATES={'Classic':('#222222',11,48),'Modern Blue':('#175CA8',10.5,42),'Compact':('#333333',9.5,34)}
TEMPLATES.update({name:(color,size,margin) for name,color,size,margin in [
('Executive Navy','#203650',11,48),('Technical Slate','#334155',10,40),('Fresher Teal','#146C70',11,45),('Academic Ink','#273349',11.5,48),('Forest','#28604A',10.5,42),('Burgundy','#783C51',11,45),('Minimal Gray','#484848',10.5,44),('Ocean','#1764A3',10,38),('Cobalt','#274DAD',11,45),('Plum','#633C79',10.5,42),('Charcoal','#252A34',10,36),('Warm Copper','#805032',11,46),('Indigo','#43478B',10.5,40),('Emerald','#21664E',10,38),('Steel','#475B70',11,44),('Midnight','#172B45',10.5,46),('Simple Black','#111111',12,48)]})
def lines(text):
    for i,line in enumerate(text.strip().splitlines()):
        line=re.sub(r'^#{1,6}\s+','',line.strip()).strip('*')
        yield line, ('heading' if line.lower().rstrip(':') in HEADINGS else 'name' if i==0 and len(line)<65 and '@' not in line and not URL.search(line) else 'body')
def preview_html(text,template):
    color,size,_=TEMPLATES[template]; parts=[]
    for line,kind in lines(text):
        if kind=='heading': parts.append(f'<p style="color:{color};font-weight:bold;margin-top:10px">{escape(line)}</p>')
        elif kind=='name': parts.append(f'<h2>{escape(line)}</h2>')
        else: parts.append(f'<p style="margin:2px 0">{escape(line) or "&nbsp;"}</p>')
    return f'<div style="font-family:Arial;font-size:{size}pt;color:#222">'+''.join(parts)+'</div>'
def add_links(p,line):
    pos=0
    for m in URL.finditer(line):
        p.add_run(line[pos:m.start()]); label=m.group().rstrip('.,;!)]}'); target=label if label.lower().startswith(('https://','http://')) else 'https://'+label
        h=OxmlElement('w:hyperlink'); h.set(qn('r:id'),p.part.relate_to(target,RT.HYPERLINK,is_external=True)); r=OxmlElement('w:r'); prop=OxmlElement('w:rPr'); col=OxmlElement('w:color'); col.set(qn('w:val'),'175CA8'); prop.append(col); r.append(prop); t=OxmlElement('w:t'); t.text=label; r.append(t); h.append(r); p._p.append(h); p.add_run(m.group()[len(label):]); pos=m.end()
    p.add_run(line[pos:])
def export_document(text,path,template):
    if not text.strip(): raise ValueError('Empty resume')
    color,size,margin=TEMPLATES[template]; path=Path(path)
    if path.suffix.lower()=='.docx':
        d=Document(); sec=d.sections[0]; sec.page_width=Inches(8.27); sec.page_height=Inches(11.69)
        sec.top_margin=sec.bottom_margin=sec.left_margin=sec.right_margin=Pt(margin)
        for name in ['Normal','Heading 1','Title']:
            st=d.styles[name]; st.font.name='Arial'; st.font.size=Pt(size if name=='Normal' else size+2 if name=='Heading 1' else size+7); st.font.color.rgb=RGBColor.from_string(color[1:] if name!='Normal' else '222222'); st.paragraph_format.space_after=Pt(3); st.paragraph_format.space_before=Pt(5 if name=='Heading 1' else 0)
        for line,kind in lines(text):
            if not line: continue
            p=d.add_paragraph(style={'heading':'Heading 1','name':'Title','body':'Normal'}[kind]); add_links(p,line)
        d.save(path)
    elif path.suffix.lower()=='.pdf':
        body=ParagraphStyle('body',fontName='Helvetica',fontSize=size,leading=size*1.3,spaceAfter=3)
        heading=ParagraphStyle('heading',parent=body,fontName='Helvetica-Bold',fontSize=size+1,textColor=colors.HexColor(color),spaceBefore=7,keepWithNext=True)
        name=ParagraphStyle('name',parent=heading,fontSize=size+7,leading=size+10)
        story=[Paragraph(linkify(line),{'body':body,'heading':heading,'name':name}[kind]) if line else Spacer(1,3) for line,kind in lines(text)]
        SimpleDocTemplate(str(path),pagesize=A4,leftMargin=margin,rightMargin=margin,topMargin=margin,bottomMargin=margin).build(story)
    else: raise ValueError('Choose PDF or DOCX')
    return str(path)
def mask_contacts(text):
    text=re.sub(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}','[EMAIL]',text)
    return re.sub(r'(?<!\w)\+?\d[\d ()\-.]{8,22}\d(?!\w)',lambda m:'[PHONE]' if 10<=len(re.sub(r'\D','',m.group()))<=15 else m.group(),text)
def load_jobs(path):
    path=Path(path)
    if not path.exists(): return []
    data=json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data,list) or any(not isinstance(j,dict) or not all(isinstance(j.get(k),str) for k in ('company','role','notes','status')) for j in data): raise ValueError('Invalid job data')
    return data
def save_jobs(path,jobs):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True); temp=path.with_suffix('.tmp'); temp.write_text(json.dumps(jobs,ensure_ascii=False,indent=2),encoding='utf-8'); temp.replace(path)
