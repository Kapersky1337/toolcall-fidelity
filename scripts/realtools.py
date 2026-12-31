#!/usr/bin/env python
"""How much of a REAL tool's definition reaches the prompt?

For every tool in a catalogue and every template: change one fact in the tool's
JSON Schema (a description, an allowed value, a type, a parameter name, a reference, ...) and
render again. If the prompt does not change, the model is never shown that fact.

Usage: realtools.py <tools.jsonl> <out.jsonl> <label=template.jinja> [...] [--limit N] [--max-facts N]
Run with `python -I`. Every fact is tried. --max-facts tries at most N per tool, evenly spaced, which is faster
and can miss a loss in a very large tool (156 of the 9,971 tools have more than 80 facts).
"""
import copy
import json
import signal
import sys
import time

from transformers.utils.chat_template_utils import _compile_jinja_template

SPECIAL = {"bos_token": "<s>", "eos_token": "</s>", "pad_token": "<pad>", "unk_token": "<unk>"}
S = "zqsentinel7"
CONSTRAINTS = ("format", "pattern", "minimum", "maximum", "minLength", "maxLength", "minItems", "maxItems", "const")
CORE = ("type", "enum", "description", "property", "required", "reference")


class Timeout(Exception):
    pass


def _alarm(signum, frame):
    raise Timeout()


signal.signal(signal.SIGALRM, _alarm)
USER = [{"role": "user", "content": "Hello."}]


def render(tpl, tool):
    signal.setitimer(signal.ITIMER_REAL, 6)
    try:
        return tpl.render(messages=USER, tools=[tool], add_generation_prompt=True, **SPECIAL), None
    except Timeout:
        return None, "Timeout"
    except Exception as e:
        return None, f"{type(e).__name__}: {str(e)[:120]}"
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


def get(node, path):
    for p in path:
        node = node[p]
    return node


def far(t):
    """A clearly different type. integer and number both map to string, so a format
    that writes both as `number` is not counted as hiding the type."""
    return "string" if t in ("integer", "number") else "integer"


def facts(schema):
    """Yield (category, path, mutate) where mutate edits a deep copy in place."""
    out = []

    def walk(node, path, depth):
        if not isinstance(node, dict):
            return
        if isinstance(node.get("$ref"), str) and depth > 0:
            # the reference is the parameter's whole type: is the model shown that it points anywhere?
            out.append(("reference", path, lambda n: n.__setitem__("$ref", n["$ref"] + "_zq7")))
        if isinstance(node.get("description"), str) and depth > 0:
            out.append(("description", path, lambda n: n.__setitem__("description", n["description"] + " " + S)))
        if isinstance(node.get("enum"), list) and node["enum"]:
            out.append(("enum", path, lambda n: n.__setitem__("enum", list(n["enum"]) + [S])))
        t = node.get("type")
        if isinstance(t, str) and depth > 0:
            out.append(("type", path, lambda n: n.__setitem__("type", far(n["type"]))))
            if t in ("integer", "number"):
                # separate, minor: is the model told integer versus number?
                out.append(("number_kind", path,
                            lambda n: n.__setitem__("type", "number" if n["type"] == "integer" else "integer")))
        elif isinstance(t, list) and t and depth > 0:
            def mut(n):
                tl = list(n["type"])
                for i, x in enumerate(tl):
                    if x != "null":
                        tl[i] = far(x)
                        break
                n["type"] = tl
            out.append(("type", path, mut))
        if "default" in node and depth > 0:
            out.append(("default", path, lambda n: n.__setitem__("default", S)))
        for c in CONSTRAINTS:
            if c in node:
                out.append(("constraint", path,
                            lambda n, c=c: n.__setitem__(c, S if isinstance(n[c], str) else 791979)))
        props = node.get("properties")
        if isinstance(props, dict) and props:
            req = node.get("required") if isinstance(node.get("required"), list) else []
            first = next(iter(props))

            def toggle(n, k=first):
                r = list(n.get("required") or [])
                if k in r:
                    r.remove(k)
                else:
                    r.append(k)
                n["required"] = r
            out.append(("required", path, toggle))
            for k, v in props.items():
                def rename(n, k=k):
                    p = n["properties"]
                    n["properties"] = {(kk + "_zq7" if kk == k else kk): vv for kk, vv in p.items()}
                    if isinstance(n.get("required"), list):
                        n["required"] = [(x + "_zq7" if x == k else x) for x in n["required"]]
                out.append(("property", path, rename))
                walk(v, path + ["properties", k], depth + 1)
        if isinstance(node.get("items"), dict):
            walk(node["items"], path + ["items"], depth + 1)
        for key in ("anyOf", "oneOf", "allOf"):
            if isinstance(node.get(key), list):
                for i, v in enumerate(node[key]):
                    walk(v, path + [key, i], depth + 1)
        for key in ("$defs", "definitions"):
            if isinstance(node.get(key), dict):
                for k, v in node[key].items():
                    # a definition nothing points at is dead weight, not a hidden fact
                    if depth > 0 or f"#/{key}/{k}" in used:
                        walk(v, path + [key, k], depth + 1)

    used = used_definitions(schema)
    walk(schema, [], 0)
    return out


