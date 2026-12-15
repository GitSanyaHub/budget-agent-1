"""Клиент DeepSeek (OpenAI-совместимый API): JSON-ответы и вызов инструментов, с повторами и учётом токенов."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass

from openai import OpenAI

from .config import Settings


class LLMError(RuntimeError):
    pass


@dataclass
class LLMResult:
    data: dict
    tokens: int


class DeepSeek:
    def __init__(self, settings: Settings):
        if not settings.deepseek_api_key:
            raise LLMError("Не задан ключ DeepSeek (DEEPSEEK_API_KEY или deepseek в .env)")
        self.client = OpenAI(api_key=settings.deepseek_api_key, base_url=settings.deepseek_base_url, timeout=90)
        self.model = settings.deepseek_model
        self.tokens_used = 0

    def _create(self, **kwargs):
        last: Exception | None = None
        for attempt in range(3):
            try:
                resp = self.client.chat.completions.create(model=self.model, **kwargs)
                self.tokens_used += resp.usage.total_tokens if resp.usage else 0
                return resp
            except Exception as exc:  # сеть, 429, 5xx
                last = exc
                time.sleep(2 * (attempt + 1))
        raise LLMError(f"DeepSeek недоступен после 3 попыток: {last}")

    def json(self, system: str, user: str, temperature: float = 0.1) -> LLMResult:
        """Запрос со строго JSON-ответом. Невалидный JSON — повтор с подсказкой, затем ошибка."""
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        before = self.tokens_used
        for _ in range(2):
            resp = self._create(messages=messages, temperature=temperature, response_format={"type": "json_object"})
            content = resp.choices[0].message.content or ""
            try:
                return LLMResult(json.loads(content), self.tokens_used - before)
            except json.JSONDecodeError:
                messages += [{"role": "assistant", "content": content},
                             {"role": "user", "content": "Ответ не является валидным JSON. Верни только JSON."}]
        raise LLMError("Модель дважды вернула невалидный JSON")

    def chat(self, messages: list[dict], tools: list[dict] | None = None, temperature: float = 0.3):
        kwargs = {"messages": messages, "temperature": temperature}
        if tools:
            kwargs["tools"] = tools
        return self._create(**kwargs).choices[0].message
