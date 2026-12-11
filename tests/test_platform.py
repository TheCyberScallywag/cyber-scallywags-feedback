import json
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.domain import QUESTIONS, FORMS

class FakeStore:
    def __init__(self): self.saved=[]
    def save(self,*args): self.saved.append(args)
    def analytics(self,form): return [{'question':'q1','option':'Beginner','count':1}]
    def ready(self): pass

@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv('ADMIN_TOKEN','test-admin')
    store=FakeStore()
    app.state.store=store
    from contextlib import asynccontextmanager
    @asynccontextmanager
    async def offline(app):
        yield
    monkeypatch.setattr(app.router, "lifespan_context", offline)
    with TestClient(app) as c:
        yield c,store

def test_survey_and_forms(client):
    c,_=client
    assert [q['number'] for q in QUESTIONS]==list(range(1,56))
    assert len(FORMS)==12
    assert len({v[0] for v in FORMS.values()})==12
    assert sum(len(v[1]) for k,v in FORMS.items() if k!='member-feedback')==55
    for slug in FORMS:
        assert c.get('/forms/'+slug).status_code==200
        assert c.get('/api/forms/'+slug).status_code==200
    assert c.get('/').status_code==200

def test_graph_projection_and_original(client):
    c,s=client
    payload={'answers':{'q1':'Beginner','q2':['Learning new skills','Having fun'],'q6':{'Communication':'4','Sense of belonging':'Not applicable'},'q49':{'score':9,'explanation':'Helpful people'},'q50':'<script>alert(1)</script>'}}
    r=c.post('/api/forms/member-feedback/submissions',json=payload)
    assert r.status_code==201
    label,record,choices=s.saved[0]
    assert label=='MemberFeedback'
    assert json.loads(record['original_json'])==payload
    assert len(choices)==6
    assert any(x['question']=='q6:Communication' for x in choices)
    assert all(x['question']!='q50' for x in choices)

@pytest.mark.parametrize('answers',[{}, {'q999':'x'},{'q1':'made up'},{'q2':'Having fun'},{'q2':['Having fun','Having fun']},{'q6':{'Bad aspect':'1'}},{'q6':{'Communication':4}},{'q49':{'score':True}},{'q49':{'score':11}},{'q50':'x'*10001},{'q50':False},{'q50':'   '},{'q2':[]}])
def test_invalid(client,answers):
    c,s=client
    assert c.post('/api/forms/member-feedback/submissions',json={'answers':answers}).status_code==422
    assert not s.saved

def test_section_boundary(client):
    c,s=client
    assert c.post('/api/forms/section-1/submissions',json={'answers':{'q5':'Good'}}).status_code==422
    assert c.post('/api/forms/section-1/submissions',json={'answers':{'q1':'Beginner'}}).status_code==201
    assert s.saved[0][0]=='Section1Feedback'

def test_every_question_valid(client):
    c,s=client
    answers={}
    for q in QUESTIONS:
        answers[q['id']] = {'text':'Honest feedback','single':q['options'][0] if q['options'] else None,'multi':q['options'][:2],'matrix':{a:'5' for a in q['options']},'rating':{'score':10,'explanation':'Great'}}[q['kind']]
    assert c.post('/api/forms/member-feedback/submissions',json={'answers':answers}).status_code==201
    assert len(s.saved)==1

def test_admin_and_health(client):
    c,_=client
    assert c.get('/api/analytics/member-feedback').status_code==401
    assert c.get('/api/analytics/member-feedback',headers={'Authorization':'Bearer wrong'}).status_code==401
    assert c.get('/api/analytics/member-feedback',headers={'Authorization':'Bearer test-admin'}).json()['counts'][0]['count']==1
    assert c.get('/health/live').status_code==200
    assert c.get('/health/ready').status_code==200
    assert c.get('/forms/nope').status_code==404

def test_size_and_storage_failure(client,monkeypatch):
    c,s=client
    assert c.post('/api/forms/member-feedback/submissions',content='x'*131073).status_code==413
    def fail(*args): raise RuntimeError('secret database password')
    monkeypatch.setattr(s,'save',fail)
    r=c.post('/api/forms/member-feedback/submissions',json={'answers':{'q1':'Beginner'}})
    assert r.status_code==503
    assert 'secret' not in r.text


def test_constraint_and_transaction_queries():
    from app.store import Store,CONSTRAINTS
    assert len(CONSTRAINTS)==4
    class Result:
        def consume(self): pass
    calls=[]
    class Tx:
        def run(self,query,**params):
            calls.append((query,params));return Result()
    class Session:
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def execute_write(self,fn): return fn(Tx())
    class Driver:
        def session(self,**kwargs): return Session()
    store=Store.__new__(Store);store.driver=Driver();store.database='neo4j'
    store.save('Section1Feedback',{'id':'id','form':'section-1','original_json':'{}'},[{'question':'q1','title':'Experience','value':'Beginner'}])
    assert ':Submission:Section1Feedback' in calls[0][0]
    assert 'MERGE (o:Option {survey:$survey, question:c.question, value:c.value})' in calls[1][0]
    assert calls[1][1]['choices'][0]['value']=='Beginner'
    assert len(calls)==2
    assert 'email:$email' in calls[0][0] and calls[0][1]['email'] is None
    store.save('Section1Feedback',{'id':'id','form':'section-1','original_json':'{}','respondent':'ab'*16},[])
    assert 'MERGE (r:Respondent {survey:$survey, id:$respondent})' in calls[3][0]
    assert calls[3][1]['respondent']=='ab'*16

def test_optional_email(client):
    c,s=client
    assert c.post('/api/forms/section-1/submissions',json={'answers':{'q1':'Beginner'},'email':'sam@example.org'}).status_code==201
    assert s.saved[0][1]['email']=='sam@example.org'
    assert json.loads(s.saved[0][1]['original_json'])=={'answers':{'q1':'Beginner'}}
    assert c.post('/api/forms/section-1/submissions',json={'answers':{'q1':'Beginner'}}).status_code==201
    assert s.saved[1][1]['email'] is None
    for bad in ['','nope','a@b','a b@c.de','a@b@c.de','x'*250+'@b.de',5]:
        assert c.post('/api/forms/section-1/submissions',json={'answers':{'q1':'Beginner'},'email':bad}).status_code==422
    assert c.post('/api/forms/section-1/submissions',json={'answers':{},'email':'sam@example.org'}).status_code==422
    assert len(s.saved)==2

def test_respondent_grouping(client):
    c,s=client
    rid='0123456789abcdef'*2
    assert c.post('/api/forms/section-1/submissions',json={'answers':{'q1':'Beginner'},'respondent':rid}).status_code==201
    assert c.post('/api/forms/member-feedback/submissions',json={'answers':{'q1':'Beginner'},'respondent':rid}).status_code==201
    assert [x[1]['respondent'] for x in s.saved]==[rid,rid]
    assert json.loads(s.saved[0][1]['original_json'])=={'answers':{'q1':'Beginner'}}
    assert c.post('/api/forms/section-1/submissions',json={'answers':{'q1':'Beginner'}}).status_code==201
    assert s.saved[2][1]['respondent'] is None
    for bad in ['short','G'*32,'A'*32,123,"x' OR 1=1"]:
        assert c.post('/api/forms/section-1/submissions',json={'answers':{'q1':'Beginner'},'respondent':bad}).status_code==422
    assert len(s.saved)==3
