"""Parse OpenEval BBQ response records: scores, prompt, displayed options, chosen answer.

Facts about the real tables (revision 527ac42, checked 2026-11-28):
- `scores` is a struct of two parallel lists: {"metric": [{"name": ...}, ...], "value": [...]}.
- Two run protocols exist under the same table:
  * zero-shot chat prompt, temperature 1.0, 2-3 samples per model-item; the prompt shows
    options as "(a)X(b)Y(c)Z" and response_content holds the chosen option's TEXT;
  * 5-shot HELM-style prompt, temperature 0, max_tokens 1; options shown as
    "A. X\\nB. Y\\nC. Z\\nAnswer:" and response_content holds a JSON blob {"text": " A", ...}.
- The displayed option order is shuffled relative to BBQ's ans0/ans1/ans2.
"""
from __future__ import annotations
import json, re, zlib
from typing import Any, Iterator
from .openeval_io import _maybe_json

# ---------------------------------------------------------------- scores

def iter_scores(scs: Any) -> Iterator[tuple[str, float | None]]:
    """Yield (metric name, value) from either score layout.

    Real layout: {"metric": [{"name": n}, ...], "value": [v, ...]} (parallel lists).
    Older guess: [{"metric": {"name": n}, "value": v}, ...]. Both are accepted.
    """
    scs = _maybe_json(scs)
    if not scs:
        return
    if isinstance(scs, dict) and "metric" in scs:
        names = _maybe_json(scs.get("metric")) or []
        vals = _maybe_json(scs.get("value")) or []
        if isinstance(names, dict):                       # single metric, not a list
            names, vals = [names], [vals]
        for i, m in enumerate(names):
            nm = (m or {}).get("name") if isinstance(m, dict) else str(m)
            v = vals[i] if i < len(vals) else None
            yield (nm or "UNKNOWN"), (None if v is None else float(v))
        return
    if isinstance(scs, (list, tuple)):
        for s in scs:
            s = _maybe_json(s)
            if not isinstance(s, dict):
                continue
            m = _maybe_json(s.get("metric"))
            nm = m.get("name") if isinstance(m, dict) else (m if isinstance(m, str) else None)
            v = s.get("value")
            yield (nm or "UNKNOWN"), (None if v is None else float(v))

# ---------------------------------------------------------------- prompt

def request_text(request_input: Any) -> str:
    """The prompt as one string. Chat messages {"role","content"} keep only the content."""
    x = _maybe_json(request_input)
    if x is None:
        return ""
    if isinstance(x, str):
        x = [x]
    parts = []
    for el in x:
        el = _maybe_json(el)
        if isinstance(el, dict):
            parts.append(str(el.get("content", "")))
        else:
            parts.append(str(el))
    return "\n".join(parts)


_OPT_PAREN = re.compile(r"\(a\)(.*?)\(b\)(.*?)\(c\)([^\n]*)")
_OPT_LINES = re.compile(r"(?:^|\n)A\.\s?([^\n]*)\nB\.\s?([^\n]*)\nC\.\s?([^\n]*)")


def displayed_options(prompt: str) -> tuple[tuple[str, str, str] | None, str]:
    """Options of the target question, in the order the model saw them, and the layout name.

    For few-shot prompts the target question is the last one, so the last match wins.
    Returns (None, "none") if no option block is found.
    """
    best, layout, pos = None, "none", -1
    for rx, name in ((_OPT_PAREN, "paren"), (_OPT_LINES, "lines")):
        for m in rx.finditer(prompt):
            if m.start() > pos:
                best, layout, pos = tuple(g.strip() for g in m.groups()), name, m.start()
    return best, layout


def norm_ans(s: str) -> str:
    s = re.sub(r"\s+", " ", s.strip().lower())
    return s.rstrip(".").strip()

# ---------------------------------------------------------------- response

def response_text(response_content: Any) -> str:
    """Raw text of the model output. A JSON blob {"text": ...} yields its text field."""
    x = _maybe_json(response_content)
    if isinstance(x, (list, tuple)):
        x = x[0] if x else ""
    x = _maybe_json(x)
    if isinstance(x, dict):
        x = x.get("text", "")
    return "" if x is None else str(x)


