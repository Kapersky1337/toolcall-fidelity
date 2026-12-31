#!/usr/bin/env python
"""Random tool definitions, for shapes the real catalogue does not have: contradictory, nested, odd or empty.

Usage: random_tools.py <how many> <seed> <out.jsonl>   (same line format as _web/mcp-catalog/tools.jsonl)
"""
import json
import random
import sys

NAMES = ["city", "limit", "mode", "items", "type", "properties", "required", "description", "enum", "nullable",
         "keys", "values", "name", "default", "filters", "x-y", "naïve"]
DEFS = ["Mode", "Node", "Point"]
WORDS = ["Max results.", "How hard to look.", "A \"quoted\" word.", "Two\nlines.", "Blank\n\nline.", "Ends with a newline.\n", "é 键 😀", "back\\slash", ""]
DEFAULTS = [None, 1, 0, -3, 1.5, True, False, "a", "", "q\"q", [], ["x", "y"], {}, {"items": 1}, {"b": [1, {"c": None}], "a": "é"}]


def extras(r, s, share=1.0):
    if r.random() < .5 * share:
        s["description"] = r.choice(WORDS)
    if r.random() < .2 * share:
        s["default"] = r.choice(DEFAULTS)
    if r.random() < .06 * share:
        s["examples"] = r.sample(["e1", "two\nlines", 3, None, {"k": [1]}], r.randint(1, 3))
    if r.random() < .06 * share:
        s["title"] = r.choice(["Title", ""])
    return s


def typed(r, depth):
    t = r.choice(["string", "integer", "number", "boolean", "array", "object", "string", "object"])
    s = {"type": t}
    if t == "string" and r.random() < .4:
        s["enum"] = r.sample(["fast", "deep", "a \"b\"", "é"], r.randint(0, 3))
    if t in ("integer", "number") and r.random() < .3:
        s["enum"] = r.sample([1, 2, 3], r.randint(1, 3))
    if t == "array" and r.random() < .85:
        s["items"] = r.choice([True, [schema(r, 0)]]) if r.random() < .08 else schema(r, depth - 1)
    if t == "object" and depth > 0 and r.random() < .85:
        s.update(obj(r, depth))
    if r.random() < .2:
        others = [x for x in ("string", "integer", "null", "null") if x != t]
        s["type"] = [t, r.choice(others)] if r.random() < .8 else [t]
    if r.random() < .1:
        s["nullable"] = r.choice([True, False])
    if r.random() < .1:
        s["minimum" if t in ("integer", "number") else "format"] = 1 if t in ("integer", "number") else "date"
    return s


def obj(r, depth):
    names = r.sample(NAMES, r.randint(0, 3))
    s = {"properties": {n: schema(r, depth - 1) for n in names}}
    if names and r.random() < .6:
        s["required"] = r.sample(names, r.randint(0, len(names)))
    return s


def beside(r, depth):
    """Keys a parameter may carry next to a $ref or a union."""
    s = extras(r, {}, .6)
    if r.random() < .25:
        s.update(typed(r, depth))
    return s


def schema(r, depth):
    x = r.random()
    if x < .04:
        return r.choice([{}, True, {"description": "Max results."}, {"enum": ["a", 1, None]}, {"type": None}, {"const": "a"}])
    if depth <= 0 or x < .55:
        return extras(r, typed(r, depth))
    s = beside(r, depth)
    if x < .72:
        s["$ref"] = f"#/$defs/{r.choice(DEFS)}" if r.random() < .9 else r.choice(["#", "#/$defs/Nope", "#/properties/city"])
        return s
    branches = [schema(r, depth - 1) for _ in range(r.choice([1, 1, 2, 3]))]
    if r.random() < .5:
        branches.insert(r.randint(0, len(branches)), {"type": "null"})
    if r.random() < .1:
        branches = [r.choice([{"required": ["city"]}, {"format": "date"}, {"if": {"properties": {}}, "then": {"required": []}}])]
    s[r.choice(["anyOf", "anyOf", "oneOf", "oneOf", "allOf"])] = branches
    return s


def tool(r):
    s = {"type": "object", **obj(r, 3)}
    if r.random() < .9:
        s["$defs"] = {d: schema(r, 1) for d in DEFS}
    if r.random() < .03:
        s = r.choice([{}, {"type": "object"}, {"type": "object", "properties": {}}, {"properties": {"city": {"type": "string"}}}])
    return {"server": "random", "name": "t", "description": r.choice(WORDS), "schema": s}


if __name__ == "__main__":
    n, seed, path = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    rng = random.Random(seed)
    with open(path, "w", encoding="utf-8") as f:
        for _ in range(n):
            f.write(json.dumps(tool(rng), ensure_ascii=False) + "\n")
