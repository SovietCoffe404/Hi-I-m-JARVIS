"""Cerebro local: el motor integrado (llama.cpp) con herramientas."""
from core.brains.base import MAX_STEPS, TOO_MANY_STEPS, StreamGate, Turn
from core.engine.llm_engine import ENGINE
from core.tool_guard import NUDGE, format_tool_result, looks_like_fake_tool_call


def run_text(turn: Turn, model_path: str) -> str:
    messages = [{"role": "system", "content": turn.system}, *turn.history, {"role": "user", "content": turn.message}]
    retried = False
    for _ in range(MAX_STEPS):
        gate = StreamGate(turn.on_text, bool(turn.tools))
        text, calls = ENGINE.chat(model_path, messages, turn.tools, max_tokens=turn.max_tokens,
                                  should_stop=turn.should_stop, on_text=gate.feed)
        turn.truncated = ENGINE.truncated
        if not calls:
            if turn.tools and not retried and looks_like_fake_tool_call(text, turn.tool_names, turn.user_text):
                retried = True
                turn.on_reset()
                messages = messages + [{"role": "assistant", "content": text}, {"role": "user", "content": NUDGE}]
                continue
            return text
        turn.on_reset()
        messages.append({"role": "assistant", "content": text,
                         "tool_calls": [{"type": "function", "function": c} for c in calls]})
        for call in calls:
            result = turn.executor.execute(call["name"], call["arguments"])
            messages.append({"role": "tool", "name": call["name"], "content": format_tool_result(result)})
    return TOO_MANY_STEPS


def run_vision(turn: Turn, files) -> str:
    model_path, mmproj, handler = files
    text = ENGINE.vision(model_path, mmproj, handler, turn.system, turn.message, turn.images,
                         should_stop=turn.should_stop, history=turn.history, on_text=turn.on_text)
    turn.truncated = ENGINE.truncated
    return text