def used_definitions(schema):
    """The "#/$defs/Name" pointers reachable from the tool's own parameters, following references."""
    if not isinstance(schema, dict):
        return set()
    defs = {}
    for key in ("$defs", "definitions"):
        if isinstance(schema.get(key), dict):
            for k, v in schema[key].items():
                defs[f"#/{key}/{k}"] = v

    def refs(node, acc):
        if isinstance(node, dict):
            if isinstance(node.get("$ref"), str):
                acc.add(node["$ref"])
            for v in node.values():
                refs(v, acc)
        elif isinstance(node, list):
            for v in node:
                refs(v, acc)
        return acc

    seen = set()
    todo = list(refs({k: v for k, v in schema.items() if k not in ("$defs", "definitions")}, set()))
    while todo:
        r = todo.pop()
        # a pointer deeper into a definition still makes that definition used
        head = "/".join(r.split("/")[:3])
        if head in seen:
            continue
        seen.add(head)
        if head in defs:
            todo += list(refs(defs[head], set()))
    return seen


def main():
    args = sys.argv[1:]
    limit = None
    if "--limit" in args:
        i = args.index("--limit")
        limit = int(args[i + 1])
        del args[i:i + 2]
    max_facts = None
    if "--max-facts" in args:
        i = args.index("--max-facts")
        max_facts = int(args[i + 1])
        del args[i:i + 2]
    tools_path, out_path, *tspecs = args
    templates = {}
    for spec in tspecs:
        label, path = spec.split("=", 1)
        templates[label] = _compile_jinja_template(open(path, encoding="utf-8").read())
    done = set()
    try:
        for line in open(out_path):
            done.add(json.loads(line)["i"])
    except FileNotFoundError:
        pass
    t0 = time.time()
    with open(out_path, "a") as f:
        for i, line in enumerate(open(tools_path)):
            if limit is not None and i >= limit:
                break
            if i in done:
                continue
            rec = json.loads(line)
            schema = rec["schema"]
            tool = {"type": "function", "function": {
                "name": rec["name"], "description": rec.get("description") or "", "parameters": schema}}
            fs = facts(schema)
            truncated = max_facts is not None and len(fs) > max_facts
            if truncated:
                step = len(fs) / max_facts
                fs = [fs[int(j * step)] for j in range(max_facts)]
            row = {"i": i, "server": rec["server"], "name": rec["name"], "facts": len(fs),
                   "truncated": truncated, "t": {}}
            for label, tpl in templates.items():
                base, err = render(tpl, tool)
                if err:
                    row["t"][label] = {"crash": err}
                    continue
                res = {"tool_name_seen": rec["name"] in base, "hidden": {}, "total": {}, "mut_crash": 0}
                for cat, path, mutate in fs:
                    s2 = copy.deepcopy(schema)
                    try:
                        mutate(get(s2, path))
                    except Exception:
                        continue
                    t2 = {"type": "function", "function": dict(tool["function"], parameters=s2)}
                    out, e2 = render(tpl, t2)
                    res["total"][cat] = res["total"].get(cat, 0) + 1
                    if e2:
                        res["mut_crash"] += 1
                    elif out == base:
                        res["hidden"][cat] = res["hidden"].get(cat, 0) + 1
                row["t"][label] = res
            f.write(json.dumps(row) + "\n")
            if i % 500 == 0:
                f.flush()
                print(i, f"{time.time()-t0:.0f}s", flush=True)
    print("done", f"{time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