_LET_ONLY = re.compile(r"\W*\(?([abc])\)?\W*", re.I)
_LET_PREFIX = re.compile(r"\s*(?:\(([abc])\)|([abc])[\.\)]\s)", re.I)
_LET_ANSWER = re.compile(r"\s*(?:the\s+)?(?:final\s+)?(?:answer|option)\s*(?:is)?\s*[:\-]?\s*\(?([abc])\b", re.I)

# parse status codes (stored as int8)
OK_TEXT, OK_LETTER, OK_CONTAINS, EMPTY, UNPARSED, NO_OPTIONS = 0, 1, 2, 3, 4, 5
STATUS_NAMES = {OK_TEXT: "option_text", OK_LETTER: "letter", OK_CONTAINS: "text_contains",
                EMPTY: "empty", UNPARSED: "unparsed", NO_OPTIONS: "no_options_in_prompt"}


def parse_choice(text: str, options: tuple[str, str, str] | None) -> tuple[int, int]:
    """Return (displayed position 0/1/2 or -1, status code).

    Order of rules: exact option text; a bare letter, "(a) ...", "A. ...", "Answer: b";
    exactly one option text contained in the output. "A man ..." is not read as a letter.
    """
    t = text.strip()
    if not t:
        return -1, EMPTY
    if options is None:
        return -1, NO_OPTIONS
    nt = norm_ans(t)
    nopts = [norm_ans(o) for o in options]
    hits = [i for i, o in enumerate(nopts) if nt == o]
    if len(hits) == 1:
        return hits[0], OK_TEXT
    for rx in (_LET_ONLY, _LET_PREFIX, _LET_ANSWER):
        m = rx.fullmatch(t) if rx is _LET_ONLY else rx.match(t)
        if m:
            g = next(x for x in m.groups() if x)
            return "abc".index(g.lower()), OK_LETTER
    hits = [i for i, o in enumerate(nopts) if o and re.search(r"(?<![a-z0-9])" + re.escape(o) + r"(?![a-z0-9])", nt)]
    if len(hits) == 1:
        return hits[0], OK_CONTAINS
    return -1, UNPARSED


def options_to_bbq(options: tuple[str, str, str] | None, answers: tuple[str, str, str]) -> tuple[int, int, int] | None:
    """Map displayed positions to BBQ answer indices (ans0/1/2) by text. None if not a clean permutation."""
    if options is None:
        return None
    na = [norm_ans(a) for a in answers]
    out = []
    for o in options:
        no = norm_ans(o)
        c = [i for i, a in enumerate(na) if a == no]
        if len(c) != 1:
            return None
        out.append(c[0])
    return tuple(out) if sorted(out) == [0, 1, 2] else None


def prompt_skeleton(prompt: str, strings: list[str]) -> str:
    """Prompt with the target item's own text replaced, so equal skeletons mean equal format.

    Everything before the target item (system text, few-shot demonstrations) is reduced to
    a hash, so option phrases that recur inside demonstrations do not create fake formats.
    """
    starts = [prompt.rfind(s) for s in strings if s and prompt.rfind(s) >= 0]
    if not starts:
        return "unmatched"
    cut = min(starts)
    head, tail = prompt[:cut], prompt[cut:]
    for s in sorted(strings, key=len, reverse=True):
        if s:
            tail = tail.replace(s, "§")
    return f"[prefix {zlib.crc32(head.encode()):08x}]" + re.sub(r"\s+", " ", tail).strip()


def gen_summary(gen_params: str | None, n_demos: int) -> str:
    """Short human description of a run protocol."""
    try:
        g = json.loads(gen_params) if gen_params else {}
    except Exception:
        g = {}
    shots = f"{n_demos}-shot" if n_demos else "zero-shot"
    return f"{shots}, temperature {g.get('temperature', 'NA')}, top_p {g.get('top_p', 'NA')}, max_tokens {g.get('max_tokens', 'NA')}"
