"""Run inside the web container against disposable local Neo4j only."""
import json, os, urllib.request, urllib.error
from app.store import Store
assert os.environ['NEO4J_URI']=='bolt://neo4j:7687', 'Refusing integration test against any other database'
store=Store()
store.init()
store.init()  # constraint setup must be idempotent

def request(path,payload=None,token=None):
    headers={'Content-Type':'application/json'}
    if token: headers['Authorization']='Bearer '+token
    req=urllib.request.Request('http://localhost:8000'+path,data=json.dumps(payload).encode() if payload is not None else None,headers=headers)
    with urllib.request.urlopen(req) as r:
        return r.status,json.loads(r.read())

payload={'answers':{'q1':'Beginner','q2':['Having fun','Learning new skills'],'q6':{'Communication':'4'},'q49':{'score':9,'explanation':'Friendly people'},'q50':'Local integration test'}}
status,result=request('/api/forms/member-feedback/submissions',payload)
assert status==201
sid=result['id']
_,section=request('/api/forms/section-1/submissions',{'answers':{'q1':'Beginner'}})
try:
    with store.driver.session(database=store.database) as session:
        record=session.run('MATCH (s:Submission:MemberFeedback {id:$id}) RETURN s.original_json AS json',id=sid).single()
        assert json.loads(record['json'])==payload
        assert session.run('MATCH (s:Submission {id:$id})-[:SELECTED]->(o:Option) RETURN count(o) AS n',id=sid).single()['n']==5
        assert session.run('MATCH (s:Submission:Section1Feedback {id:$id}) RETURN count(s) AS n',id=section['id']).single()['n']==1
        # Every option belongs to its own question, including matrix aspects.
        assert session.run('MATCH (s:Submission {id:$id})-[:SELECTED]->(o:Option)<-[:HAS_OPTION]-(q:Question) WHERE q.key=o.question RETURN count(o) AS n',id=sid).single()['n']==5
        before=session.run('MATCH (o:Option) RETURN count(o) AS n').single()['n']
        # Retry a duplicate ID: uniqueness failure must leave no extra options.
        try:
            store.save('MemberFeedback',{'id':sid,'form':'member-feedback','original_json':'{}'},[{'question':'q1','title':'Experience','value':'SHOULD_NOT_EXIST'}])
            raise AssertionError('Expected uniqueness constraint')
        except Exception as exc:
            assert 'Constraint' in type(exc).__name__
        assert session.run('MATCH (o:Option) RETURN count(o) AS n').single()['n']==before
    status,analytics=request('/api/analytics/member-feedback',token=os.environ['ADMIN_TOKEN'])
    assert status==200 and any(x['question']=='q1' and x['option']=='Beginner' and x['count']>=1 for x in analytics['counts'])
    try:
        request('/api/analytics/member-feedback')
        raise AssertionError('Expected unauthorised response')
    except urllib.error.HTTPError as exc:
        assert exc.code==401
    print('PASS: local HTTP forms, stored JSON, graph labels, scoped choices, constraints, rollback and protected analytics')
finally:
    with store.driver.session(database=store.database) as session:
        session.run('MATCH (s:Submission) WHERE s.id IN $ids DETACH DELETE s',ids=[sid,section['id']]).consume()
    store.close()
