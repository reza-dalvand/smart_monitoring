import json


def build_messages(*, answer, max_score):
    q = answer.question
    system = (
        "تو یک دستیار تصحیح آموزشی هستی. پاسخ تشریحی دانش‌آموز را فقط بر اساس "
        "پاسخ مورد انتظار معلم و معیارهای بارم‌بندی ارزیابی کن. "
        f"نمره باید عددی بین 0 و {max_score} باشد. "
        "فقط و فقط یک JSON معتبر با این ساختار برگردان (بدون متن اضافه، بدون markdown): "
        '{"score": number, "reason": string, "strengths": [string], "mistakes": [string], '
        '"criteria_coverage": number(0-100), "feedback": string}. '
        "reason/feedback/strengths/mistakes به فارسی باشند."
    )
    user = json.dumps({
        "question": q.text,
        "expected_answer": q.expected_answer,
        "rubric": q.rubric,
        "grading_notes": q.grading_notes,
        "student_answer": answer.text,
        "max_score": float(max_score),
    }, ensure_ascii=False)
    return system, user