#!/usr/bin/env python
"""Same measurement as realtools.py, but through OpenAI's official `openai-harmony`
library (the renderer OpenAI says its gpt-oss template follows) instead of a Jinja file.

Usage: realtools_harmony.py <tools.jsonl> <out.jsonl> [--limit N] [--max-facts N]
Run with the .venv-harmony python and -I.
"""
import ast, copy, json, sys, time, pathlib
from openai_harmony import (load_harmony_encoding, HarmonyEncodingName, Conversation, Message, Role,
                            DeveloperContent, SystemContent, ToolDescription)

# one source of truth for the fact generator: lift it from realtools.py without importing transformers
src = (pathlib.Path(__file__).parent / "realtools.py").read_text()
ns = {"S": "zqsentinel7",
      "CONSTRAINTS": ("format", "pattern", "minimum", "maximum", "minLength", "maxLength", "minItems", "maxItems", "const")}
for node in ast.parse(src).body:
    if isinstance(node, ast.FunctionDef) and node.name in ("far", "facts", "get", "used_definitions"):
        exec(compile(ast.Module([node], []), "realtools.py", "exec"), ns)
far, facts, get = ns["far"], ns["facts"], ns["get"]

enc = load_harmony_encoding(HarmonyEncodingName.HARMONY_GPT_OSS)


def render(name, description, schema):
    try:
        dev = DeveloperContent.new().with_function_tools([ToolDescription.new(name, description, parameters=schema)])
        convo = Conversation.from_messages([
            Message.from_role_and_content(Role.SYSTEM, SystemContent.new()),
            Message.from_role_and_content(Role.DEVELOPER, dev),
            Message.from_role_and_content(Role.USER, "Hello.")])
        return enc.decode(enc.render_conversation_for_completion(convo, Role.ASSISTANT)), None
    except BaseException as e:
        return None, f"{type(e).__name__}: {str(e)[:120]}"


def main():
    args = sys.argv[1:]
    limit = None
    if "--limit" in args:
        i = args.index("--limit"); limit = int(args[i + 1]); del args[i:i + 2]
    max_facts = None
    if "--max-facts" in args:
        i = args.index("--max-facts"); max_facts = int(args[i + 1]); del args[i:i + 2]
    tools_path, out_path = args
    t0 = time.time()
    with open(out_path, "w") as f:
        for i, line in enumerate(open(tools_path)):
            if limit is not None and i >= limit:
                break
            rec = json.loads(line)
            schema = rec["schema"]
            fs = facts(schema)
            truncated = max_facts is not None and len(fs) > max_facts
            if truncated:
                step = len(fs) / max_facts
                fs = [fs[int(j * step)] for j in range(max_facts)]
            row = {"i": i, "server": rec["server"], "name": rec["name"], "facts": len(fs), "truncated": truncated, "t": {}}
            base, err = render(rec["name"], rec.get("description") or "", schema)
            if err:
                row["t"]["harmony_lib"] = {"crash": err}
            else:
                res = {"tool_name_seen": rec["name"] in base, "hidden": {}, "total": {}, "mut_crash": 0}
                for cat, path, mutate in fs:
                    s2 = copy.deepcopy(schema)
                    try:
                        mutate(get(s2, path))
                    except Exception:
                        continue
                    out, e2 = render(rec["name"], rec.get("description") or "", s2)
                    res["total"][cat] = res["total"].get(cat, 0) + 1
                    if e2:
                        res["mut_crash"] += 1
                    elif out == base:
                        res["hidden"][cat] = res["hidden"].get(cat, 0) + 1
                row["t"]["harmony_lib"] = res
            f.write(json.dumps(row) + "\n")
            if i % 1000 == 0:
                f.flush(); print(i, f"{time.time()-t0:.0f}s", flush=True)
    print("done", f"{time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
