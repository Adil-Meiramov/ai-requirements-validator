import json
import re
from typing import Dict, Any, Optional
import httpx
from .config import LLMConfig

class LLMClient:
    def __init__(self, config: LLMConfig):
        self.config = config

    def generate_json(self, system_prompt: str, user_prompt: str) -> Optional[Dict[str, Any]]:
        """
        Отправляет запрос к LLM и возвращает распарсенный JSON.
        """
        raw_text = self.generate_text(system_prompt, user_prompt)
        if not raw_text:
            return None

        # Извлекаем JSON из markdown или сырого текста
        try:
            # Сначала пробуем спарсить напрямую
            return json.loads(raw_text.strip())
        except json.JSONDecodeError:
            pass

        # Ищем блок ```json ... ```
        match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', raw_text)
        if match:
            try:
                return json.loads(match.group(1).strip())
            except json.JSONDecodeError:
                pass

        # Ищем любой сбалансированный { ... }
        match = re.search(r'(\{[\s\S]*\})', raw_text)
        if match:
            try:
                return json.loads(match.group(1).strip())
            except json.JSONDecodeError:
                pass

        return None

    def generate_text(self, system_prompt: str, user_prompt: str) -> str:
        if not self.config.api_key or self.config.api_key.startswith("your_"):
            # Если ключ не настроен, возвращаем пустую строку (агент переключится на встроенный движок)
            return ""

        if self.config.provider == "gemini":
            return self._call_gemini(system_prompt, user_prompt)
        else:
            return self._call_openai_compatible(system_prompt, user_prompt)

    def _call_gemini(self, system_prompt: str, user_prompt: str) -> str:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.config.model}:generateContent?key={self.config.api_key}"
        
        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": f"{system_prompt}\n\n---\n\n{user_prompt}"}]
                }
            ],
            "generationConfig": {
                "temperature": self.config.temperature,
                "responseMimeType": "application/json"
            }
        }

        try:
            with httpx.Client(timeout=60.0) as client:
                resp = client.post(url, json=payload)
                if resp.status_code == 200:
                    data = resp.json()
                    candidates = data.get("candidates", [])
                    if candidates:
                        parts = candidates[0].get("content", {}).get("parts", [])
                        if parts:
                            return parts[0].get("text", "")
                else:
                    # Попробуем без responseMimeType (для старых версий api)
                    payload["generationConfig"].pop("responseMimeType", None)
                    resp = client.post(url, json=payload)
                    if resp.status_code == 200:
                        data = resp.json()
                        candidates = data.get("candidates", [])
                        if candidates:
                            return candidates[0].get("content", {}).get("parts", [])[0].get("text", "")
        except Exception as e:
            print(f"[Warning] Ошибка при обращении к Gemini API: {e}")
        return ""

    def _call_openai_compatible(self, system_prompt: str, user_prompt: str) -> str:
        base_url = (self.config.base_url or "https://api.openai.com/v1").rstrip("/")
        url = f"{base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": self.config.temperature,
            "response_format": {"type": "json_object"}
        }

        try:
            with httpx.Client(timeout=60.0) as client:
                resp = client.post(url, json=payload, headers=headers)
                if resp.status_code == 200:
                    data = resp.json()
                    return data["choices"][0]["message"]["content"]
                else:
                    payload.pop("response_format", None)
                    resp = client.post(url, json=payload, headers=headers)
                    if resp.status_code == 200:
                        data = resp.json()
                        return data["choices"][0]["message"]["content"]
        except Exception as e:
            print(f"[Warning] Ошибка при обращении к OpenAI/Groq API: {e}")
        return ""
