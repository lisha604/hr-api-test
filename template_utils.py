"""
Template utilities for testdata rendering.

Supported placeholders (seconds timestamp):
- {{ now_ts }}: current unix timestamp (seconds)
- {{ now_minus_30d_ts }}: now_ts - 30 days (seconds)

Rendering rules:
- If a string is exactly like "{{ var }}" (with optional spaces), it will be replaced
  with the original type in context (e.g. int).
- Otherwise, placeholders inside a longer string are replaced as text.
"""

from __future__ import annotations

import re
import time
from typing import Any, Dict


_VAR_PATTERN = re.compile(r"{{\s*(\w+)\s*}}")
_FULL_VAR_PATTERN = re.compile(r"^\s*{{\s*(\w+)\s*}}\s*$")


def build_time_context(now_ts: int | None = None) -> Dict[str, Any]:
    """
    Build builtin context for timestamps (seconds).
    """
    if now_ts is None:
        now_ts = int(time.time())
    return {
        "now_ts": int(now_ts),
        "now_minus_30d_ts": int(now_ts) - 30 * 24 * 60 * 60,
    }


def render_template(obj: Any, context: Dict[str, Any]) -> Any:
    """
    Render {{ var }} placeholders in obj using context.

    - str: supports {{ var }} replacement. If the whole string is a single placeholder,
      returns the context value (keeps original type).
    - dict / list: recursive render.
    - other: return as is.
    """
    if isinstance(obj, str):
        m = _FULL_VAR_PATTERN.match(obj)
        if m:
            key = m.group(1)
            if key in context:
                return context[key]
            return obj

        def repl(match: re.Match) -> str:
            key = match.group(1)
            if key in context:
                return str(context[key])
            return match.group(0)

        return _VAR_PATTERN.sub(repl, obj)

    if isinstance(obj, dict):
        return {k: render_template(v, context) for k, v in obj.items()}

    if isinstance(obj, list):
        return [render_template(v, context) for v in obj]

    return obj

