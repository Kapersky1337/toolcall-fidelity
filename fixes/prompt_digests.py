#!/usr/bin/env python
"""A short digest of every tool's prompt as Python renders it, so another Jinja engine can be compared tool by tool.

Usage: prompt_digests.py <tools.jsonl> <out.json> <label=template.jinja> [...]   (run with python -I)
Each value is one long string: 8 hex characters of sha256 per tool, in catalogue order, or 8 dashes where rendering fails.
"""
import hashlib
import json
import sys

from transformers.utils.chat_template_utils import _compile_jinja_template

tools_path, out_path, *specs = sys.argv[1:]
rows = [json.loads(line) for line in open(tools_path, encoding="utf-8") if line.strip()]
out = {"tools": len(rows), "digests": {}}
for spec in specs:
    label, path = spec.split("=", 1)
    tpl = _compile_jinja_template(open(path, encoding="utf-8").read())
    parts = []
    for r in rows:
        tool = {"type": "function", "function": {
            "name": r["name"], "description": r.get("description") or "", "parameters": r["schema"]}}
        try:
            text = tpl.render(messages=[{"role": "user", "content": "Hello."}], tools=[tool],
                              add_generation_prompt=True, bos_token="<bos>", eos_token="<eos>")
            parts.append(hashlib.sha256(text.encode("utf-8")).hexdigest()[:8])
        except Exception:
            parts.append("-" * 8)
    out["digests"][label] = "".join(parts)
    print(label, "rendered", sum(p != "-" * 8 for p in parts), "failed", parts.count("-" * 8))
json.dump(out, open(out_path, "w"))
