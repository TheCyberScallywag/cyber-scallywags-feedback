import json
from pathlib import Path
from pydantic import BaseModel, ConfigDict, Field

QUESTIONS = json.loads(Path(__file__).with_name('survey.json').read_text())
FORMS = {'member-feedback': ('MemberFeedback', QUESTIONS)}
for section in dict.fromkeys(q['section_id'] for q in QUESTIONS):
    FORMS['section-' + section] = ('Section' + section + 'Feedback', [q for q in QUESTIONS if q['section_id'] == section])

class Submission(BaseModel):
    model_config = ConfigDict(extra='forbid')
    answers: dict = Field(min_length=1, max_length=55)

def validate(form, payload):
    questions = {q['id']: q for q in FORMS[form][1]}
    choices = []
    answered = False
    for key, value in payload.answers.items():
        if key not in questions:
            raise ValueError('Unknown question: ' + key)
        q = questions[key]
        if q['kind'] == 'text':
            if not isinstance(value, str) or len(value) > 10000:
                raise ValueError(key + ': expected text up to 10000 characters')
            answered |= bool(value.strip())
        elif q['kind'] == 'matrix':
            if not isinstance(value, dict) or not value or set(value) - set(q['options']):
                raise ValueError(key + ': invalid matrix aspects')
            for aspect, rating in value.items():
                if type(rating) is not str or rating not in ['1','2','3','4','5','Not applicable']:
                    raise ValueError(key + ': invalid matrix rating')
                choices.append(dict(question=key + ':' + aspect, title=q['title'] + ' — ' + aspect, value=rating))
            answered = True
        elif q['kind'] == 'rating':
            if not isinstance(value, dict) or set(value) - {'score','explanation'} or type(value.get('score')) is not int or not 0 <= value['score'] <= 10 or not isinstance(value.get('explanation',''),str) or len(value.get('explanation','')) > 10000:
                raise ValueError(key + ': expected score 0–10 and optional explanation')
            choices.append(dict(question=key,title=q['title'],value=str(value['score'])))
            answered = True
        else:
            values = value if q['kind'] == 'multi' else [value]
            if not isinstance(values,list) or any(type(v) is not str or v not in q['options'] for v in values) or len(values) != len(set(values)):
                raise ValueError(key + ': invalid or repeated option')
            choices.extend(dict(question=key,title=q['title'],value=v) for v in values)
            answered |= bool(values)
    if not answered:
        raise ValueError('Please answer at least one question')
    return choices
