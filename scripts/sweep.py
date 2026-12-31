#!/usr/bin/env python
"""Tool-call fidelity census over a corpus of chat templates.

Text level only: no weights, no tokenizer files, no inference. Each template is
rendered with transformers' own Jinja environment.

Two questions per template:

1. ARGUMENTS. Can two different tool calls in the history render to the same
   prompt? If so the model cannot tell which one it made.
2. SCHEMA. Which parts of a tool's JSON Schema never reach the prompt?

Usage: sweep.py <templates_dir> <index.json> <out.jsonl>
Run with `python -I` so nothing in the corpus directory is importable.
"""
import json
import signal
import sys
import time

from transformers.utils.chat_template_utils import _compile_jinja_template

SPECIAL = {"bos_token": "<s>", "eos_token": "</s>", "pad_token": "<pad>", "unk_token": "<unk>"}
RENDER_SECONDS = 4


class Timeout(Exception):
    pass


def _alarm(signum, frame):
    raise Timeout()


signal.signal(signal.SIGALRM, _alarm)


def render(tpl, messages, tools=None, agp=True):
    """Return (text, None) or (None, 'ErrType: msg')."""
    signal.setitimer(signal.ITIMER_REAL, RENDER_SECONDS)
    try:
        kw = dict(messages=messages, add_generation_prompt=agp, **SPECIAL)
        if tools is not None:
            kw["tools"] = tools
        return tpl.render(**kw), None
    except Timeout:
        return None, "Timeout"
    except Exception as e:  # templates raise all sorts
        return None, f"{type(e).__name__}: {str(e)[:160]}"
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


# ---------------------------------------------------------------- arguments

def save_row_tool(prop_schema):
    return [{
        "type": "function",
        "function": {
            "name": "save_row",
            "description": "Save one row.",
            "parameters": {
                "type": "object",
                "properties": {"f01": dict(prop_schema, description="The field.")},
                "required": ["f01"],
            },
        },
    }]


# History shapes, most standard first. A template is tested on the first shape
# that renders AND where changing the argument changes the prompt.
SHAPES = [
    {"content": c, "id": i, "result": r}
    for r in (True, False)
    for i in ("call_1", "abcdefghi")
    for c in ("empty", "absent", "none")
]


def history(value, shape):
    call = {"type": "function", "id": shape["id"],
            "function": {"name": "save_row", "arguments": {"f01": value}}}
    asst = {"role": "assistant", "tool_calls": [call]}
    if shape["content"] == "empty":
        asst["content"] = ""
    elif shape["content"] == "none":
        asst["content"] = None
    msgs = [{"role": "user", "content": "Save the row."}, asst]
    if shape["result"]:
        msgs.append({"role": "tool", "tool_call_id": shape["id"], "name": "save_row", "content": "ok"})
    return msgs


def render_history(tpl, value, shape, prop_schema):
    return render(tpl, history(value, shape), tools=save_row_tool(prop_schema), agp=shape["result"])


# value, string spellings to compare against, JSON Schema type name
TYPE_PAIRS = {
    "null": (None, ["null", "None"], "null"),
    "true": (True, ["true", "True"], "boolean"),
    "false": (False, ["false", "False"], "boolean"),
    "int": (42, ["42"], "integer"),
    "float": (1.5, ["1.5"], "number"),
    "object": ({"k": 1}, ['{"k": 1}', '{"k":1}', "{'k': 1}"], "object"),
    "array": ([1, 2], ["[1, 2]", "[1,2]"], "array"),
}

# pairs of plain strings that differ only in whitespace
SPACE_PAIRS = {
    "lead_space": ("x", " x"),
    "trail_space": ("x", "x "),
    "lead_newline": ("x", "\nx"),
    "trail_newline": ("x", "x\n"),
}

# pairs of different falsy values (a template that skips falsy arguments merges them)
FALSY_PAIRS = {
    "empty_vs_null": ("", None),
    "zero_vs_null": (0, None),
    "false_vs_null": (False, None),
    "zero_vs_false": (0, False),
}
ANY_SCHEMA = {"type": ["string", "integer", "boolean", "null"]}


def find_shape(tpl):
    """First shape where the call renders and the argument is visible."""
    errors = {}
    schema = {"type": "string"}
    for shape in SHAPES:
        a, ea = render_history(tpl, "cobalt", shape, schema)
        if ea:
            errors[json.dumps(shape, sort_keys=True)] = ea
            continue
        b, eb = render_history(tpl, "cobalt7", shape, schema)
        if eb:
            errors[json.dumps(shape, sort_keys=True)] = eb
            continue
        if a != b and "cobalt" in a:
            return shape, errors
        errors[json.dumps(shape, sort_keys=True)] = "argument not visible in prompt"
    return None, errors


