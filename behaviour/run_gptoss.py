#!/usr/bin/env python
"""Does the fix change what the model does? NOT RUN YET: needs a model.

For every real tool where the published gpt-oss template hides a fact, ask the model to call
that tool once, with the tool written by each template in turn, and check the call against
the tool's own schema (right types, allowed values, required parameters present).

The prompt is built here and sent to a raw text-completions endpoint, so the server's own
template is not involved. Any OpenAI-compatible `/completions` endpoint works
(a hosted one, or llama.cpp / vLLM on a machine with the model).

    BASE_URL=https://.../v1 API_KEY=... MODEL=openai/gpt-oss-20b \\
    python -I behaviour/run_gptoss.py _web/mcp-catalog/tools.jsonl out/fix/realtools_gptoss_fix.jsonl \\
        out/behaviour_gptoss.jsonl published=_web/live/openai_gpt-oss-120b.jinja \\
        parity=fixes/gptoss/chat_template.parity.jinja extended=fixes/gptoss/chat_template.extended.jinja [--limit N]

`--stub` answers every prompt with a fixed call, to test this script without a model.
"""
import json
import os
import re
import sys
import urllib.request

from transformers.utils.chat_template_utils import _compile_jinja_template

CORE = ("type", "enum", "description", "property", "required", "reference")
ASK = "Call the tool `{name}` once. Give a realistic value for every parameter it accepts, including the optional ones."


def affected(flagged_path, label="gptoss_published"):
    """Row numbers of tools where that template hides a core fact (or fails)."""
    rows = set()
    for line in open(flagged_path):
        r = json.loads(line)
        t = r["t"].get(label, {})
        if "crash" in t or any(c in t.get("hidden", {}) for c in CORE):
            rows.add(r["i"])
    return rows


def complete(prompt):
    body = json.dumps({"model": os.environ["MODEL"], "prompt": prompt, "max_tokens": 1200, "temperature": 0,
                       "stop": ["<|call|>"], "skip_special_tokens": False}).encode()
    req = urllib.request.Request(os.environ["BASE_URL"].rstrip("/") + "/completions", data=body,
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer " + os.environ["API_KEY"]})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.load(resp)["choices"][0]["text"]


def parse_call(text):
    """(tool name, arguments) from harmony output, or (None, None)."""
    m = None
    for m in re.finditer(r"to=functions\.([A-Za-z0-9_.\-]+)", text):
        pass
    if m is None:
        return None, None
    start = text.find("{", m.end())
    if start < 0:
        return m.group(1), None
    try:
        args, _ = json.JSONDecoder().raw_decode(text[start:])
    except ValueError:
        return m.group(1), None
    return m.group(1), args


def resolve(schema, root, depth=0):
    while isinstance(schema, dict) and isinstance(schema.get("$ref"), str) and depth < 8:
        node = root
        for part in schema["$ref"].lstrip("#/").split("/"):
            node = node[int(part)] if isinstance(node, list) else node.get(part) if isinstance(node, dict) else None
            if node is None:
                return {}
        schema, depth = node, depth + 1
    return schema


def problems(value, schema, root, path="", depth=0):
    """Why `value` does not fit `schema`: types, allowed values, required, nested. Empty list = fits."""
    schema = resolve(schema, root)
    if not isinstance(schema, dict) or depth > 12:
        return []
    for key in ("anyOf", "oneOf"):
        if isinstance(schema.get(key), list) and schema[key]:
            tries = [problems(value, s, root, path, depth + 1) for s in schema[key]]
            return [] if any(not t for t in tries) else min(tries, key=len)
    out = []
    types = schema.get("type")
    types = [types] if isinstance(types, str) else types if isinstance(types, list) else []
    checks = {"string": lambda v: isinstance(v, str), "boolean": lambda v: isinstance(v, bool),
              "integer": lambda v: isinstance(v, int) and not isinstance(v, bool) or isinstance(v, float) and v.is_integer(),
              "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
              "object": lambda v: isinstance(v, dict), "array": lambda v: isinstance(v, list), "null": lambda v: v is None}
    if types and not any(checks.get(t, lambda v: True)(value) for t in types):
        return [f"{path or '(root)'}: wrong type, wanted {'/'.join(types)}"]
    if isinstance(schema.get("enum"), list) and value not in schema["enum"]:
        out.append(f"{path or '(root)'}: not an allowed value")
    if isinstance(value, dict):
        props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
        for k in schema.get("required") or []:
            if k not in value:
                out.append(f"{path}/{k}: required, missing")
        for k, v in value.items():
            if k in props:
                out += problems(v, props[k], root, f"{path}/{k}", depth + 1)
            elif props and schema.get("additionalProperties") is False:
                out.append(f"{path}/{k}: not a parameter of this tool")
    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        for i, v in enumerate(value[:20]):
            out += problems(v, schema["items"], root, f"{path}/{i}", depth + 1)
    return out


def main():
    args = sys.argv[1:]
    stub = "--stub" in args
    limit = int(args[args.index("--limit") + 1]) if "--limit" in args else None
    args = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] != "--limit")]
    tools_path, flagged_path, out_path = args[:3]
    templates = {a.split("=", 1)[0]: _compile_jinja_template(open(a.split("=", 1)[1], encoding="utf-8").read()) for a in args[3:]}
    want = affected(flagged_path)
    score = {k: {"asked": 0, "called": 0, "valid": 0} for k in templates}
    done = 0
    with open(out_path, "w") as f:
        for i, line in enumerate(open(tools_path)):
            if i not in want or (limit is not None and done >= limit):
                continue
            rec = json.loads(line)
            tool = {"type": "function", "function": {"name": rec["name"], "description": rec.get("description") or "", "parameters": rec["schema"]}}
            row = {"i": i, "server": rec["server"], "tool": rec["name"], "arms": {}}
            for label, tpl in templates.items():
                try:
                    prompt = tpl.render(messages=[{"role": "user", "content": ASK.format(name=rec["name"])}], tools=[tool], add_generation_prompt=True)
                except Exception as e:
                    row["arms"][label] = {"error": f"template: {type(e).__name__}"}
                    score[label]["asked"] += 1
                    continue
                text = ('<|channel|>commentary to=functions.' + rec["name"] + ' <|constrain|>json<|message|>{}') if stub else complete(prompt)
                name, call_args = parse_call(text)
                why = problems(call_args, rec["schema"], rec["schema"]) if isinstance(call_args, dict) else ["no arguments parsed"]
                ok = name == rec["name"] and not why
                score[label]["asked"] += 1
                score[label]["called"] += name == rec["name"]
                score[label]["valid"] += ok
                row["arms"][label] = {"called": name, "valid": ok, "problems": why[:5], "output": text[-600:]}
            f.write(json.dumps(row) + "\n")
            done += 1
    print(json.dumps({"tools": done, "score": score}, indent=1))


if __name__ == "__main__":
    main()
