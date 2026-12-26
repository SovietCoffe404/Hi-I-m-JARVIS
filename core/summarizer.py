from core.engine.errors import Cancelled
from core.engine.llm_engine import ENGINE


def make_local_summarizer(model_path: str, should_stop=lambda: False):
    def summarize(chunk: str) -> str:
        if should_stop():
            return ""
        prompt = ("Resume este fragmento en español, de forma concisa, conservando datos, cifras, "
                  f"nombres y conclusiones. No agregues nada que no esté en el texto.\n\n{chunk}")
        try:
            return ENGINE.complete(model_path, prompt, should_stop=should_stop) or "(sin resumen)"
        except Cancelled:
            raise
        except Exception as e:
            return f"(no se pudo resumir esta parte: {e})"
    return summarize
