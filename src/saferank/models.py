"""Model-name normalisation, shared by the audit and the overlap check."""
from __future__ import annotations
import re

# Quantisation / precision suffixes that do not change which model it is.
QUANT = re.compile(r"[-_.](gguf|awq|gptq|int4|int8|4bit|8bit|bf16|fp16|fp8|q[2-8]_[a-z0-9_]+)\b|[-_.]hf$", re.I)


def stem(name: str) -> str:
    """Name used to find the same model under different spellings.

    Lowercase, drop the organisation prefix ("org/"), drop quantisation suffixes,
    then drop every non-alphanumeric character. So "Qwen1.5-14B-Chat",
    "qwen-1.5-14b-chat" and "Qwen/Qwen1.5-14B-Chat" all become "qwen1514bchat".
    """
    s = QUANT.sub("", name.strip()).lower().split("/")[-1]
    return re.sub(r"[^a-z0-9]", "", s)
