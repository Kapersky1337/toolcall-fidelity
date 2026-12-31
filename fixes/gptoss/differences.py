#!/usr/bin/env python
"""Why the published gpt-oss template and openai-harmony write a real tool differently.

Usage: differences.py <tools.jsonl> <published ns.jsonl.gz> <library ns.jsonl.gz> <out.json>
The two .gz files are the `namespace functions { ... }` texts made by dump_jinja.py and dump_harmony.py.
A tool can have several reasons. "only other differences" are tools none of the named reasons covers.
"""
import collections
import gzip
import json
import re
import sys

tools_path, published_path, library_path, out_path = sys.argv[1:]
tools = [json.loads(line) for line in open(tools_path, encoding="utf-8") if line.strip()]


def texts(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def below(node, top=True, in_array=False):
    """Every schema node the library writes out: properties and items, with whether it sits inside an array."""
    if not isinstance(node, dict):
        return
    if not top:
        yield node, in_array
    if (top or node.get("type") == "object") and isinstance(node.get("properties"), dict):
        for child in node["properties"].values():
            yield from below(child, False, in_array)
    elif node.get("type") == "array":
        yield from below(node.get("items"), False, True)


def string_enum(node):
    return isinstance(node, dict) and node.get("type") == "string" and isinstance(node.get("enum"), list) and bool(node["enum"])


def values(node):
    return " | ".join(f'"{v}"' for v in node["enum"] if isinstance(v, str))


def descriptions(node):
    """First line of the description of each property of an object."""
    return [p["description"].split("\n")[0] for p in (node.get("properties") or {}).values()
            if isinstance(p, dict) and isinstance(p.get("description"), str) and p["description"]]


published, library = texts(published_path), texts(library_path)
assert len(tools) == len(published) == len(library)
reasons = collections.defaultdict(set)
for i, (tool, pub, lib) in enumerate(zip(tools, published, library)):
    if "ns" not in pub:
        reasons["the template fails"].add(i)
        continue
    a, b = pub["ns"], lib["ns"]
    if a == b:
        continue
    reasons["different"].add(i)
    nodes = list(below(tool["schema"]))
    lines = (tool.get("description") or "").replace("\r\n", "\n").split("\n")
    if re.search(r"// default: .*,\n", a) and not re.search(r"// default: .*,\n", b):
        reasons["comma after a default"].add(i)
    if len(lines[:-1] if lines[-1] == "" else lines) > 1:
        reasons["tool description with several lines"].add(i)
    if not tool["schema"].get("properties"):
        reasons["no parameters"].add(i)
    objects = [n for n, in_array in nodes if n.get("type") == "object" and not in_array]
    if objects:
        reasons["object parameter"].add(i)
    if any(d in b and d not in a for n in objects for d in descriptions(n)):
        reasons["object parameter, a description of its properties is lost"].add(i)
    if a.count("any[]") > b.count("any[]"):
        reasons["array written as any[]"].add(i)
    if any(n.get("type") == "array" and string_enum(n.get("items")) and values(n["items"]) in b and values(n["items"]) not in a for n, _ in nodes):
        reasons["array of allowed strings, the values are lost"].add(i)

named = [k for k in reasons if k not in ("different", "the template fails")]
reasons["only other differences"] = reasons["different"] - set().union(*(reasons[k] for k in named))
result = {k: len(v) for k, v in sorted(reasons.items(), key=lambda kv: -len(kv[1]))}
result["same"] = len(tools) - len(reasons["different"]) - len(reasons["the template fails"])
json.dump({"tools": len(tools), "count": result, "only_other_differences": sorted(reasons["only other differences"])}, open(out_path, "w"), indent=1)
print(json.dumps(result, indent=1))
