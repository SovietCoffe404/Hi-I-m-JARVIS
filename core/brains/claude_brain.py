"""Cerebro opcional: Claude (API de Anthropic)."""
import anthropic

from core.brains.base import MAX_STEPS, TOO_MANY_STEPS, Turn
from core.engine.errors import Cancelled
from core.tool_guard import format_tool_result


def _tools(tools):
    return [{
        "name": t["function"]["name"],
        "description": t["function"].get("description", ""),
        "input_schema": t["function"].get("parameters", {"type": "object", "properties": {}}),
    } for t in tools]


def _block(b) -> dict:
    """Solo los campos que la API acepta de vuelta."""
    if b.type == "text":
        return {"type": "text", "text": b.text}
    if b.type == "tool_use":
        return {"type": "tool_use", "id": b.id, "name": b.name, "input": b.input}
    return b.model_dump(exclude_none=True)


def run(turn: Turn, api_key: str, model: str) -> str:
    client = anthropic.Anthropic(api_key=api_key)
    content = [{"type": "image", "source": {"type": "base64", "media_type": mime or "image/jpeg", "data": b64}}
               for b64, mime in turn.images] + [{"type": "text", "text": turn.message}]
    messages = [*turn.history, {"role": "user", "content": content}]
    kwargs = {"model": model, "max_tokens": 4096, "system": turn.system}
    if turn.tools:
        kwargs["tools"] = _tools(turn.tools)

    for _ in range(MAX_STEPS):
        with client.messages.stream(messages=messages, **kwargs) as stream:
            for delta in stream.text_stream:
                if turn.should_stop():
                    raise Cancelled()
                turn.on_text(delta)
            response = stream.get_final_message()
        turn.truncated = response.stop_reason == "max_tokens"
        uses = [b for b in response.content if b.type == "tool_use"]
        if not uses:
            return "\n".join(b.text for b in response.content if b.type == "text").strip()
        turn.on_reset()
        messages.append({"role": "assistant", "content": [_block(b) for b in response.content]})
        messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": u.id,
             "content": format_tool_result(turn.executor.execute(u.name, u.input))} for u in uses]})
    return TOO_MANY_STEPS
