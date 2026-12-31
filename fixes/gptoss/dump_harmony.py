#!/usr/bin/env python
"""Write the `namespace functions {...}` block OpenAI's openai-harmony library produces for every tool.
Usage: dump_harmony.py <tools.jsonl> <out.jsonl.gz>   (.venv-harmony, python -I)"""
import gzip
import json
import sys
from openai_harmony import (load_harmony_encoding, HarmonyEncodingName, Conversation, Message, Role,
                            DeveloperContent, SystemContent, ToolDescription)

enc = load_harmony_encoding(HarmonyEncodingName.HARMONY_GPT_OSS)
with gzip.open(sys.argv[2], "wt", encoding="utf-8") as f:
    for i, line in enumerate(open(sys.argv[1], encoding="utf-8")):
        r = json.loads(line)
        try:
            dev = DeveloperContent.new().with_function_tools([ToolDescription.new(r["name"], r.get("description") or "", parameters=r["schema"])])
            convo = Conversation.from_messages([
                Message.from_role_and_content(Role.SYSTEM, SystemContent.new()),
                Message.from_role_and_content(Role.DEVELOPER, dev),
                Message.from_role_and_content(Role.USER, "Hello.")])
            out = enc.decode(enc.render_conversation_for_completion(convo, Role.ASSISTANT))
            a = out.index("namespace functions {")
            b = out.index("} // namespace functions", a) + len("} // namespace functions")
            row = {"i": i, "ns": out[a:b]}
        except BaseException as e:
            row = {"i": i, "error": f"{type(e).__name__}: {str(e)[:100]}"}
        f.write(json.dumps(row) + "\n")
