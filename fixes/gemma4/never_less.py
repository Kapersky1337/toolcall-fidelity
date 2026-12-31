#!/usr/bin/env python
"""Does the patched template ever show LESS than the published one?

Every fact of every tool is changed one at a time (the same facts as scripts/realtools.py). A fact that changes
the published prompt but not the patched one is a regression, and so is a tool that only the patched file fails on.
A pointer such as `#/$defs/Mode` may disappear only when the definition it names is written in its place.

Usage: never_less.py <published.jinja> <patched.jinja> <tools.jsonl> [part/parts]   (python -I, from the repository)
"""
import collections
import copy
import importlib.util
import json
import sys

spec = importlib.util.spec_from_file_location("realtools", "scripts/realtools.py")
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)


def as_tool(row, schema):
    return {"type": "function", "function": {"name": row["name"], "description": row.get("description") or "", "parameters": schema}}


def references(node):
    if isinstance(node, dict):
        if isinstance(node.get("$ref"), str):
            yield node["$ref"]
        for child in node.values():
            yield from references(child)
    elif isinstance(node, list):
        for child in node:
            yield from references(child)


def definition(schema, ref):
    parts = ref.split("/")
    group = schema.get(parts[1]) if len(parts) == 3 and parts[0] == "#" else None
    found = group.get(parts[2]) if isinstance(group, dict) else None
    return found if isinstance(found, dict) else None


def main():
    published, patched, tools = sys.argv[1:4]
    part, parts = (int(x) for x in sys.argv[4].split("/")) if len(sys.argv) > 4 else (0, 1)
    P, N = (rt._compile_jinja_template(open(p, encoding="utf-8").read()) for p in (published, patched))
    n = collections.Counter()
    kinds = collections.Counter()
    for i, line in enumerate(open(tools, encoding="utf-8")):
        if i % parts != part:
            continue
        row = json.loads(line)
        s = row["schema"]
        a, ea = rt.render(P, as_tool(row, s))
        b, eb = rt.render(N, as_tool(row, s))
        n["tools"] += 1
        n["only the patched file fails"] += bool(eb and not ea)
        n["both fail"] += bool(ea and eb)
        if ea or eb:
            continue
        for ref in set(references(s)):
            pointer = f'$ref:<|"|>{ref}<|"|>'
            if pointer in a and pointer not in b and not definition(s, ref):
                n["regressions"] += 1
                kinds[f"pointer {ref} lost in tool {i}"] += 1
        for cat, path, mutate in rt.facts(s):
            c = copy.deepcopy(s)
            mutate(rt.get(c, path))
            shown_a = rt.render(P, as_tool(row, c))[0] != a
            shown_b = rt.render(N, as_tool(row, c))[0] != b
            n["facts"] += 1
            n["shown by the published file"] += shown_a
            n["shown by the patched file"] += shown_b
            if shown_a and not shown_b:
                n["regressions"] += 1
                at = rt.get(s, path)
                kinds[f"{cat} at {sorted(at) if isinstance(at, dict) else at} in tool {i}"] += 1
    n["regressions"] += 0
    print(json.dumps(n))
    for k, v in kinds.most_common(10):
        print(f"  {v}  {k}")


if __name__ == "__main__":
    main()
