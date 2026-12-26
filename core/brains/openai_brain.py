"""Cerebro opcional: OpenAI."""
import json

from openai import OpenAI

from core.brains.base import MAX_STEPS, TOO_MANY_STEPS, Turn
from core.engine.errors import Cancelled
from core.tool_guard import format_tool_result


def run(turn: Turn, api_key: str, model: str) -> str:
    client = OpenAI(api_key=api_key)
    content = turn.message
    if turn.images:
        content = [{"type": "text", "text": turn.message}] + [
            {"type": "image_url", "image_url": {"url": f"data:{mime or 'image/jpeg'};base64,{b64}"}}
            for b64, mime in turn.images]
    messages = [{"role": "system", "content": turn.system}, *turn.history, {"role": "user", "content": content}]
    kwargs = {"model": model, "stream": True}
    if turn.tools:
        kwargs["tools"] = turn.tools

    for _ in range(MAX_STEPS):
        text, calls = "", {}
        for chunk in client.chat.completions.create(messages=messages, **kwargs):
            if turn.should_stop():
                raise Cancelled()
            if not chunk.choices:
                continue
            choice = chunk.choices[0]
            if choice.delta.content:
                text += choice.delta.content
                turn.on_text(choice.delta.content)
            for part in choice.delta.tool_calls or []:
                call = calls.setdefault(part.index, {"id": "", "name": "", "arguments": ""})
                call["id"] = part.id or call["id"]
                if part.function:
                    call["name"] += part.function.name or ""
                    call["arguments"] += part.function.arguments or ""
            if choice.finish_reason:
                turn.truncated = choice.finish_reason == "length"
        if not calls:
            return text.strip()
        turn.on_reset()
        messages.append({"role": "assistant", "content": text or None, "tool_calls": [
            {"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": c["arguments"] or "{}"}}
            for c in calls.values()]})
        for c in calls.values():
            try:
                args = json.loads(c["arguments"] or "{}")
            except ValueError:
                args = {}
            messages.append({"role": "tool", "tool_call_id": c["id"],
                             "content": format_tool_result(turn.executor.execute(c["name"], args))})
    return TOO_MANY_STEPS
