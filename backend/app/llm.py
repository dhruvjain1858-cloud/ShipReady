"""Minimal LLM clients, standard library only.

OpenAICompatible covers OpenAI, Groq, OpenRouter and a local Ollama server.
Anthropic covers Claude. Both expose complete(system, user) -> str.

Pick with environment variables:
    EXPORTOPS_LLM=openai     OPENAI_API_KEY, EXPORTOPS_MODEL, optional EXPORTOPS_BASE_URL
                             (Groq: https://api.groq.com/openai/v1  Ollama: http://localhost:11434/v1)
    EXPORTOPS_LLM=anthropic  ANTHROPIC_API_KEY, EXPORTOPS_MODEL
"""

import json
import os
import urllib.error
import urllib.request


class LLMError(RuntimeError):
    pass


def _post(url, headers, body, timeout=60):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"content-type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        raise LLMError(f"LLM API returned {e.code}: {e.read()[:300]!r}") from None
    except urllib.error.URLError as e:
        raise LLMError(f"Could not reach the LLM API: {e.reason}") from None


class OpenAICompatible:
    def __init__(self, model, api_key="", base_url="https://api.openai.com/v1"):
        self.model, self.api_key, self.base_url = model, api_key, base_url.rstrip("/")

    def complete(self, system, user):
        headers = {"authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        data = _post(f"{self.base_url}/chat/completions", headers, {
            "model": self.model, "temperature": 0,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
        return data["choices"][0]["message"]["content"]


class Anthropic:
    def __init__(self, model, api_key):
        self.model, self.api_key = model, api_key

    def complete(self, system, user):
        data = _post("https://api.anthropic.com/v1/messages",
                     {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"},
                     {"model": self.model, "max_tokens": 1024, "temperature": 0, "system": system,
                      "messages": [{"role": "user", "content": user}]})
        return "".join(b.get("text", "") for b in data["content"])


def client_from_env():
    kind = os.environ.get("EXPORTOPS_LLM", "").lower()
    model = os.environ.get("EXPORTOPS_MODEL")
    if kind == "anthropic":
        return Anthropic(model or "claude-haiku-5-5", os.environ["ANTHROPIC_API_KEY"])
    if kind == "openai":
        return OpenAICompatible(model or "gpt-4o-mini", os.environ.get("OPENAI_API_KEY", ""),
                                os.environ.get("EXPORTOPS_BASE_URL", "https://api.openai.com/v1"))
    return None
