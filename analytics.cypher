// Parameters in Neo4j Browser:
:param form => 'member-feedback';
:param survey => 'cyber-scallywags-v1';
// Question-scoped selection frequencies (includes matrix aspects and 0–10 scores)
MATCH (s:Submission {form:$form, survey:$survey})-[:SELECTED]->(o:Option)
RETURN o.question AS question, o.value AS option, count(DISTINCT s) AS selections
ORDER BY question, selections DESC;
// Count submissions separately: empty choices must not disappear from totals.
MATCH (s:Submission {survey:$survey})
RETURN s.form AS form, count(*) AS submissions ORDER BY submissions DESC;
// Co-occurring interests. Direction condition excludes mirror pairs.
MATCH (a:Option)<-[:SELECTED]-(s:Submission {form:$form,survey:$survey})-[:SELECTED]->(b:Option)
WHERE a.question='q17' AND b.question='q17' AND a.value < b.value
RETURN a.value AS first, b.value AS second, count(DISTINCT s) AS members ORDER BY members DESC;
// Recommendation score distribution. No personal free text returned.
MATCH (s:Submission {form:$form,survey:$survey})-[:SELECTED]->(o:Option {question:'q49'})
RETURN toInteger(o.value) AS score,count(DISTINCT s) AS responses ORDER BY score;
// A graph view for Neo4j Browser.
MATCH p=(s:Submission {form:$form,survey:$survey})-[:SELECTED]->(o:Option)<-[:HAS_OPTION]-(q:Question)
RETURN p LIMIT 200;
