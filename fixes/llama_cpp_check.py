#!/usr/bin/env python
"""Does a template print the same prompt in a port of llama.cpp's Jinja engine as in Python Jinja?

Usage: llama_cpp_check.py <tools.jsonl> <template.jinja> [--old] [--part k/n]   (run with python -I)
--old uses the rules of 17 Jan to 21 Oct 2026. The port is llama_cpp_port.py; this is not a run of llama.cpp itself.
"""
import collections
import importlib.util
import json
import os
import sys

from transformers.utils.chat_template_utils import _compile_jinja_template

sys.setrecursionlimit(20000)
spec = importlib.util.spec_from_file_location("port", os.path.join(os.path.dirname(os.path.abspath(__file__)), "llama_cpp_port.py"))
port = importlib.util.module_from_spec(spec)
spec.loader.exec_module(port)

args = sys.argv[1:]
port.OLD = "--old" in args
part, parts = 0, 1
if "--part" in args:
    i = args.index("--part")
    part, parts = (int(x) for x in args[i + 1].split("/"))
    del args[i:i + 2]
tools_path, template_path = [a for a in args if a != "--old"]
source = open(template_path, encoding="utf-8").read()
python, llama = _compile_jinja_template(source), port.compile_(source)
count, first = collections.Counter(), {}
for i, line in enumerate(open(tools_path, encoding="utf-8")):
    if i % parts != part:
        continue
    r = json.loads(line)
    given = {"messages": [{"role": "user", "content": "Hello."}], "add_generation_prompt": True, "bos_token": "<bos>", "eos_token": "<eos>",
             "tools": [{"type": "function", "function": {"name": r["name"], "description": r.get("description") or "", "parameters": r["schema"]}}]}
    try:
        a = python.render(**given)
    except Exception:
        a = None
    try:
        b = port.render(llama, given)[0]
    except port.NotPorted as e:
        kind = f"not ported: {e}"
    except port.JErr as e:
        kind = "both fail" if a is None else f"only the port fails: {str(e)[:90]}"
    else:
        kind = "only Python fails" if a is None else "same" if a == b else "different"
    count[kind] += 1
    first.setdefault(kind, i)
print(json.dumps({"template": template_path, "old rules": port.OLD, "count": count, "first tool": {k: v for k, v in first.items() if k != "same"}}))
