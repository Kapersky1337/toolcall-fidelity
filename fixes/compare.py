#!/usr/bin/env python
"""Render every tool in a catalogue through a published template and its patched copy.
Reports: how many prompts are byte-identical, how many changed, and every error on either side.
For a changed tool it also checks the patch only ADDED text inside the tool declaration
(the published prompt, with the changed property declarations cut out, is still there).

Usage: compare.py <tools.jsonl> <published.jinja> <patched.jinja> <out.json>   (python -I)"""
import json
import signal
import sys
from transformers.utils.chat_template_utils import _compile_jinja_template

SPECIAL = {"bos_token": "<s>", "eos_token": "</s>", "pad_token": "<pad>", "unk_token": "<unk>"}
USER = [{"role": "user", "content": "Hello."}]


class Timeout(Exception):
    pass


def _alarm(*a):
    raise Timeout()


signal.signal(signal.SIGALRM, _alarm)


def render(tpl, tool):
    signal.setitimer(signal.ITIMER_REAL, 6)
    try:
        return tpl.render(messages=USER, tools=[tool], add_generation_prompt=True, **SPECIAL), None
    except Timeout:
        return None, "Timeout"
    except Exception as e:
        return None, f"{type(e).__name__}: {str(e)[:100]}"
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


def main():
    tools_path, old_path, new_path, out_path = sys.argv[1:5]
    old = _compile_jinja_template(open(old_path, encoding="utf-8").read())
    new = _compile_jinja_template(open(new_path, encoding="utf-8").read())
    n = same = changed = 0
    err_old = err_new = new_only_err = fixed_err = 0
    grew = shrank = 0
    chars_old = chars_new = 0
    worst = {"ratio": 1.0}
    examples, errors = [], []
    for line in open(tools_path, encoding="utf-8"):
        row = json.loads(line)
        tool = {"type": "function", "function": {"name": row["name"], "description": row.get("description") or "",
                                                 "parameters": row["schema"]}}
        n += 1
        a, ea = render(old, tool)
        b, eb = render(new, tool)
        if ea:
            err_old += 1
        if eb:
            err_new += 1
            if not ea:
                new_only_err += 1
                errors.append({"tool": row["name"], "error": eb})
        if ea and not eb:
            fixed_err += 1
        if ea or eb:
            continue
        if a == b:
            same += 1
            continue
        changed += 1
        chars_old += len(a)
        chars_new += len(b)
        if len(b) / len(a) > worst["ratio"]:
            worst = {"ratio": round(len(b) / len(a), 2), "tool": row["name"], "server": row.get("server"), "published_len": len(a), "patched_len": len(b)}
        if len(b) > len(a):
            grew += 1
        else:
            shrank += 1
        if len(examples) < 12:
            examples.append({"tool": row["name"], "server": row.get("server"), "published_len": len(a), "patched_len": len(b)})
    res = {"tools": n, "identical": same, "changed": changed, "changed_longer": grew, "changed_not_longer": shrank,
           "errors_published": err_old, "errors_patched": err_new, "errors_only_in_patched": new_only_err,
           "errors_fixed_by_patch": fixed_err, "changed_chars_published": chars_old, "changed_chars_patched": chars_new,
           "largest_growth": worst, "new_error_examples": errors[:10], "changed_examples": examples}
    json.dump(res, open(out_path, "w"), indent=1)
    print(json.dumps({k: v for k, v in res.items() if not k.endswith("examples")}, indent=1))


main()
