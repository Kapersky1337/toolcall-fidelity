#!/usr/bin/env python
"""How many real tools lose a `const` (a parameter with one allowed value)? realtools.py files `const` under limits,
so it is not in the headline count. This adds it.

Usage: const_count.py <tools.jsonl> <realtools result.jsonl> <label in that result>=<template.jinja> [...]
Run with `python -I` from the repository."""
import copy
import importlib.util
import json
import sys

spec = importlib.util.spec_from_file_location("realtools", "scripts/realtools.py")
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)

tools = [json.loads(line) for line in open(sys.argv[1], encoding="utf-8")]
result = [json.loads(line) for line in open(sys.argv[2], encoding="utf-8")]
for arg in sys.argv[3:]:
    label, path = arg.split("=", 1)
    tpl = rt._compile_jinja_template(open(path, encoding="utf-8").read())
    lossy = {r["i"] for r in result if "crash" in r["t"][label] or any(c in r["t"][label]["hidden"] for c in rt.CORE)}
    have, hidden = set(), set()
    for i, r in enumerate(tools):
        if '"const"' not in json.dumps(r["schema"]):
            continue

        def show(schema):
            return rt.render(tpl, {"type": "function", "function": {
                "name": r["name"], "description": r.get("description") or "", "parameters": schema}})
        base, error = show(r["schema"])
        for kind, at, _ in rt.facts(r["schema"]):
            if kind != "constraint" or "const" not in rt.get(r["schema"], at):
                continue
            have.add(i)
            changed = copy.deepcopy(r["schema"])
            rt.get(changed, at)["const"] = rt.S
            if not error and show(changed)[0] == base:
                hidden.add(i)
    print(f"{label}: {len(have)} tools have a const, hidden in {len(hidden)}; tools that lose a fact: {len(lossy)}, with const {len(lossy | hidden)}")
