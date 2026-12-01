"""Server-side Gemini client. No credentials shipped."""
import os, time, threading
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parent / '.env')
_lock=threading.Lock()
_client=None
_working=None
_models=None

def ask_ai(prompt):
    global _client,_working,_models
    if not prompt: raise ValueError('Enter something to analyze.')
    key=os.getenv('GEMINI_API_KEY','').strip()
    if not key: raise ValueError('AI key missing. Open Settings help and configure GEMINI_API_KEY in .env. Offline ATS and exports still work.')
    from google import genai
    from google.genai import types
    with _lock:
        if _client is None: _client=genai.Client(api_key=key,http_options=types.HttpOptions(timeout=30000))
        primary=os.getenv('GEMINI_MODEL','gemini-3.5-flash-lite')
        tried=set()
        def attempt(names):
            global _working
            for name in names:
                if not name or name in tried: continue
                tried.add(name)
                for i in range(2):
                    try:
                        response=_client.models.generate_content(model=name,contents=prompt)
                        if response.text: _working=name; return response.text
                        break
                    except Exception as e:
                        code=getattr(e,'code',None)
                        if code in (500,502,503,504) and i==0: time.sleep(1); continue
                        if code in (404,429,500,502,503,504): break
                        if code in (401,403): raise RuntimeError('Gemini access denied. Check your API key and account permissions.') from None
                        raise RuntimeError('AI request failed. Check your connection and API configuration.') from None
            return None
        text=attempt([_working,primary])
        if text: return text
        if _models is None:
            try: _models=[m.name.removeprefix('models/') for m in _client.models.list() if 'generateContent' in (m.supported_actions or []) and 'flash' in m.name and not any(s in m.name for s in ('image','tts','audio','live'))]
            except Exception: raise RuntimeError('Could not list AI models. Check network, key and API quota.') from None
        text=attempt(_models[:3])
        if text: return text
        raise RuntimeError('Gemini is busy or quota is unavailable. Retry later, or use offline ATS and export.')
