"""Minimal LLM clients, standard library only.

OpenAICompatible covers OpenAI, Groq, OpenRouter and a local Ollama server.
Anthropic covers Claude. Both expose:
    complete(system, user) -> str                  one-shot text (the SQL copilot)
    chat(system, messages, tools) -> Turn          tool calling (the agent)
and add the tokens of every call to .usage, for tracing (see tokens_used).

Messages use one provider-neutral format, converted per provider:
    {"role": "user", "content": str}
    {"role": "assistant", "text": str, "tool_calls": [{"id", "name", "args"}]}
    {"role": "tool", "results": [{"id", "name", "content": str}]}

Pick with environment variables:
    EXPORTOPS_LLM=openai     OPENAI_API_KEY, EXPORTOPS_MODEL, optional EXPORTOPS_BASE_URL
                             (Groq: https://api.groq.com/openai/v1  Ollama: http://localhost:11434/v1)
    EXPORTOPS_LLM=anthropic  ANTHROPIC_API_KEY, EXPORTOPS_MODEL
"""

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field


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


@dataclass
class Turn:
    text: str = ""
    tool_calls: list = field(default_factory=list)      # [{"id", "name", "args": dict}]


def _args(raw):
    try:
        args = json.loads(raw or "{}") if isinstance(raw, str) else (raw or {})
    except json.JSONDecodeError:
        return {"_invalid_json": str(raw)[:200]}
    return args if isinstance(args, dict) else {}


class OpenAICompatible:
    def __init__(self, model, api_key="", base_url="https://api.openai.com/v1"):
        self.model, self.api_key, self.base_url = model, api_key, base_url.rstrip("/")
        self.usage = {"input": 0, "output": 0}

    def _call(self, body):
        headers = {"authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        data = _post(f"{self.base_url}/chat/completions", headers, {"model": self.model, "temperature": 0, **body})
        u = data.get("usage") or {}
        self.usage["input"] += u.get("prompt_tokens") or 0
        self.usage["output"] += u.get("completion_tokens") or 0
        return data["choices"][0]["message"]

    def complete(self, system, user):
        return self._call({"messages": [{"role": "system", "content": system},
                                        {"role": "user", "content": user}]})["content"]

    def chat(self, system, messages, tools):
        out = [{"role": "system", "content": system}]
        for m in messages:
            if m["role"] == "user":
                out.append(m)
            elif m["role"] == "assistant":
                out.append({"role": "assistant", "content": m.get("text") or None,
                            "tool_calls": [{"id": c["id"], "type": "function",
                                            "function": {"name": c["name"], "arguments": json.dumps(c["args"])}}
                                           for c in m.get("tool_calls", [])] or None})
            else:
                out += [{"role": "tool", "tool_call_id": r["id"], "content": r["content"]} for r in m["results"]]
        msg = self._call({"messages": out, "tools": [
            {"type": "function", "function": {"name": t["name"], "description": t["description"],
                                              "parameters": t["schema"]}} for t in tools]})
        return Turn(msg.get("content") or "", [{"id": c["id"], "name": c["function"]["name"],
                                                "args": _args(c["function"].get("arguments"))}
                                               for c in msg.get("tool_calls") or []])


class Anthropic:
    def __init__(self, model, api_key):
        self.model, self.api_key = model, api_key
        self.usage = {"input": 0, "output": 0}

    def _call(self, body):
        data = _post("https://api.anthropic.com/v1/messages",
                     {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"},
                     {"model": self.model, "max_tokens": 1024, "temperature": 0, **body})
        u = data.get("usage") or {}
        self.usage["input"] += u.get("input_tokens") or 0
        self.usage["output"] += u.get("output_tokens") or 0
        return data["content"]

    def complete(self, system, user):
        blocks = self._call({"system": system, "messages": [{"role": "user", "content": user}]})
        return "".join(b.get("text", "") for b in blocks)

    def chat(self, system, messages, tools):
        out = []
        for m in messages:
            if m["role"] == "user":
                out.append(m)
            elif m["role"] == "assistant":
                blocks = [{"type": "text", "text": m["text"]}] if m.get("text") else []
                blocks += [{"type": "tool_use", "id": c["id"], "name": c["name"], "input": c["args"]}
                           for c in m.get("tool_calls", [])]
                out.append({"role": "assistant", "content": blocks})
            else:
                out.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": r["id"],
                                                         "content": r["content"]} for r in m["results"]]})
        blocks = self._call({"system": system, "messages": out, "tools": [
            {"name": t["name"], "description": t["description"], "input_schema": t["schema"]} for t in tools]})
        return Turn("".join(b.get("text", "") for b in blocks if b["type"] == "text"),
                    [{"id": b["id"], "name": b["name"], "args": _args(b.get("input"))}
                     for b in blocks if b["type"] == "tool_use"])


def tokens_used(llm):
    """Running (input, output) token totals; 0 for clients that don't report usage."""
    u = getattr(llm, "usage", None) or {}
    return u.get("input", 0), u.get("output", 0)


def model_name(llm):
    return getattr(llm, "model", type(llm).__name__)


def client_from_env():
    kind = os.environ.get("EXPORTOPS_LLM", "").lower()
    model = os.environ.get("EXPORTOPS_MODEL")
    if kind == "anthropic":
        return Anthropic(model or "claude-haiku-5-5", os.environ["ANTHROPIC_API_KEY"])
    if kind == "openai":
        return OpenAICompatible(model or "gpt-4o-mini", os.environ.get("OPENAI_API_KEY", ""),
                                os.environ.get("EXPORTOPS_BASE_URL", "https://api.openai.com/v1"))
    return None
