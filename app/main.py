import json, os, secrets
from contextlib import asynccontextmanager
from uuid import uuid4
from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.templating import Jinja2Templates
from pathlib import Path
from app.domain import FORMS, Submission, validate
from app.store import Store

@asynccontextmanager
async def lifespan(app):
    app.state.store = Store()
    try:
        yield
    finally:
        app.state.store.close()

app = FastAPI(title='Cyber Scallywags Feedback', lifespan=lifespan)
templates = Jinja2Templates(directory=str(Path(__file__).parent / 'templates'))
security = HTTPBearer(auto_error=False)

def admin(credentials: HTTPAuthorizationCredentials | None = Depends(security)):
    token = os.getenv('ADMIN_TOKEN','')
    if not token or not credentials or not secrets.compare_digest(credentials.credentials,token):
        raise HTTPException(401,'Administrator token required')

def form_exists(form):
    if form not in FORMS:
        raise HTTPException(404,'Unknown form')

@app.middleware('http')
async def security_headers(request, call_next):
    # Bound the actual body, including chunked requests, before JSON parsing.
    if request.method == 'POST':
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body)>131072:
                return JSONResponse({'detail':'Submission exceeds 128 KiB'},status_code=413)
        request._body = bytes(body)
    response = await call_next(request)
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['Referrer-Policy']='no-referrer'
    response.headers['Cache-Control']='no-store'
    response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"
    return response

@app.get('/', response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse(request=request,name='index.html',context={'forms':FORMS})

@app.get('/forms/{form}',response_class=HTMLResponse)
def web_form(request: Request,form: str):
    form_exists(form)
    return templates.TemplateResponse(request=request,name='form.html',context={'form':form,'questions':FORMS[form][1]})

@app.get('/api/forms/{form}')
def schema(form: str):
    form_exists(form)
    return {'form':form,'label':FORMS[form][0],'questions':FORMS[form][1]}

@app.post('/api/forms/{form}/submissions',status_code=201)
def submit(form: str, payload: Submission, request: Request):
    form_exists(form)
    try:
        choices = validate(form,payload)
    except ValueError as exc:
        raise HTTPException(422,str(exc))
    record = {'id':str(uuid4()),'form':form,'respondent':payload.respondent,'email':payload.email,'original_json':json.dumps(payload.model_dump(exclude={'respondent','email'}),ensure_ascii=False,separators=(',',':'))}
    try:
        request.app.state.store.save(FORMS[form][0],record,choices)
    except Exception:
        raise HTTPException(503,'Feedback storage unavailable; please try again later')
    return {'id':record['id'],'message':'Thank you for helping us Play, Learn, Share and Grow.'}

@app.get('/api/analytics/{form}',dependencies=[Depends(admin)])
def analytics(form: str,request: Request):
    form_exists(form)
    try:
        return {'form':form,'counts':request.app.state.store.analytics(form)}
    except Exception:
        raise HTTPException(503,'Analytics unavailable')

@app.get('/health/live')
def live():
    return {'status':'ok'}

@app.get('/health/ready')
def ready(request: Request):
    try:
        request.app.state.store.ready()
    except Exception:
        raise HTTPException(503,'Database unavailable')
    return {'status':'ready'}
