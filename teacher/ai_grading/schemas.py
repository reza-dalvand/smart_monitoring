"""استخراج و اعتبارسنجی خروجی ساختاریافته مدل (بدون وابستگی جدید)."""
import json
import re


class GradingValidationError(Exception):
    pass


def extract_json(text):
    if not text:
        raise GradingValidationError('پاسخ مدل خالی است.')
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        pass
    m = re.search(r'\{.*\}', text, re.S)
    if not m:
        raise GradingValidationError('JSON در پاسخ مدل یافت نشد.')
    try:
        return json.loads(m.group(0))
    except (ValueError, TypeError) as e:
        raise GradingValidationError(f'JSON نامعتبر: {e}')


def _num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _str_list(v):
    if not isinstance(v, list):
        return []
    return [str(x) for x in v][:50]


def validate_grading(data, max_score, rubrics):
    if not isinstance(data, dict):
        raise GradingValidationError('ساختار JSON نامعتبر است.')
    max_score = float(max_score)
    score = max(0.0, min(_num(data.get('score'), 0.0), max_score))
    confidence = max(0.0, min(_num(data.get('confidence'), 0.0), 1.0))
    rubric_max = {r['title']: float(r['max_score']) for r in rubrics}
    criteria = []
    for c in (data.get('criteria_scores') or []):
        if not isinstance(c, dict):
            continue
        title = str(c.get('criterion') or c.get('title') or '')
        cap = rubric_max.get(title, max_score)
        cs = max(0.0, min(_num(c.get('score'), 0.0), cap))
        criteria.append({'criterion': title, 'score': cs, 'comment': str(c.get('comment') or '')})
    return {
        'score': round(score, 2),
        'max_score': max_score,
        'criteria_scores': criteria,
        'correct_concepts': _str_list(data.get('correct_concepts')),
        'missing_concepts': _str_list(data.get('missing_concepts')),
        'incorrect_concepts': _str_list(data.get('incorrect_concepts')),
        'grading_explanation': str(data.get('grading_explanation') or ''),
        'confidence': round(confidence, 3),
        'needs_teacher_review': bool(data.get('needs_teacher_review', False)),
    }