def argument_tests(tpl, shape):
    out = {"types": {}, "types_anyof": {}, "space": {}, "falsy": {}}
    for name, (value, spellings, jtype) in TYPE_PAIRS.items():
        for key, schema in (("types", {"type": ["string", jtype]}),
                            ("types_anyof", {"anyOf": [{"type": "string"}, {"type": jtype}]})):
            base, err = render_history(tpl, value, shape, schema)
            if err:
                out[key][name] = {"error": err}
                continue
            # the value itself must be visible: a different non-string value of the
            # same kind must change the prompt, else the template drops it
            hit = None
            for s in spellings:
                other, e2 = render_history(tpl, s, shape, schema)
                if e2 is None and other == base:
                    hit = s
                    break
            out[key][name] = {"collides_with": hit}
    for name, (a, b) in SPACE_PAIRS.items():
        ra, ea = render_history(tpl, a, shape, {"type": "string"})
        rb, eb = render_history(tpl, b, shape, {"type": "string"})
        out["space"][name] = {"error": ea or eb} if (ea or eb) else {"same": ra == rb}
    for name, (a, b) in FALSY_PAIRS.items():
        ra, ea = render_history(tpl, a, shape, ANY_SCHEMA)
        rb, eb = render_history(tpl, b, shape, ANY_SCHEMA)
        out["falsy"][name] = {"error": ea or eb} if (ea or eb) else {"same": ra == rb}
    return out


# ------------------------------------------------------------------- schema

S = "zqsentinel7"  # a string no template contains


def tool_with(props, required=("p",), extra_params=None, fn_desc="Look something up."):
    params = {"type": "object", "properties": props, "required": list(required)}
    if extra_params:
        params.update(extra_params)
    return [{"type": "function",
             "function": {"name": "lookup", "description": fn_desc, "parameters": params}}]


P = {"type": "string", "description": "The query."}

# name -> tools list; visible when the sentinel S appears in the prompt
SENTINEL_TESTS = {
    "function_description": tool_with({"p": P}, fn_desc=f"Look something up {S}."),
    "param_description": tool_with({"p": {"type": "string", "description": f"The {S} query."}}),
    "enum": tool_with({"p": dict(P, enum=[S, "other"])}),
    "default": tool_with({"p": dict(P, default=S)}),
    "examples": tool_with({"p": dict(P, examples=[S])}),
    "title": tool_with({"p": dict(P, title=S)}),
    "format": tool_with({"p": dict(P, format=S)}),
    "pattern": tool_with({"p": dict(P, pattern=f"^{S}$")}),
    "const": tool_with({"p": dict(P, const=S)}),
    "nested_property_name": tool_with(
        {"p": P, "o": {"type": "object", "description": "Options.",
                       "properties": {S: {"type": "string", "description": "Inner."}}}}),
    "nested_description": tool_with(
        {"p": P, "o": {"type": "object", "description": "Options.",
                       "properties": {"inner": {"type": "string", "description": f"Inner {S}."}}}}),
    "array_items_description": tool_with(
        {"p": P, "a": {"type": "array", "description": "A list.",
                       "items": {"type": "string", "description": f"Item {S}."}}}),
    "array_items_enum": tool_with(
        {"p": P, "a": {"type": "array", "description": "A list.",
                       "items": {"type": "string", "enum": [S, "other"]}}}),
    "anyof_branch_description": tool_with(
        {"p": P, "u": {"anyOf": [{"type": "string", "description": f"Branch {S}."}, {"type": "null"}]}}),
    "defs_ref_description": tool_with(
        {"p": P, "t": {"$ref": "#/$defs/Thing"}},
        extra_params={"$defs": {"Thing": {"type": "object", "properties": {
            "inner": {"type": "string", "description": f"Inner {S}."}}}}}),
    "minimum": tool_with({"p": P, "n": {"type": "integer", "description": "A number.", "minimum": 791979}}),
    "max_length": tool_with({"p": dict(P, maxLength=790797)}),
    # how Pydantic / FastMCP declare an Enum parameter: values live in $defs
    "ref_enum_values": tool_with(
        {"p": P, "mode": {"$ref": "#/$defs/Mode", "description": "The mode."}},
        extra_params={"$defs": {"Mode": {"type": "string", "enum": [S, "other"], "title": "Mode"}}}),
}
NUMERIC_SENTINELS = {"minimum": "791979", "max_length": "790797"}

