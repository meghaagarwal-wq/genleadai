"""Claude explains figures it is given; it never writes a number.

Claude returns text with {{placeholders}}; the backend fills in values. Text
with an unknown placeholder or any typed digit is rejected, retried once, then
replaced by the plain template.
"""
from __future__ import annotations

import asyncio
import json
import re

from services.claude_service import TaskType, claude_call

_PLACEHOLDER = re.compile(r"\{\{\s*([a-z0-9_]+)\s*\}\}")
_DIGIT = re.compile(r"\d")

SYSTEM = ("You write one or two short plain sentences for a company founder. You receive figures as JSON. "
          "Never type a number, date, percentage or currency amount. Refer to every figure only as its "
          "placeholder, exactly like {{name}}. Use only placeholder names present in the JSON. "
          "No greetings, no bullet points.")


def validate(text: str, allowed: set) -> tuple:
    if not text or not text.strip():
        return False, "empty"
    names = set(_PLACEHOLDER.findall(text))
    unknown = names - allowed
    if unknown:
        return False, f"unknown placeholder: {sorted(unknown)}"
    if _DIGIT.search(_PLACEHOLDER.sub("", text)):
        return False, "typed digit"
    return True, None


def fill(text: str, values: dict) -> str:
    return _PLACEHOLDER.sub(lambda m: str(values[m.group(1)]), text)


async def _ask(figures: dict, instruction: str) -> str:
    out = await claude_call(task_type=TaskType.FOUNDER_EXPLAIN, system=SYSTEM,
                            prompt=f"{instruction}\n\nFigures:\n{json.dumps(figures)}", max_retries=1)
    return out if isinstance(out, str) else str(out)


def explain(figures: dict, display: dict, instruction: str, template: str, ask=None) -> dict:
    """figures: name -> raw value given to Claude; display: name -> formatted string filled in by Python."""
    ask = ask or (lambda: asyncio.run(_ask(figures, instruction)))
    reasons = []
    for _ in range(2):
        try:
            text = ask()
        except Exception as e:  # Claude unavailable -> template
            reasons.append(f"error: {e}")
            break
        ok, why = validate(text, set(display))
        if ok:
            return {"text": fill(text, display), "source": "claude", "rejected": reasons}
        reasons.append(why)
    return {"text": fill(template, display), "source": "template", "rejected": reasons}
