"""Cerebro opcional: Ollama Cloud."""
import json

import requests

from core.brains.base import MAX_STEPS, TOO_MANY_STEPS, StreamGate, Turn
from core.engine.errors import Cancelled, ModelMissing
from core.tool_guard import NUDGE, format_tool_result, looks_like_fake_tool_call

URL = "https://ollama.com/api/chat"


class OllamaUnavailable(RuntimeError):
    pass


def _check(data: dict, model: str):
    if data.get("error"):
        err = str(data["error"])
        if "not found" in err.lower() and "model" in err.lower():
            raise ModelMissing(model)
        raise RuntimeError(f"Ollama Cloud: {err}")


def _stream(payload, headers, on_text, should_stop) -> dict:
    """Junta la respuesta que llega en líneas JSON. Devuelve el mensaje completo."""
    message = {"role": "assistant", "content": ""}
    calls, reason = [], ""
    try:
        with requests.post(URL, json=payload, headers=headers, stream=True, timeout=(10, 180)) as resp:
            if resp.status_code in (401, 403):
                raise RuntimeError("Ollama Cloud rechazó la API key. Revísala en Ajustes.")
            for line in resp.iter_lines():
                if should_stop():
                    raise Cancelled()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                except ValueError:
                    raise RuntimeError(f"Respuesta inválida de Ollama Cloud (HTTP {resp.status_code})")
                _check(data, payload["model"])
                part = data.get("message") or {}
                if part.get("content"):
                    message["content"] += part["content"]
                    on_text(part["content"])
                calls += part.get("tool_calls") or []
                reason = data.get("done_reason") or reason
    except requests.ConnectionError as e:
        raise OllamaUnavailable(str(e)) from e
    if calls:
        message["tool_calls"] = calls
    return {"message": message, "reason": reason}


def run(turn: Turn, api_key: str, model: str) -> str:
    headers = {"Authorization": f"Bearer {api_key}"}
    user = {"role": "user", "content": turn.message}
    if turn.images:
        user["images"] = [b64 for b64, _ in turn.images]
    messages = [{"role": "system", "content": turn.system}, *turn.history, user]
    tools, retried = list(turn.tools), False

    for _ in range(MAX_STEPS):
        payload = {"model": model, "messages": messages, "stream": True, "options": {"temperature": 0.3}}
        if tools:
            payload["tools"] = tools
        gate = StreamGate(turn.on_text, bool(tools))
        try:
            data = _stream(payload, headers, gate.feed, turn.should_stop)
        except RuntimeError as e:
            if tools and "does not support tools" in str(e):
                tools = []
                continue
            raise
        reply = data["message"]
        turn.truncated = data["reason"] == "length"
        calls = reply.get("tool_calls") or []
        if not calls:
            text = reply["content"].strip()
            if tools and not retried and looks_like_fake_tool_call(text, turn.tool_names, turn.user_text):
                retried = True
                turn.on_reset()
                messages = messages + [reply, {"role": "user", "content": NUDGE}]
                continue
            return text
        turn.on_reset()
        messages.append(reply)
        for call in calls:
            fn = call.get("function", {})
            args = fn.get("arguments") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except ValueError:
                    args = {}
            result = turn.executor.execute(fn.get("name"), args)
            messages.append({"role": "tool", "tool_name": fn.get("name"), "content": format_tool_result(result)})
    return TOO_MANY_STEPS
