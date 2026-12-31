#!/usr/bin/env python
"""Write the `namespace functions {...}` block a gpt-oss Jinja template produces for every tool.
Usage: dump_jinja.py <tools.jsonl> <template.jinja> <out.jsonl.gz>   (transformers venv, python -I)"""
import gzip
import json
import signal
import sys
from transformers.utils.chat_template_utils import _compile_jinja_template


class Timeout(Exception):
    pass


def _alarm(*a):
    raise Timeout()


signal.signal(signal.SIGALRM, _alarm)
tpl = _compile_jinja_template(open(sys.argv[2], encoding="utf-8").read())
with gzip.open(sys.argv[3], "wt", encoding="utf-8") as f:
    for i, line in enumerate(open(sys.argv[1], encoding="utf-8")):
        r = json.loads(line)
        tool = {"type": "function", "function": {"name": r["name"], "description": r.get("description") or "", "parameters": r["schema"]}}
        signal.setitimer(signal.ITIMER_REAL, 6)
        try:
            out = tpl.render(messages=[{"role": "user", "content": "Hello."}], tools=[tool], add_generation_prompt=True)
            a = out.index("namespace functions {")
            b = out.index("} // namespace functions", a) + len("} // namespace functions")
            row = {"i": i, "ns": out[a:b]}
        except Timeout:
            row = {"i": i, "error": "Timeout"}
        except Exception as e:
            row = {"i": i, "error": f"{type(e).__name__}: {str(e)[:100]}"}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        f.write(json.dumps(row) + "\n")
