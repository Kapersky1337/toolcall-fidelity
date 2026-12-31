#!/usr/bin/env python
"""How much longer do prompts get with the patched Gemma 4 template, and how long does rendering take?

Usage: growth.py <published.jinja> <patched.jinja> <tools.jsonl>   (run with python -I)
"""
import json
import sys
import time

from transformers.utils.chat_template_utils import _compile_jinja_template

old, new = (_compile_jinja_template(open(p, encoding="utf-8").read()) for p in sys.argv[1:3])
tools = [json.loads(line) for line in open(sys.argv[3], encoding="utf-8") if line.strip()]


def render(tpl, name, description, schema):
    tool = {"type": "function", "function": {"name": name, "description": description, "parameters": schema}}
    start = time.process_time()
    text = tpl.render(messages=[{"role": "user", "content": "Hello."}], tools=[tool], add_generation_prompt=True, bos_token="<bos>")
    return text, time.process_time() - start


def linked(n):
    """n objects that each refer to all the others, used by n parameters: the worst case for copying definitions in."""
    defs = {f"Model{i}": {"type": "object", "title": f"Model{i}", "properties": {
        f"link_{j}": {"$ref": f"#/$defs/Model{(i + j + 1) % n}"} for j in range(n)}} for i in range(n)}
    return {"type": "object", "properties": {f"arg_{i}": {"$ref": f"#/$defs/Model{i}"} for i in range(n)}, "$defs": defs}


rows, seconds = [], [0.0, 0.0]
for r in tools:
    (a, ta), (b, tb) = (render(t, r["name"], r.get("description") or "", r["schema"]) for t in (old, new))
    seconds[0] += ta
    seconds[1] += tb
    if a != b:
        copied = any(k in r["schema"] for k in ("$defs", "definitions"))
        rows.append((len(b) - len(a), len(a), len(b), r["name"], copied))
rows.sort(reverse=True)
print(f"{len(rows)} of {len(tools)} prompts change, {sum(x[0] > 0 for x in rows)} get longer")
print(f"characters in those: {sum(x[1] for x in rows):,} before, {sum(x[2] for x in rows):,} after")
print("largest growth:", rows[0][:4])
with_defs = [x for x in rows if x[4]]
print(f"largest growth among the {len(with_defs)} that have definitions:", with_defs[0][:4])
print("milliseconds a tool: %.2f before, %.2f after" % tuple(1000 * s / len(tools) for s in seconds))
many = [[], []]
for i in range(0, len(tools) - 50, 50):
    batch = [{"type": "function", "function": {"name": r["name"], "description": r.get("description") or "", "parameters": r["schema"]}} for r in tools[i:i + 50]]
    for k, tpl in enumerate((old, new)):
        start = time.process_time()
        tpl.render(messages=[{"role": "user", "content": "Hello."}], tools=batch, add_generation_prompt=True, bos_token="<bos>")
        many[k].append(time.process_time() - start)
print("milliseconds for 50 tools in one prompt: %.1f before, %.1f after" % tuple(1000 * sum(m) / len(m) for m in many))
for n in (10, 30):
    text, t = render(new, "t", "d", linked(n))
    print(f"{n} objects that all refer to each other, {n} parameters: {len(text):,} characters in {t:.2f} s")
