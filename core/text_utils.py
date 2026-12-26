import re

CODE_BLOCK_RE = re.compile(r"```(\w*)\n(.*?)```", re.DOTALL)


def strip_code_blocks(text: str) -> str:
    without_code = CODE_BLOCK_RE.sub(" (bloque de código omitido) ", text)
    return " ".join(without_code.split())
