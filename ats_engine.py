"""Local, domain-independent resume matching heuristic; not an employer ATS."""
import re
import unicodedata
from collections import Counter

STOP = set('a an the and or of to in on for with as at by from is are be been being will would should must can may you your our we their they have has had this that these those it its using use work working role job position candidate candidates required requirements preferred preference qualification qualifications skills skill experience experienced year years ability strong excellent good knowledge understanding familiarity proficient proficiency relevant related including such responsibilities responsibility duties team opportunity company apply application looking seeking hiring internship intern full time part day days location salary benefits'.split())
ALIASES = {'js':'javascript','ts':'typescript','ms excel':'excel','microsoft excel':'excel','ms office':'microsoft office','nodejs':'node.js','reactjs':'react','postgres':'postgresql','k8s':'kubernetes','ml':'machine learning','nlp':'natural language processing','ai':'artificial intelligence','seo':'search engine optimization','hr':'human resources','c plus plus':'c++','c sharp':'c#'}
PHRASES = ('machine learning','deep learning','natural language processing','artificial intelligence','data analysis','data visualization','project management','customer service','human resources','digital marketing','search engine optimization','social media','content writing','financial reporting','financial modeling','financial modelling','risk management','network security','incident response','log analysis','threat detection','vulnerability assessment','penetration testing','cloud security','ethical hacking','burp suite','power bi','microsoft office','rest api','communication skills','problem solving','quality assurance','supply chain','inventory management','business development','generative ai','patient care','lesson planning','account management','market research','user research','graphic design','sales forecasting')
TOKEN = re.compile(r'(?<!\w)[a-z][a-z0-9]*(?:[.+#/-][a-z0-9+#]+|[+#]+)*(?!\w)')

def normalize(text):
    text=unicodedata.normalize('NFKC',text).casefold()
    text=re.sub(r'[–—‐‑]', '-', text)
    text=re.sub(r'\s+', ' ', text).strip()
    for a,b in sorted(ALIASES.items(),key=lambda p:-len(p[0])):
        text=re.sub(r'(?<![\w+#])'+re.escape(a)+r'(?![\w+#])',b,text)
    return text

def contains(text, keyword):
    return bool(re.search(r'(?<![\w+#])'+re.escape(keyword)+r'(?![\w+#])',text))

def extract_requirements(job):
    # Prefer explicitly labelled requirements; otherwise use the full description.
    lines=job.splitlines(); selected=[]; active=False
    for line in lines:
        if re.match(r'^\s*(?:required skills|requirements|qualifications|preferred skills|technical skills|essential skills|must have|eligibility)\s*[:\-]?\s*',line,re.I):
            active=True
        elif re.match(r'^\s*(?:benefits|about us|about the company|how to apply|salary|responsibilities)\s*[:\-]?\s*$',line,re.I):
            active=False
        if active: selected.append(line)
    text=normalize('\n'.join(selected) if selected else job)
    phrases=[p for p in PHRASES if contains(text,p)]
    remaining=text
    for p in sorted(phrases,key=len,reverse=True):
        remaining=re.sub(r'(?<!\w)'+re.escape(p)+r'(?!\w)',' ',remaining)
    counts=Counter(t for t in TOKEN.findall(remaining) if t not in STOP and (len(t)>=3 or t in {'c','r','go','ui','ux','qa','bi'}))
    words=[w for w,_ in counts.most_common(25)]
    return list(dict.fromkeys(phrases+words))[:30]

def analyze_resume(resume, job_description):
    if not resume.strip(): raise ValueError('Resume is empty.')
    if not job_description.strip(): raise ValueError('Job description is empty.')
    text=normalize(resume)
    required=extract_requirements(job_description)
    matched=[k for k in required if contains(text,k)]
    missing=[k for k in required if k not in matched]
    keyword=100*len(matched)/len(required) if required else None
    groups={'Education':('education','academic','qualifications'),'Skills':('skills','competencies','expertise'),'Experience or Projects':('experience','internship','projects','employment','work history'),'Summary':('summary','objective','profile')}
    found=[name for name,terms in groups.items() if any(contains(text,t) for t in terms)]
    structure=100*len(found)/len(groups)
    email=bool(re.search(r'[\w.+-]+@[\w.-]+\.[a-z]{2,}',resume,re.I))
    phone=any(10<=len(re.sub(r'\D','',m.group()))<=15 for m in re.finditer(r'(?<!\w)\+?\d[\d ()\-.]{8,22}\d(?!\w)',resume))
    contact=50*(email+phone)
    score=round(.7*keyword+.2*structure+.1*contact) if keyword is not None else None
    suggestions=[]
    if missing: suggestions.append('Review missing terms; add only skills or experience you can verify. Otherwise treat them as learning goals.')
    if len(found)<len(groups): suggestions.append('Review standard resume section headings where relevant.')
    if not email or not phone: suggestions.append('Check that appropriate contact information is present.')
    return dict(ats_score=score,keyword_score=keyword,structure_score=structure,contact_score=contact,matched_skills=matched,missing_skills=missing,sections_found=found,required_skills=required,suggestions=suggestions,limitations='Extracted terms are candidates, not verified job requirements. Text matching cannot verify proficiency, formatting, eligibility or employer ATS results.')

if __name__=='__main__':
    examples=[('Software Developer','Python, JavaScript, SQL','Python, JavaScript, SQL, Docker'),('Marketing','SEO, content writing','SEO, content writing, Google Analytics'),('Finance','Excel, financial reporting','Excel, financial reporting, SAP')]
    for role, skills, requirements in examples:
        r=analyze_resume('Summary\nEducation\nSkills: '+skills+'\nProjects\nuser@example.com\n9876543210','Required skills: '+requirements)
        print(role, '| ATS:',r['ats_score'],'| Matched:',', '.join(r['matched_skills']),'| Review:',', '.join(r['missing_skills']))
    print('Universal ATS engine ready.')
