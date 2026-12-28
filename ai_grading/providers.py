import json

from django.conf import settings


class BaseGradingProvider:
    name = "base"

    def grade(self, *, system, user, max_score):
        raise NotImplementedError


class GapGPTProvider(BaseGradingProvider):
    """OpenAI-compatible؛ کلید فقط از env. قابل تعویض با هر provider دیگر."""
    name = "gapgpt"

    def __init__(self, config):
        self.config = config

    def grade(self, *, system, user, max_score):
        from openai import OpenAI
        client = OpenAI(
            api_key=self.config["API_KEY"],
            base_url=self.config["BASE_URL"],
            timeout=self.config.get("TIMEOUT", 90),
            max_retries=0,                      # retry در سطح Job پایدار 관리 می‌شود
        )
        resp = client.chat.completions.create(
            model=self.config["MODEL"],
            messages=[{"role": "system", "content": system},
                      {"role": "user", "content": user}],
            temperature=self.config.get("TEMPERATURE", 0.2),
            max_tokens=self.config.get("MAX_TOKENS", 2048),
        )
        return resp.choices[0].message.content or ""


class MockProvider(BaseGradingProvider):
    name = "mock"

    def grade(self, *, system, user, max_score):
        half = float(max_score) / 2
        return json.dumps({
            "score": half, "reason": "پاسخ نسبی با معیارها (mock)",
            "strengths": ["ساختار مناسب"], "mistakes": ["جزئیات ناقص"],
            "criteria_coverage": 50, "feedback": "بازخورد آزمایشی",
        }, ensure_ascii=False)


def get_provider():
    config = settings.AI_ESSAY_GRADING
    if config.get("MOCK"):
        return MockProvider()
    return GapGPTProvider(config)