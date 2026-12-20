"""کلاینت مستقل تصحیح هوشمند — جدا از تولید سؤال (dashboard.ai) و تشخیص چهره (face)."""
import time

from django.conf import settings
from openai import OpenAI


class GradingClientError(Exception):
    pass


class AIGradingClient:
    def __init__(self, config=None):
        self.config = config or settings.AI_ESSAY_GRADING
        if not self.config.get('API_KEY'):
            raise GradingClientError('کلید API تنظیم نشده است (متغیر محیطی GAPGPT_API_KEY).')
        self._client = OpenAI(
            api_key=self.config['API_KEY'],
            base_url=self.config['BASE_URL'],
            timeout=self.config.get('TIMEOUT', 90),
        )

    def complete(self, system_prompt, user_prompt):
        last = None
        retries = self.config.get('MAX_RETRIES', 2)
        for attempt in range(retries + 1):
            try:
                resp = self._client.chat.completions.create(
                    model=self.config['MODEL'],
                    messages=[
                        {'role': 'system', 'content': system_prompt},
                        {'role': 'user', 'content': user_prompt},
                    ],
                    max_tokens=self.config.get('MAX_TOKENS', 2048),
                    temperature=self.config.get('TEMPERATURE', 0.2),
                    top_p=self.config.get('TOP_P', 0.9),
                )
                return resp.choices[0].message.content
            except Exception as e:  # noqa: BLE001
                last = e
                if attempt < retries:
                    time.sleep(self.config.get('RETRY_DELAY', 2) * (attempt + 1))
        raise GradingClientError(str(last))