"""Independent recompute. Usage: python -I verify.py ROOT  (writes ROOT/verify/results.jsonl)"""
import sys, json, copy, signal, datetime, hashlib, os
import jinja2, jinja2.ext, jinja2.nodes
from jinja2.sandbox import ImmutableSandboxedEnvironment

class Timeout(BaseException): pass
class TemplateRaise(Exception): pass
def _alarm(*a): raise Timeout()
signal.signal(signal.SIGALRM, _alarm)

class Gen(jinja2.ext.Extension):
    tags = {"generation"}
    def parse(self, parser):
        ln = next(parser.stream).lineno
        body = parser.parse_statements(["name:endgeneration"], drop_needle=True)
        # CallBlock gives the body its own scope, as transformers' tracker does
        return jinja2.nodes.CallBlock(self.call_method("_g"), [], [], body).set_lineno(ln)
    def _g(self, caller): return caller()

def tojson(x, ensure_ascii=False, indent=None, separators=None, sort_keys=False):
    return json.dumps(x, ensure_ascii=ensure_ascii, indent=indent, separators=separators, sort_keys=sort_keys)
def raise_exception(m): raise TemplateRaise(str(m))
FIXED = datetime.datetime(2026, 12, 31, 12, 0, 0)

ENV = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True, extensions=[Gen, jinja2.ext.loopcontrols])
ENV.filters["tojson"] = tojson
ENV.globals["raise_exception"] = raise_exception
ENV.globals["strftime_now"] = lambda f: FIXED.strftime(f)

ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
SPEC = json.load(open(f"{ROOT}/spec/tests.json"))
A, S, TOK = SPEC["arguments"], SPEC["schema"], SPEC["special_tokens"]

def render(t, messages, tools, agp, **extra):
    """returns (text, None) or (None, err)"""
    kw = copy.deepcopy(dict(messages=messages, tools=tools, add_generation_prompt=agp, **TOK, **extra))
    signal.setitimer(signal.ITIMER_REAL, 4)
    try: return t.render(**kw), None
    except Timeout: return None, "Timeout"
    except Exception as e: return None, f"{type(e).__name__}: {e}"[:160]
    finally: signal.setitimer(signal.ITIMER_REAL, 0)

def arg_tools(ps):
    return [{"type": "function", "function": {"name": "save_row", "description": "Save a row.", "parameters": {
        "type": "object", "properties": {"f01": {**ps, "description": "The field."}}, "required": ["f01"]}}}]

def history(shape, value, as_string=False):
    args = {"f01": value}
    if as_string: args = json.dumps(args)
    m = {"role": "assistant"}
    if shape["content"] != "absent": m["content"] = "" if shape["content"] == "empty" else None
    m["tool_calls"] = [{"id": shape["id"], "type": "function", "function": {"name": "save_row", "arguments": args}}]
    out = [A["user_message"], m]
    if shape["result"]: out.append({**A["tool_result"], "tool_call_id": shape["id"]})
    return out

def rh(t, shape, value, ps, s=False):
    return render(t, history(shape, value, s), arg_tools(ps), shape["result"])

def pick_shape(t, s=False):
    for sh in A["shapes_in_order"]:
        a, _ = rh(t, sh, "cobalt", {"type": "string"}, s)
        if a is None or "cobalt" not in a: continue
        b, _ = rh(t, sh, "cobalt7", {"type": "string"}, s)
        if b is not None and a != b: return sh

STYLES = {"types": lambda j: {"type": ["string", j]},
          "types_anyof": lambda j: {"anyOf": [{"type": "string"}, {"type": j}]}}

def do_args(t, s=False):
    sh = pick_shape(t, s)
    if sh is None: return None, {}
    out = {}
    for st, mk in STYLES.items():
        out[st] = {}
        for pair, p in A["type_pairs"].items():
            ps = mk(p["json_type"])
            v, err = rh(t, sh, p["value"], ps, s)
            if err: out[st][pair] = {"error": err}; continue
            cell = {"collides_with": None}
            for sp in p["string_spellings"]:
                w, e2 = rh(t, sh, sp, ps, s)
                if e2: cell.setdefault("spelling_error", e2)
                elif w == v: cell["collides_with"] = sp; break
            out[st][pair] = cell
    return sh, out

def do_schema(t, **extra):
    fd = S["sentinel_tests"]["function_description"]
    for msgs in (S["messages"], S["fallback_messages"]):
        r, e = render(t, msgs, fd, True, **extra)
        if r is not None and SPEC["sentinel"] in r: break
    else: return None
    out = {}
    for k, tools in S["sentinel_tests"].items():
        needle = {"minimum": "791979", "max_length": "790797"}.get(k, SPEC["sentinel"])
        r, e = render(t, msgs, tools, True, **extra)
        out[k] = {"error": e} if e else {"visible": needle in r}
    for k, d in S["diff_tests"].items():
        a, e1 = render(t, msgs, d["a"], True, **extra); b, e2 = render(t, msgs, d["b"], True, **extra)
        out[k] = {"error": e1 or e2} if (e1 or e2) else {"visible": a != b}
    out["_fallback"] = msgs is S["fallback_messages"]
    return out

def load():
    idx = json.load(open(f"{ROOT}/_web/ChatLint/chatlint/_index.json"))
    for r in idx: yield r["name"], f"{ROOT}/_web/ChatLint/chatlint/templates/{r['name']}.jinja", r
    for f in sorted(os.listdir(f"{ROOT}/_web/live")): yield "live/" + f[:-6], f"{ROOT}/_web/live/{f}", {}

def compile_(path):
    src = open(path, encoding="utf-8", newline="").read()
    return src, ENV.from_string(src)

if __name__ == "__main__":
    with open(f"{ROOT}/verify/results.jsonl", "w") as fo:
        for name, path, r in load():
            row = {"name": name, "downloads": r.get("downloads"), "repo": r.get("repo")}
            try: src, t = compile_(path)
            except Exception as e: row["compile_error"] = f"{type(e).__name__}: {e}"[:200]
            else:
                row["sha_ok"] = r.get("sha256") in (None, hashlib.sha256(src.encode()).hexdigest())
                row["history_shape"], row["arguments"] = do_args(t)
                sc = do_schema(t)
                if sc is not None: row["schema"] = sc
                # sensitivity: arguments as JSON string; documents=None as transformers passes
                sh, a = do_args(t, True); row["args_as_string"] = {"history_shape": sh, "arguments": a}
                sd = do_schema(t, documents=None); row["documents_none_changes_schema"] = sd != sc
            fo.write(json.dumps(row, ensure_ascii=False) + "\n"); fo.flush()
