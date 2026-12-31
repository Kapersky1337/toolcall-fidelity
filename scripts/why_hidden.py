#!/usr/bin/env python
"""For one template: list every CORE fact of a real tool that never reaches the prompt,
grouped by the shape of the schema around it. Tells you WHY things are hidden.

Usage: why_hidden.py <tools.jsonl> <template.jinja> <out.json> [--only <realtools.jsonl> <label>]
`--only` restricts the run to tools that file already flagged for that label. Run with python -I."""
import ast
import collections
import copy
import json
import os
import sys

from transformers.utils.chat_template_utils import _compile_jinja_template

src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "realtools.py")).read()
ns = {}
mod = ast.parse(src)
keep = [n for n in mod.body if not (isinstance(n, ast.If) or (isinstance(n, ast.FunctionDef) and n.name == "main"))]
exec(compile(ast.Module(body=keep, type_ignores=[]), "realtools.py", "exec"), ns)
facts, render, get, CORE = ns["facts"], ns["render"], ns["get"], ns["CORE"]


def shape(schema, path, cat):
    """A short label for where the fact sits."""
    parts = []
    node = schema
    i = 0
    while i < len(path):
        k = path[i]
        if k == "properties":
            i += 2
            node = node["properties"][path[i - 1]]
            continue
        if k in ("$defs", "definitions"):
            parts.append("$defs")
            node = node[k][path[i + 1]]
            i += 2
            continue
        if k in ("anyOf", "oneOf", "allOf"):
            alts = node[k]
            non_null = [a for a in alts if not (isinstance(a, dict) and a.get("type") == "null")]
            parts.append(f"{k}({'one branch' if len(non_null) == 1 else 'several branches'})")
            node = alts[path[i + 1]]
            i += 2
            continue
        if k == "items":
            parts.append("items")
            node = node["items"]
            i += 1
            continue
        node = node[k]
        i += 1
    own = []
    if isinstance(node, dict):
        t = node.get("type")
        if cat == "enum":
            own.append(f"enum on type {t!r}" if t != "string" else "enum")
        if cat in ("property", "required") and t != "object":
            own.append(f"properties on type {t!r}")
        if cat == "type" and isinstance(t, list):
            own.append("type list " + "/".join(sorted(map(str, t))))
    return " > ".join(parts + own) or "top-level property"


def main():
    args = sys.argv[1:]
    only = None
    if "--only" in args:
        i = args.index("--only")
        flagged, label = args[i + 1], args[i + 2]
        only = set()
        for line in open(flagged):
            r = json.loads(line)
            t = r["t"].get(label, {})
            if any(c in t.get("hidden", {}) for c in CORE):
                only.add(r["i"])
        args = args[:i]
    tools_path, tpl_path, out_path = args[:3]
    tpl = _compile_jinja_template(open(tpl_path, encoding="utf-8").read())
    by_shape = collections.Counter()
    tools_by_shape = collections.defaultdict(set)
    examples = {}
    n_tools = 0
    for i, line in enumerate(open(tools_path)):
        if only is not None and i not in only:
            continue
        rec = json.loads(line)
        schema = rec["schema"]
        tool = {"type": "function", "function": {"name": rec["name"], "description": rec.get("description") or "", "parameters": schema}}
        base, err = render(tpl, tool)
        if err:
            continue
        hit = False
        for cat, path, mutate in facts(schema):
            if cat not in CORE:
                continue
            s2 = copy.deepcopy(schema)
            try:
                mutate(get(s2, path))
            except Exception:
                continue
            out, e2 = render(tpl, {"type": "function", "function": dict(tool["function"], parameters=s2)})
            if e2 is None and out == base:
                key = f"{cat}: {shape(schema, path, cat)}"
                by_shape[key] += 1
                tools_by_shape[key].add(i)
                examples.setdefault(key, {"server": rec["server"], "tool": rec["name"], "path": path})
                hit = True
        n_tools += hit
    rows = [{"shape": k, "facts": v, "tools": len(tools_by_shape[k]), "example": examples[k]} for k, v in by_shape.most_common()]
    json.dump({"tools_with_hidden_core_fact": n_tools, "shapes": rows}, open(out_path, "w"), indent=1)
    print("tools with a hidden core fact:", n_tools)
    for r in rows[:40]:
        print(f"{r['facts']:6d} facts {r['tools']:5d} tools  {r['shape']}    e.g. {r['example']['server']}/{r['example']['tool']}")


main()
