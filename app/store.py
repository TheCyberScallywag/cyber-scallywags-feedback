import os
from neo4j import GraphDatabase

CONSTRAINTS = [
 'CREATE CONSTRAINT submission_id IF NOT EXISTS FOR (s:Submission) REQUIRE s.id IS UNIQUE',
 'CREATE CONSTRAINT question_key IF NOT EXISTS FOR (q:Question) REQUIRE (q.survey, q.key) IS UNIQUE',
 'CREATE CONSTRAINT option_key IF NOT EXISTS FOR (o:Option) REQUIRE (o.survey, o.question, o.value) IS UNIQUE',
 'CREATE CONSTRAINT respondent_id IF NOT EXISTS FOR (r:Respondent) REQUIRE (r.survey, r.id) IS UNIQUE',
]
SURVEY = 'cyber-scallywags-v1'
class Store:
    def __init__(self):
        self.driver = GraphDatabase.driver(os.environ['NEO4J_URI'], auth=(os.environ['NEO4J_USERNAME'], os.environ['NEO4J_PASSWORD']))
        self.database = os.getenv('NEO4J_DATABASE','neo4j')
    def close(self):
        self.driver.close()
    def ready(self):
        self.driver.verify_connectivity()
    def init(self):
        with self.driver.session(database=self.database) as session:
            for query in CONSTRAINTS:
                session.run(query).consume()
    def save(self, label, record, choices):
        # label is selected exclusively from the server-owned FORMS registry.
        def write(tx):
            tx.run(f'CREATE (s:Submission:{label} {{id:$id, form:$form, survey:$survey, created_at:datetime(), original_json:$original_json, email:$email}})', id=record['id'], form=record['form'], original_json=record['original_json'], email=record.get('email'), survey=SURVEY).consume()  # a null email stores no property
            if record.get('respondent'):
                # Groups every form sent from the same browser, whatever order they arrive in.
                tx.run('''MATCH (s:Submission {id:$id})
                MERGE (r:Respondent {survey:$survey, id:$respondent}) ON CREATE SET r.first_seen=datetime()
                MERGE (r)-[:SUBMITTED]->(s)''', id=record['id'],survey=SURVEY,respondent=record['respondent']).consume()
            tx.run('''UNWIND $choices AS c
                MATCH (s:Submission {id:$id})
                MERGE (q:Question {survey:$survey, key:c.question}) SET q.title=c.title
                MERGE (o:Option {survey:$survey, question:c.question, value:c.value})
                MERGE (q)-[:HAS_OPTION]->(o)
                MERGE (s)-[:SELECTED]->(o)''', id=record['id'],survey=SURVEY,choices=choices).consume()
        with self.driver.session(database=self.database) as session:
            session.execute_write(write)
    def analytics(self, form):
        with self.driver.session(database=self.database) as session:
            return session.execute_read(lambda tx: [dict(r) for r in tx.run('''
              MATCH (s:Submission {form:$form, survey:$survey})-[:SELECTED]->(o:Option)
              RETURN o.question AS question, o.value AS option, count(DISTINCT s) AS count
              ORDER BY question, count DESC, option''',form=form,survey=SURVEY)])
