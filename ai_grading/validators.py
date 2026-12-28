import json
import re
from decimal import Decimal, InvalidOperation


class AIValidationError(Exception):
    pass


def _extract_json(raw):
    text = (raw or "").strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            raise AIValidationError("خروجی JSON معتبر نیست.")
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            raise AIValidationError("خروجی JSON معتبر نیست.")


def _as_list(value):
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
        raise AIValidationError("strengths/mistakes باید فهرست رشته باشند.")
    return value


def validate_grading_result(raw, *, max_score):
    data = _extract_json(raw)
    if not isinstance(data, dict):
        raise AIValidationError("خروجی باید یک شیء JSON باشد.")
    try:
        score = Decimal(str(data.get("score")))
    except (InvalidOperation, TypeError):
        raise AIValidationError("نمره عددی معتبر نیست.")
    if score < 0 or score > Decimal(str(max_score)):
        raise AIValidationError(f"نمره خارج از بازه ۰ تا {max_score} است.")
    reason = data.get("reason")
    feedback = data.get("feedback")
    if not isinstance(reason, str) or not reason.strip():
        raise AIValidationError("reason الزامی است.")
    if not isinstance(feedback, str) or not feedback.strip():
        raise AIValidationError("feedback الزامی است.")
    coverage = data.get("criteria_coverage", 0)
    try:
        coverage = float(coverage)
    except (TypeError, ValueError):
        raise AIValidationError("criteria_coverage عددی نیست.")
    if not (0 <= coverage <= 100):
        raise AIValidationError("criteria_coverage باید بین ۰ تا ۱۰۰ باشد.")
    return {
        "score": float(score), "reason": reason.strip(),
        "strengths": _as_list(data.get("strengths")),
        "mistakes": _as_list(data.get("mistakes")),
        "criteria_coverage": coverage, "feedback": feedback.strip(),
    }