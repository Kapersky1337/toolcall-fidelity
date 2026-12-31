#!/usr/bin/env python
"""Print how a few hand-written tools are declared by the published and the patched template.
Usage: show.py <published.jinja> <patched.jinja>     (run with python -I)"""
import sys
from transformers.utils.chat_template_utils import _compile_jinja_template

SPECIAL = {"bos_token": "<bos>", "eos_token": "<eos>", "pad_token": "<pad>", "unk_token": "<unk>"}
TOOLS = {
 "pydantic Optional[int] + Enum ($ref)": {"type": "function", "function": {"name": "search", "description": "Search the index.", "parameters": {
    "type": "object", "$defs": {"Mode": {"type": "string", "enum": ["fast", "deep"], "description": "How hard to look."}},
    "properties": {"limit": {"anyOf": [{"type": "integer"}, {"type": "null"}], "default": None, "description": "Max results."},
                   "mode": {"$ref": "#/$defs/Mode"},
                   "query": {"type": "string", "description": "What to look for."}},
    "required": ["query"]}}},
 "type list": {"type": "function", "function": {"name": "set_ttl", "description": "Set a time to live.", "parameters": {
    "type": "object", "properties": {"ttl": {"type": ["integer", "null"], "description": "Seconds, or null for none."}}, "required": ["ttl"]}}},
 "anyOf of a nested model, nullable": {"type": "function", "function": {"name": "book", "description": "Book a room.", "parameters": {
    "type": "object", "$defs": {"Guest": {"type": "object", "properties": {"name": {"type": "string", "description": "Full name."}, "age": {"type": "integer"}}, "required": ["name"]}},
    "properties": {"guest": {"anyOf": [{"$ref": "#/$defs/Guest"}, {"type": "null"}], "description": "Who stays."},
                   "tags": {"type": "array", "items": {"$ref": "#/$defs/Guest"}}}}}},
 "true union (left as published)": {"type": "function", "function": {"name": "put", "description": "Store a value.", "parameters": {
    "type": "object", "properties": {"value": {"anyOf": [{"type": "string"}, {"type": "integer"}], "description": "The value."}}}}},
 "zod: pointer into the same schema, number enum, recursion": {"type": "function", "function": {"name": "query", "description": "Run a query.", "parameters": {
    "type": "object", "properties": {
        "filter": {"type": "object", "description": "A filter tree.", "properties": {"field": {"type": "string"}, "and": {"type": "array", "items": {"$ref": "#/properties/filter"}}}},
        "first": {"type": "object", "properties": {"metrics": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string", "description": "Metric name."}}}}}},
        "second": {"type": "array", "items": {"$ref": "#/properties/first/properties/metrics/items"}},
        "third": {"$ref": "#/properties/first/properties/metrics/items/properties/name"},
        "priority": {"type": "number", "enum": [1, 2, 3, 4], "description": "1 is lowest."},
        "kind": {"type": ["string", "number"]}}}}},
 "plain tool (must not change)": {"type": "function", "function": {"name": "get_weather", "description": "Weather for a city.", "parameters": {
    "type": "object", "properties": {"city": {"type": "string", "description": "City name."}, "unit": {"type": "string", "enum": ["c", "f"]},
                                     "days": {"type": "integer", "nullable": True}}, "required": ["city"]}}},
}
old = _compile_jinja_template(open(sys.argv[1], encoding="utf-8").read())
new = _compile_jinja_template(open(sys.argv[2], encoding="utf-8").read())


def decl(tpl, tool):
    out = tpl.render(messages=[{"role": "user", "content": "Hello."}], tools=[tool], add_generation_prompt=True, **SPECIAL)
    a = out.index("<|tool>")
    return out[a:out.index("<tool|>") + 7]


for label, tool in TOOLS.items():
    o, n = decl(old, tool), decl(new, tool)
    print(f"== {label}\n  published: {o}\n  patched:   {n if n != o else '(identical)'}\n")
