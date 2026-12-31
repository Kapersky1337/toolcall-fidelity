#!/usr/bin/env python
"""Print the tool text for three hand-written tools. Usage: show.py <label=template.jinja>...   (python -I)"""
import sys
from transformers.utils.chat_template_utils import _compile_jinja_template

TOOLS = [
 {"type": "function", "function": {"name": "search", "description": "Search the index.\nReturns the best matches.", "parameters": {
    "type": "object", "$defs": {"Mode": {"type": "string", "enum": ["fast", "deep"], "description": "How hard to look."}},
    "properties": {"query": {"type": "string", "description": "What to look for."},
                   "limit": {"anyOf": [{"type": "integer"}, {"type": "null"}], "default": None, "description": "Max results."},
                   "mode": {"$ref": "#/$defs/Mode", "default": "fast"},
                   "filters": {"type": "array", "description": "Filters to apply.", "items": {"type": "object", "properties": {
                       "field": {"type": "string", "description": "Column name."}, "op": {"type": "string", "enum": ["eq", "gt"]}}, "required": ["field"]}}},
    "required": ["query"]}}},
]
for arg in sys.argv[1:]:
    label, path = arg.split("=", 1)
    out = _compile_jinja_template(open(path, encoding="utf-8").read()).render(
        messages=[{"role": "user", "content": "Hello."}], tools=TOOLS, add_generation_prompt=True)
    a = out.index("namespace functions {")
    print(f"===== {label}\n{out[a:out.index('} // namespace functions', a) + 24]}\n")