# name -> (tools_a, tools_b); visible when the two prompts differ
DIFF_TESTS = {
    "required": (tool_with({"p": P}, required=("p",)), tool_with({"p": P}, required=())),
    "type": (tool_with({"p": {"type": "string", "description": "The query."}}),
             tool_with({"p": {"type": "integer", "description": "The query."}})),
    "nullable_union": (tool_with({"p": {"type": "string", "description": "The query."}}),
                       tool_with({"p": {"type": ["string", "null"], "description": "The query."}})),
    "additional_properties": (tool_with({"p": P}, extra_params={"additionalProperties": False}),
                              tool_with({"p": P}, extra_params={"additionalProperties": True})),
    # how Pydantic / FastMCP declare Optional[int] vs Optional[str]
    "pydantic_optional_type": (
        tool_with({"p": P, "limit": {"anyOf": [{"type": "integer"}, {"type": "null"}], "default": None,
                                     "description": "Max results.", "title": "Limit"}}),
        tool_with({"p": P, "limit": {"anyOf": [{"type": "string"}, {"type": "null"}], "default": None,
                                     "description": "Max results.", "title": "Limit"}})),
    "array_items_type": (
        tool_with({"p": P, "a": {"type": "array", "description": "A list.", "items": {"type": "string"}}}),
        tool_with({"p": P, "a": {"type": "array", "description": "A list.", "items": {"type": "integer"}}})),
    "nested_property_type": (
        tool_with({"p": P, "o": {"type": "object", "description": "Options.",
                                 "properties": {"inner": {"type": "string"}}}}),
        tool_with({"p": P, "o": {"type": "object", "description": "Options.",
                                 "properties": {"inner": {"type": "integer"}}}})),
}

USER = [{"role": "user", "content": "Hello."}]
SYS_USER = [{"role": "system", "content": "You are helpful."}, {"role": "user", "content": "Hello."}]


def schema_tests(tpl):
    """Returns (messages_kind, results) or (None, reason)."""
    for kind, msgs in (("user", USER), ("system+user", SYS_USER)):
        out, err = render(tpl, msgs, tools=SENTINEL_TESTS["function_description"])
        if err is None and S in out:
            break
    else:
        return None, (err or "function description not in prompt")
    res = {}
    for name, tools in SENTINEL_TESTS.items():
        out, err = render(tpl, msgs, tools=tools)
        if err:
            res[name] = {"error": err}
        else:
            res[name] = {"visible": NUMERIC_SENTINELS.get(name, S) in out}
    for name, (ta, tb) in DIFF_TESTS.items():
        a, ea = render(tpl, msgs, tools=ta)
        b, eb = render(tpl, msgs, tools=tb)
        res[name] = {"error": ea or eb} if (ea or eb) else {"visible": a != b}
    return kind, res


# --------------------------------------------------------------------- main

def main():
    tdir, index_path, out_path = sys.argv[1:4]
    index = json.load(open(index_path))
    done = set()
    try:
        for line in open(out_path):
            done.add(json.loads(line)["name"])
    except FileNotFoundError:
        pass
    t0 = time.time()
    with open(out_path, "a") as f:
        for n, entry in enumerate(index):
            name = entry["name"]
            if name in done:
                continue
            rec = {"name": name, "repo": entry.get("repo"), "origin": entry.get("origin"),
                   "downloads": entry.get("downloads"), "repos": 1 + len(entry.get("aliases") or []),
                   "sha256": entry.get("sha256")}
            try:
                src = open(f"{tdir}/{name}.jinja", encoding="utf-8").read()
            except Exception as e:
                rec["load_error"] = str(e)[:200]
                f.write(json.dumps(rec) + "\n")
                continue
            rec["mentions_tool_calls"] = "tool_calls" in src
            rec["mentions_tools"] = "tools" in src
            try:
                signal.setitimer(signal.ITIMER_REAL, 20)
                tpl = _compile_jinja_template(src)
                signal.setitimer(signal.ITIMER_REAL, 0)
            except BaseException as e:
                signal.setitimer(signal.ITIMER_REAL, 0)
                rec["compile_error"] = f"{type(e).__name__}: {str(e)[:200]}"
                f.write(json.dumps(rec) + "\n")
                continue
            shape, shape_errors = find_shape(tpl)
            rec["history_shape"] = shape
            if shape is None:
                rec["history_errors"] = shape_errors
            else:
                rec["arguments"] = argument_tests(tpl, shape)
            kind, res = schema_tests(tpl)
            rec["schema_messages"] = kind
            if kind is None:
                rec["schema_error"] = res
            else:
                rec["schema"] = res
            f.write(json.dumps(rec) + "\n")
            f.flush()
            if n % 50 == 0:
                print(f"{n}/{len(index)} {time.time()-t0:.0f}s", flush=True)
    print("done", time.time() - t0)


if __name__ == "__main__":
    main()
