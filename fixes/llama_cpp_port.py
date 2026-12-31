"""Not llama.cpp. A Python port, function by function, of the parts of its template engine (common/jinja: lexer, parser,
runtime, value, caps; master of 31 Dec 2026) that the gpt-oss and Gemma 4 chat templates reach. It exists because the
templates here were not run in llama.cpp itself. Whatever is not ported raises NotPorted, so a gap cannot hide a difference.

OLD = True gives a namespace the methods of a dict, as llama.cpp did from commit f55b033ae6 (17 Jan 2026) to commit
99fb997184c5 (21 Oct 2026): there `ns.values` is the method, not the attribute of that name.

Ported from llama.cpp, MIT License, Copyright (c) 2023-2026 The ggml authors; the licence text is in llama_cpp_port.LICENSE.
llama_cpp_check.py uses this file to compare a template with Python Jinja.
"""
import datetime

OLD = False
MAXP = [0]
MAXM = [0]


class JErr(Exception):
    pass


class NotPorted(Exception):
    pass


class RaisedByTemplate(JErr):
    pass


# ---------------------------------------------------------------- lexer.cpp
TABLE = [("{%-", "os"), ("-%}", "cs"), ("{{-", "oe"), ("-}}", "ce"), ("{%", "os"), ("%}", "cs"), ("{{", "oe"), ("}}", "ce"),
         ("(", "("), (")", ")"), ("{", "{"), ("}", "}"), ("[", "["), ("]", "]"), (",", ","), (".", "."), (":", ":"), ("|", "|"),
         ("<=", "cmp"), (">=", "cmp"), ("==", "cmp"), ("!=", "cmp"), ("<", "cmp"), (">", "cmp"),
         ("+", "add"), ("-", "add"), ("~", "add"), ("**", "pow"), ("*", "mul"), ("//", "mul"), ("/", "mul"), ("%", "mul"), ("=", "=")]
ESC = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v", "\\": "\\", "'": "'", '"': '"'}
WS = " \t\n\v\f\r"


def is_word(c):
    return (c.isascii() and c.isalnum()) or c == "_"


def tokenize(source):
    toks = []
    if not source:
        return toks, source
    src = source.replace("\r\n", "\n").replace("\r", "\n")
    if source[-1] == "\n":
        src = src[:-1]
    n = len(src)
    pos = 0
    depth = 0

    def at(i):
        return src[i] if i < n else "\0"

    def nxt(chars, k=1):
        return pos + k < n and src[pos + k] in chars

    def consume(pred):
        nonlocal pos
        out = []
        while pred(at(pos)):
            if at(pos) == "\\":
                pos += 1
                if pos >= n:
                    raise JErr("lexer: end of input after escape")
                e = src[pos]
                pos += 1
                if e == "x":
                    out.append(chr(int(src[pos:pos + 2], 16)))
                    pos += 2
                    continue
                if e not in ESC:
                    raise JErr("lexer: unknown escape character \\" + e)
                out.append(ESC[e])
                continue
            out.append(at(pos))
            pos += 1
            if pos > n:
                raise JErr("lexer: unexpected end of input")
        return "".join(out)

    while pos < n:
        start_pos = pos
        last = toks[-1][0] if toks else "cs"
        if last in ("cs", "ce", "comment"):
            rm_nl = is_r = False
            if pos > 3:
                c0, c1, c2 = src[pos - 3], src[pos - 2], src[pos - 1]
                is_r = c0 == "-" and c1 in "%}#" and c2 == "}"
                rm_nl = c1 in "#%-" and c2 == "}"
            start = end = pos
            while pos < n and not (src[pos] == "{" and nxt("%{#")):
                pos += 1
                end = pos
            if at(pos) == "{" and nxt("%#-"):
                cur = end
                while cur > start:
                    c = src[cur - 1]
                    if cur == 1:
                        end = 0
                        break
                    if c == "\n":
                        end = cur
                        break
                    if c not in WS:
                        break
                    cur -= 1
            text = src[start:end]
            if rm_nl and text[:1] == "\n":
                text = text[1:]
            if is_r:
                text = text.lstrip(" \t\r\n")
            if at(pos) == "{" and nxt("{%#") and nxt("-", 2):
                text = text.rstrip(" \t\r\n")
            if text:
                toks.append(("text", text, start_pos))
                continue
        if at(pos) == "{" and nxt("#"):
            start_pos = pos
            pos += 2
            b = pos
            while not (at(pos) == "#" and nxt("}")):
                if pos + 2 >= n:
                    raise JErr("lexer: missing end of comment tag")
                pos += 1
            toks.append(("comment", src[b:pos], start_pos))
            pos += 2
            continue
        if at(pos) == "-" and last in ("oe", "os"):
            pos += 1
            if pos >= n:
                break
        consume(lambda c: c in WS)
        if pos >= n:
            break
        ch = src[pos]
        matched = False
        for seq, typ in TABLE:
            if seq == "}}" and depth > 0:
                continue
            if src.startswith(seq, pos):
                toks.append((typ, seq, pos))
                if typ == "oe":
                    depth = 0
                elif typ == "{":
                    depth += 1
                elif typ == "}":
                    depth -= 1
                pos += len(seq)
                matched = True
                break
        if matched:
            continue
        if ch in "'\"":
            start_pos = pos
            pos += 1
            s = consume(lambda c: c != ch)
            toks.append(("str", s, start_pos))
            pos += 1
            continue
        if ch.isascii() and ch.isdigit():
            start_pos = pos
            num = consume(lambda c: c.isascii() and c.isdigit())
            if last != "." and at(pos) == "." and pos + 1 < n and src[pos + 1].isdigit():
                pos += 1
                num += "." + consume(lambda c: c.isascii() and c.isdigit())
            toks.append(("num", num, start_pos))
            continue
        if is_word(ch):
            start_pos = pos
            toks.append(("id", consume(is_word), start_pos))
            continue
        raise JErr(f"lexer: unexpected character {ch!r} at {pos}")
    return toks, src


# ---------------------------------------------------------------- parser.cpp
class Parser:
    def __init__(self, toks):
        self.t = toks
        self.i = 0
        self.depth = 0

    def peek(self, o=0):
        return self.t[self.i + o] if self.i + o < len(self.t) else ("eof", "", 0)

    def next(self):
        if self.i >= len(self.t):
            raise JErr("parser: unexpected EOF")
        self.i += 1
        return self.t[self.i - 1]

    def is_(self, typ):
        return self.peek()[0] == typ

    def expect(self, typ):
        t = self.peek()
        if t[0] != typ:
            raise JErr(f"parser: expected {typ}, got {t}")
        self.i += 1
        return t

    def isid(self, name):
        t = self.peek()
        return t[0] == "id" and t[1] == name

    def expect_id(self, name):
        if not self.isid(name):
            raise JErr(f"parser: expected {name}, got {self.peek()}")
        self.i += 1

    def isstmt(self, names):
        return self.peek()[0] == "os" and self.peek(1)[0] == "id" and self.peek(1)[1] in names

    def guard(self, fn, *a):
        self.depth += 1
        MAXP[0] = max(MAXP[0], self.depth)
        try:
            return fn(*a)
        finally:
            self.depth -= 1

    def parse(self):
        body = []
        while self.i < len(self.t):
            body.append(self.any())
        return body

    def any(self):
        return self.guard(self._any)

    def _any(self):
        k = self.peek()[0]
        if k == "comment":
            self.next()
            return ("comment",)
        if k == "text":
            return ("lit", "str", self.next()[1])
        if k == "os":
            return self.statement()
        if k == "oe":
            self.expect("oe")
            r = self.seq()
            self.expect("ce")
            return r
        raise JErr(f"parser: unexpected token {self.peek()}")

    def end(self, name):
        self.expect("os")
        self.expect_id(name)
        self.expect("cs")

    def block(self, *stops):
        b = []
        while not self.isstmt(stops):
            b.append(self.any())
        return b

    def statement(self):
        self.expect("os")
        if self.peek()[0] != "id":
            raise JErr("parser: unknown statement")
        name = self.next()[1]
        if name == "set":
            left = self.seq()
            if self.is_("="):
                self.i += 1
                v = self.seq()
                self.expect("cs")
                return ("set", left, v, None)
            self.expect("cs")
            b = self.block("endset")
            self.end("endset")
            return ("set", left, None, b)
        if name == "if":
            r = self.if_()
            self.end("endif")
            return r
        if name == "macro":
            nm = self.primary()
            args = self.args()
            self.expect("cs")
            b = self.block("endmacro")
            self.end("endmacro")
            return ("macro", nm[1], args, b)
        if name == "for":
            var = self.seq(True)
            if not self.isid("in"):
                raise JErr("parser: expected 'in'")
            self.i += 1
            it = self.expr()
            self.expect("cs")
            b = self.block("endfor", "else")
            alt = []
            if self.isstmt(("else",)):
                self.i += 2
                self.expect("cs")
                alt = self.block("endfor")
            self.end("endfor")
            return ("for", var, it, b, alt)
        raise NotPorted("statement " + name)

    def if_(self):
        test = self.expr()
        self.expect("cs")
        body = self.block("elif", "else", "endif")
        alt = []
        if self.isstmt(("elif",)):
            self.i += 2
            alt = [self.guard(self.if_)]
        elif self.isstmt(("else",)):
            self.i += 2
            self.expect("cs")
            alt = self.block("endif")
        return ("if", test, body, alt)

    def seq(self, primary=False, paren=False):
        ex = []
        tup = False
        while True:
            if ex:
                self.expect(",")
            if self.peek()[0] in ("ce", "cs", ")"):
                break
            ex.append(self.primary() if primary else self.expr())
            if self.is_(","):
                tup = True
            else:
                break
        if not tup:
            if ex:
                return ex[0]
            if not paren:
                raise JErr("parser: expected expression")
        return ("tuple", ex)

    def expr(self):
        return self.guard(self._expr)

    def _expr(self):
        a = self.or_()
        if self.isid("if"):
            self.i += 1
            test = self.or_()
            if self.isid("else"):
                self.i += 1
                return ("tern", test, a, self.expr())
            return ("select", a, test)
        return a

    def or_(self):
        l = self.and_()
        while self.isid("or"):
            self.i += 1
            l = ("or", l, self.and_())
        return l

    def and_(self):
        l = self.neg()
        while self.isid("and"):
            self.i += 1
            l = ("and", l, self.neg())
        return l

    def neg(self):
        if self.isid("not"):
            return self.guard(self._neg)
        return self.cmp()

    def _neg(self):
        self.i += 1
        return ("not", self.neg())

    def cmp(self):
        operands = [self.addi()]
        ops = []
        while True:
            if self.isid("not") and self.peek(1)[0] == "id" and self.peek(1)[1] == "in":
                self.i += 2
                ops.append("not in")
            elif self.isid("in"):
                self.i += 1
                ops.append("in")
            elif self.is_("cmp"):
                ops.append(self.next()[1])
            else:
                break
            operands.append(self.addi())
        if not ops:
            return operands[0]
        if len(ops) == 1:
            return ("bin", ops[0], operands[0], operands[1])
        return ("chain", operands, ops)

    def addi(self):
        l = self.mul()
        while self.is_("add"):
            op = self.next()[1]
            l = ("bin", op, l, self.mul())
        return l

    def mul(self):
        l = self.test()
        while self.is_("mul"):
            op = self.next()[1]
            l = ("bin", op, l, self.test())
        return l

    def test(self):
        o = self.filt()
        while self.isid("is"):
            self.i += 1
            neg = False
            if self.isid("not"):
                self.i += 1
                neg = True
            t = self.primary()
            if self.is_("("):
                t = self.callx(t)
            elif self.peek()[0] in ("num", "str", "{", "[") or (self.is_("id") and self.peek()[1] not in ("and", "or", "else")):
                t = ("call", t, [self.unary()])
            o = ("is", o, neg, t)
        return o

    def filt(self):
        o = self.unary()
        while self.is_("|"):
            self.i += 1
            f = self.primary()
            if self.is_("("):
                f = self.callx(f)
            o = ("filter", o, f)
        return o

    def unary(self):
        if self.is_("add") and self.peek()[1] != "~":
            return self.guard(self._unary)
        m = self.member(self.primary())
        return self.callx(m) if self.is_("(") else m

    def _unary(self):
        op = self.next()[1]
        return ("sign", op, self.unary())

    def callx(self, callee):
        m = self.member(("call", callee, self.args()))
        if not self.is_("("):
            return m
        return self.guard(self.callx, m)

    def args(self):
        self.expect("(")
        out = []
        while not self.is_(")"):
            if self.is_("pow") or (self.is_("mul") and self.peek()[1] == "*"):
                raise NotPorted("spread")
            a = self.expr()
            if self.is_("="):
                self.i += 1
                a = ("kw", a, self.expr())
            out.append(a)
            if self.is_(","):
                self.i += 1
        self.expect(")")
        return out

    def member(self, o):
        while self.peek()[0] in (".", "["):
            comp = self.next()[0] == "["
            if comp:
                p = self.index()
                self.expect("]")
            else:
                p = self.primary()
            o = ("mem", o, p, comp)
        return o

    def index(self):
        sl = []
        isl = False
        while not self.is_("]"):
            if self.is_(":"):
                sl.append(None)
                self.i += 1
                isl = True
            else:
                sl.append(self.expr())
                if self.is_(":"):
                    self.i += 1
                    isl = True
        if isl:
            return ("slice", sl + [None] * (3 - len(sl)))
        if not sl:
            raise NotPorted("a[]")
        return sl[0]

    def primary(self):
        t = self.next()
        k = t[0]
        if k == "num":
            return ("lit", "float", float(t[1])) if "." in t[1] else ("lit", "int", int(t[1]))
        if k == "str":
            v = t[1]
            while self.is_("str"):
                v += self.next()[1]
            return ("lit", "str", v)
        if k == "id":
            return ("id", t[1])
        if k == "(":
            e = self.seq(False, True)
            self.expect(")")
            return e
        if k == "[":
            vals = []
            while not self.is_("]"):
                vals.append(self.expr())
                if self.is_(","):
                    self.i += 1
            self.i += 1
            return ("arr", vals)
        if k == "{":
            ps = []
            while not self.is_("}"):
                key = self.expr()
                self.expect(":")
                ps.append((key, self.expr()))
                if self.is_(","):
                    self.i += 1
            self.i += 1
            return ("obj", ps)
        raise JErr(f"parser: unexpected token {t}")


# ---------------------------------------------------------------- value.h / value.cpp
class V:
    __slots__ = ("k", "v", "used", "ops", "tup", "bi", "name", "arg0")

    def __init__(self, k, v=None, tup=False, bi=True, name="", arg0=None):
        self.k, self.v, self.tup, self.bi, self.name, self.arg0 = k, v, tup, bi, name, arg0
        self.used = False
        self.ops = set()


def S(s):
    return V("str", s)


def I(i):
    return V("int", i)


def B(b):
    return V("bool", bool(b))


def A(l):
    return V("arr", l)


def T(l):
    return V("arr", l, tup=True)


def U(h=""):
    return V("undef", h)


def N():
    return V("none")


def num(v):
    return v.k in ("int", "float", "bool")


def hashable(v):
    if v.k in ("undef", "func"):
        return False
    if v.k == "arr":
        return all(immutable(x) and hashable(x) for x in v.v)
    if v.k == "obj":
        return all(immutable(x) and hashable(x) for _, x in v.v.values())
    return True


def immutable(v):
    return not (v.k == "obj" or (v.k == "arr" and not v.tup))


def hkey(k):
    if not immutable(k) or not hashable(k):
        raise JErr("Object key of unhashable type: " + k.k)
    if num(k):
        return ("n", k.v)
    if k.k == "str":
        return ("s", k.v)
    if k.k == "none":
        return ("none",)
    raise NotPorted("key of kind " + k.k)


def O(pairs=(), bi=True):
    o = V("obj", {}, bi=bi)
    for k, v in pairs:
        put(o, S(k) if isinstance(k, str) else k, v)
    return o


def put(o, k, v):
    h = hkey(k)
    if h in o.v:
        o.v[h] = (o.v[h][0], v)
    else:
        o.v[h] = (k, v)


def eq(a, b):
    if num(a):
        return num(b) and a.v == b.v
    if a.k == "str":
        return b.k == "str" and a.v == b.v
    if a.k == "arr":
        return b.k == "arr" and a.tup == b.tup and hashable(a) and hashable(b) and len(a.v) == len(b.v) and all(eq(x, y) for x, y in zip(a.v, b.v))
    if a.k == "obj":
        x, y = list(a.v.values()), list(b.v.values()) if b.k == "obj" else []
        return b.k == "obj" and hashable(a) and hashable(b) and len(x) == len(y) and all(eq(p[0], q[0]) and eq(p[1], q[1]) for p, q in zip(x, y))
    if a.k in ("none", "undef"):
        return a.k == b.k
    if a.k == "func":  # value_func_t::equivalent: another kind is never equal
        if b.k != "func":
            return False
    raise NotPorted("== on " + a.k)


def truthy(v):
    k = v.k
    if k in ("undef", "none"):
        return False
    if k == "func":
        return True
    if k in ("str", "arr", "obj"):
        return len(v.v) > 0
    if k in ("int", "float", "bool"):
        return v.v != 0
    raise JErr("KwArg is not a bool value")


def fjson(x):
    if x != x:
        return "NaN"
    if x in (float("inf"), float("-inf")):
        return "Infinity" if x > 0 else "-Infinity"
    return repr(x)


def as_str(v):
    k = v.k
    if k == "str":
        return v.v
    if k == "int":
        return str(v.v)
    if k == "float":
        return repr(v.v)
    if k == "bool":
        return "True" if v.v else "False"
    if k == "none":
        return "None"
    if k == "arr":
        inner = ", ".join(srepr(x) for x in v.v)
        return ("(" + inner + ("," if len(v.v) == 1 else "") + ")") if v.tup else "[" + inner + "]"
    if k == "obj":
        return "{" + ", ".join(srepr(a) + ": " + srepr(b) for a, b in v.v.values()) + "}"
    raise JErr(k + " is not a string value")


def srepr(v):
    if v.k == "str":
        return to_json(v) if "'" in v.v else "'" + v.v + "'"
    if v.k == "undef":
        return "Undefined"
    if v.k == "func":
        return "Function"
    return as_str(v)


JESC = {'"': '\\"', "\\": "\\\\", "\b": "\\b", "\f": "\\f", "\n": "\\n", "\r": "\\r", "\t": "\\t"}


def to_json(v):
    k = v.k
    if k in ("none", "undef"):
        return "null"
    if k == "bool":
        return "true" if v.v else "false"
    if k == "int":
        return str(v.v)
    if k == "float":
        return fjson(v.v)
    if k == "str":
        return '"' + "".join(JESC.get(c) or ("\\u%04x" % ord(c) if ord(c) < 0x20 else c) for c in v.v) + '"'
    if k == "arr":
        return "[" + ", ".join(to_json(x) for x in v.v) + "]"
    if k == "obj":
        return "{" + ", ".join(to_json(S(fjson(a.v) if a.k == "float" else as_str(a))) + ": " + to_json(b) for a, b in v.v.values()) + "}"
    return "null"


def mark_used(v, deep=False):
    v.used = True
    if deep and v.k == "arr":
        for x in v.v:
            mark_used(x, True)
    elif deep and v.k == "obj":
        for a, b in v.v.values():
            mark_used(a, True)
            mark_used(b, True)


class FA:
    def __init__(self, ctx, args=None):
        self.ctx = ctx
        self.args = args if args is not None else []
        self.fn = ""

    def kw(self, key, d):
        for a in self.args:
            if a.k == "kw" and a.name == key:
                return a.v
        return d

    def kwpos(self, key, pos, d=None):
        if d is None:
            v = self.kw(key, U())
            if v.k == "undef" and pos < len(self.args) and self.args[pos].k != "kw":
                return self.args[pos]
            return v
        for a in self.args:
            if a.k == "kw" and a.name == key:
                return a.v
        if pos < len(self.args) and self.args[pos].k != "kw":
            return self.args[pos]
        return d

    def pos(self, i, d=None):
        if len(self.args) > i:
            return self.args[i]
        if d is None:
            raise JErr(f"Function '{self.fn}' expected at least {i + 1} arguments, got {len(self.args)}")
        return d

    def count(self, lo, hi=999):
        if not lo <= len(self.args) <= hi:
            raise JErr(f"Function '{self.fn}' expected between {lo} and {hi} arguments, got {len(self.args)}")

    def vals(self, *kinds):
        self.count(len(kinds))
        for i, k in enumerate(kinds):
            if self.args[i].k != k:
                raise JErr(f"Function '{self.fn}' expected value of type {k}, got {self.args[i].k}")

    def kwargs_only(self, *names):
        for a in self.args:
            if a.k == "kw" and a.name not in names:
                raise JErr(f"Function '{self.fn}' got an unexpected keyword argument '{a.name}'")


def np(name):
    def f(a):
        raise NotPorted(name)
    return f


def f_default(a):
    a.count(1, 3)
    v, d, c = a.pos(0), a.kwpos("default_value", 1, S("")), a.kwpos("boolean", 2)
    no = (not truthy(v)) if truthy(c) else v.k in ("undef", "none")
    return d if no else v


def f_strdefault(a):
    v = a.pos(0)
    d = S("")
    if len(a.args) > 1 and a.pos(1).k != "undef":
        d = a.pos(1)
    c = a.kwpos("boolean", 2)
    return d if truthy(c) and not truthy(v) else v


def f_tojson(a):
    a.count(1, 5)
    if len(a.args) > 1:
        raise NotPorted("tojson with arguments")
    if a.ctx.stats:
        mark_used(a.pos(0), True)
    return S(to_json(a.pos(0)))


def up(s):
    return "".join(chr(ord(c) - 32) if "a" <= c <= "z" else c for c in s)


def low(s):
    return "".join(chr(ord(c) + 32) if "A" <= c <= "Z" else c for c in s)


def f_upper(a):
    a.kwargs_only()
    a.count(1, 1)
    a.vals("str")
    return S(up(a.pos(0).v))


def f_strip(a):
    a.count(1, 2)
    if len(a.args) > 1:
        raise NotPorted("strip(chars)")
    return S(a.pos(0).v.strip(WS))


def f_split(a):
    a.count(1, 3)
    s = a.pos(0).v
    d = as_str(a.pos(1)) if len(a.args) > 1 else " "
    if d == "":
        raise JErr("empty separator")
    if len(a.args) > 2:
        raise NotPorted("split maxsplit")
    return A([S(x) for x in s.split(d)])


def f_replace(a):
    a.vals("str", "str", "str")
    if len(a.args) > 3 or a.pos(1).v == "":
        raise NotPorted("replace")
    return S(a.pos(0).v.replace(a.pos(1).v, a.pos(2).v))


def slice_(seq, a):
    a.kwargs_only()
    a.count(2, 4)

    def b(v):
        if v.k == "none":
            return None
        if v.k not in ("int", "bool"):
            raise JErr("slice indices must be integers or None")
        return int(v.v)
    if len(a.args) != 4:
        raise NotPorted("slice form")
    return seq[slice(b(a.pos(1)), b(a.pos(2)), b(a.pos(3)))]


def f_join(a):
    a.kwargs_only("d", "attribute")
    a.count(1, 3)
    d = a.kwpos("d", 1)
    if a.kwpos("attribute", 2).k not in ("undef", "none"):
        raise NotPorted("join attribute")
    d = "" if d.k == "undef" else as_str(d)
    return S(d.join("" if x.k == "undef" else as_str(x) for x in a.pos(0).v))


def f_get(a):
    a.count(2, 3)
    if a.pos(1).k != "str":
        raise JErr("get: second argument must be a string (key)")
    r = a.pos(0).v.get(hkey(a.pos(1)))
    return r[1] if r else (a.pos(2) if len(a.args) == 3 else N())


def f_dictsort(a):
    if len(a.args) != 1:
        raise NotPorted("dictsort arguments")
    items = [T([k, v]) for k, v in a.pos(0).v.values()]

    def key(p):
        k = p.v[0]
        if k.k != "str":
            raise NotPorted("dictsort key")
        return low(k.v).encode("utf-8", "surrogatepass")
    return A(sorted(items, key=key))


def f_str_of(a):
    if a.ctx.stats:
        mark_used(a.pos(0), True)
    return S(as_str(a.pos(0)))


def empty(mk):
    return lambda a: mk()


def empty1(mk):
    def f(a):
        a.kwargs_only()
        a.count(1, 1)
        return mk()
    return f


def ps(names, **real):
    d = {n: np(n) for n in names.split()}
    d.update(real)
    return d


E, ES, EI = (lambda: A([])), (lambda: S("")), (lambda: I(0))
BI = {
    "int": ps("abs float", **{"default": f_default, "int": lambda a: I(a.pos(0).v), "safe": f_tojson, "string": f_tojson, "tojson": f_tojson}),
    "float": ps("abs int float", default=f_default, safe=f_str_of, string=f_str_of, tojson=f_tojson),
    "bool": ps("int float", default=f_default, safe=f_str_of, string=f_str_of, tojson=f_tojson),
    "str": ps("lower rstrip lstrip title capitalize isalnum rsplit format int float indent join",
              default=f_strdefault, upper=f_upper, strip=f_strip, split=f_split, replace=f_replace, tojson=f_tojson,
              length=lambda a: I(len(a.pos(0).v.encode("utf-8", "surrogatepass"))), string=lambda a: S(a.pos(0).v), safe=lambda a: a.pos(0),
              startswith=lambda a: B(a.pos(0).v.startswith(a.pos(1).v)), endswith=lambda a: B(a.pos(0).v.endswith(a.pos(1).v)),
              slice=lambda a: S(slice_(a.pos(0).v, a))),
    "arr": ps("selectattr select rejectattr reject sum map append pop sort reverse min max unique",
              default=f_default, list=lambda a: A(list(a.pos(0).v)), length=lambda a: I(len(a.pos(0).v)), join=f_join, tojson=f_tojson, string=f_str_of,
              first=lambda a: a.pos(0).v[0] if a.pos(0).v else U(), last=lambda a: a.pos(0).v[-1] if a.pos(0).v else U(),
              slice=lambda a: V("arr", slice_(a.pos(0).v, a), tup=a.pos(0).tup)),
    "obj": ps("join", get=f_get, keys=lambda a: A([k for k, _ in a.pos(0).v.values()]), list=lambda a: A([k for k, _ in a.pos(0).v.values()]),
              values=lambda a: A([v for _, v in a.pos(0).v.values()]), items=lambda a: A([T([k, v]) for k, v in a.pos(0).v.values()]),
              tojson=f_tojson, string=f_str_of, length=lambda a: I(len(a.pos(0).v)), dictsort=f_dictsort),
    "none": dict(default=f_default, tojson=f_tojson, string=lambda a: S("None"), safe=lambda a: S("None"),
                 **{n: empty(E) for n in "items map reject rejectattr select selectattr unique".split()}),
    "undef": dict(default=f_default, **{n: empty(U) for n in "first last max min".split()},
                  **{n: empty(E) for n in "items list map reject rejectattr reverse select selectattr sort unique".split()},
                  **{n: empty(ES) for n in "join replace safe string strip truncate".split()},
                  **{n: empty(EI) for n in "length sum wordcount".split()},
                  **{n: empty1(ES) for n in "capitalize lower title upper".split()}),
    "func": {},
}


def find_bi(ctx, name, v):
    if ctx.stats:
        mark_used(v)
        v.ops.add(name)
    if v.k == "kw":
        raise JErr("KwArg has no builtins")
    t = BI[v.k] if v.bi else {}
    if name in t:
        return V("func", t[name], name=name, arg0=v)
    return None


def try_bi(ctx, name, v, undef=False):
    f = find_bi(ctx, name, v)
    if f:
        return f
    if undef:
        return U(name)
    raise JErr(f"Unknown (built-in) filter '{name}' for type {v.k}")


def invoke(f, a):
    b = FA(a.ctx, ([f.arg0] if f.arg0 is not None else []) + a.args)
    b.fn = f.name
    return f.v(b)


def apply_filter(ctx, fid, v, a):
    fid = {"count": "length", "d": "default", "e": "escape", "trim": "strip"}.get(fid, fid)
    if v.k not in ("undef", "str") and fid in ("capitalize", "lower", "replace", "strip", "title", "upper", "wordcount"):
        v = S(as_str(v))
    return invoke(try_bi(ctx, fid, v), a)


def toobject(a, bi):
    o = O(bi=bi)
    for x in a.args:
        if x.k != "kw":
            raise NotPorted("namespace(positional)")
        put(o, S(x.name), x.v)
    return o


def test_in(needle, hay):
    if hay.k == "undef":
        return False
    if hay.k == "arr":
        return any(eq(needle, x) for x in hay.v)
    if hay.k == "str":
        if needle.k != "str":
            raise JErr("'in' test expects args[1] as string when args[0] is string, got " + needle.k)
        return needle.v in hay.v
    if hay.k == "obj":
        return hkey(needle) in hay.v
    raise JErr("'in' test expects iterable, got " + hay.k)


def g_raise(a):
    a.vals("str")
    raise RaisedByTemplate("Jinja Exception: " + a.pos(0).v)


def g_range(a):
    a.count(1, 3)
    if any(x.k != "int" for x in a.args):
        raise JErr("range: int expected")
    return A([I(i) for i in range(*[x.v for x in a.args])])


GLOBAL = {"raise_exception": g_raise, "dict": lambda a: toobject(a, True), "namespace": lambda a: toobject(a, OLD), "range": g_range, "tojson": f_tojson,
          "strftime_now": lambda a: S(datetime.datetime.now().strftime(a.pos(0).v))}
KINDS = {"boolean": ("bool",), "callable": ("func",), "string": ("str",), "integer": ("int",), "float": ("float",), "number": ("int", "float"),
         "iterable": ("obj", "arr", "str", "undef"), "sequence": ("obj", "arr", "str", "undef"), "mapping": ("obj",), "none": ("none",), "undefined": ("undef",)}


# ---------------------------------------------------------------- runtime.cpp
class Ctx:
    def __init__(self, parent=None, stats=False):
        self.p = parent
        self.env = {}
        self.stats = parent.stats if parent else stats
        self.md = parent.md if parent else 0
        if not parent:
            for k, v in (("true", B(True)), ("True", B(True)), ("false", B(False)), ("False", B(False)), ("none", N()), ("None", N())):
                self.env[k] = v

    def find(self, name):
        c = self
        while c:
            if name in c.env:
                return c.env[name]
            c = c.p
        return None


def gather(v, out):
    if v.k == "str":
        out.append(v.v)
    elif v.k in ("int", "float", "bool"):
        out.append(as_str(v))
    elif v.k == "arr":
        for x in v.v:
            gather(x, out)


def run(stmts, ctx):
    out = []
    for s in stmts:
        gather(ev(s, ctx), out)
    return S("".join(out))


def binop(ctx, op, l, r):
    if op == "==":
        return B(eq(l, r))
    if op == "!=":
        return B(not eq(l, r))

    def concat_null():
        ln, rn = l.k in ("none", "undef"), r.k in ("none", "undef")
        if (ln and r.k == "str") or (rn and l.k == "str"):
            return S(("" if ln else l.v) + ("" if rn else r.v))
        return None
    if "undef" in (l.k, r.k):
        if r.k == "undef" and op in ("in", "not in"):
            return B(op == "not in")
        if op in "+~":
            x = concat_null()
            if x:
                return x
        raise JErr(f"Cannot perform operation {op} on undefined values")
    if "none" in (l.k, r.k):
        if r.k != "none" and op in ("in", "not in"):
            return B(test_in(l, r) == (op == "in"))
        if op in "+~":
            x = concat_null()
            if x:
                return x
        raise JErr("Cannot perform operation on null values")
    if l.k in ("int", "float") and r.k in ("int", "float"):
        a, b = l.v, r.v
        isf = "float" in (l.k, r.k)
        if op in ("+", "-", "*"):
            x = a + b if op == "+" else a - b if op == "-" else a * b
            return V("float", float(x)) if isf else I(x)
        if op in ("<", ">", "<=", ">="):
            return B({"<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[op])
        raise NotPorted("number " + op)
    if l.k == "arr" and r.k == "arr" and op == "+":
        return A(l.v + r.v)
    if r.k == "arr":
        m = test_in(l, r)
        if op in ("in", "not in"):
            return B(m == (op == "in"))
    if "str" in (l.k, r.k) and op in ("~", "+"):
        return S(as_str(l) + as_str(r))
    if op == "*":
        raise NotPorted("repeat")
    if l.k == "str" and r.k == "str":
        if op in ("in", "not in"):
            return B(test_in(l, r) == (op == "in"))
        a, b = l.v.encode(), r.v.encode()
        return B({"<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[op])
    if r.k == "obj":
        m = test_in(l, r)
        if op in ("in", "not in"):
            return B(m == (op == "in"))
    raise JErr(f'Unknown operator "{op}" between {l.k} and {r.k}')


def lit(node, ctx):
    return V(node[1], node[2])


def callargs(ctx, nodes):
    out = []
    for n in nodes:
        if n[0] == "kw":
            if n[1][0] != "id":
                raise JErr("Keyword argument key must be identifiers")
            out.append(V("kw", ev(n[2], ctx), name=n[1][1]))
        else:
            out.append(ev(n, ctx))
    return FA(ctx, out)


def bind(name, params, a, ctx):
    n = len(a.args)
    for i, p in enumerate(params):
        if i < n:
            pn = p[1] if p[0] == "id" else p[1][1]
            ctx.env[pn] = a.kwpos(pn, i)
        elif p[0] == "kw":
            ctx.env[p[1][1]] = ev(p[2], a.ctx)
        else:
            raise JErr(f"Not enough arguments provided to '{name}'")


def member(node, ctx):
    o = ev(node[1], ctx)
    if node[3]:
        if node[2][0] == "slice":
            a = FA(ctx, [ev(x, ctx) if x else N() for x in node[2][1]])
            return invoke(try_bi(ctx, "slice", o), a)
        p = ev(node[2], ctx)
    elif node[2][0] == "lit":
        p = ev(node[2], ctx)
    else:
        if node[2][0] != "id":
            raise JErr("Static member property must be an identifier")
        p = S(node[2][1])
        f = find_bi(ctx, node[2][1], o)
        if f:
            return f
    if p.k == "undef":
        return U("object_property")
    if not hashable(p):
        raise JErr(f"Type: {p.k} is not allowed as object key")
    v = None
    if o.k == "undef":
        return U("object_property")
    if o.k == "obj":
        r = o.v.get(hkey(p))
        v = r[1] if r else None
        if v is None or v.k == "undef":
            v = try_bi(ctx, as_str(p), o, True)
    elif o.k in ("arr", "str"):
        if p.k in ("int", "bool"):
            i = int(p.v)
            seq = o.v if o.k == "arr" else o.v.encode()
            if -len(seq) <= i < len(seq):
                if o.k == "str":
                    raise NotPorted("string index")
                v = seq[i]
        elif p.k == "str":
            v = try_bi(ctx, p.v, o, True)
    else:
        if p.k != "str":
            raise JErr("Cannot access property with non-string: got " + p.k)
        v = try_bi(ctx, p.v, o, True)
    if v is None:
        v = U("object_property")
    if ctx.stats:
        mark_used(v)
        mark_used(o)
        mark_used(p)
        if o.k == "obj" or p.k in ("str", "float", "arr", "none"):
            o.ops.add("object_access")
        elif p.k in ("int", "bool"):
            o.ops.add("array_access")
    return v


def forloop(node, ctx):
    _, var, itn, body, alt = node
    scope = Ctx(ctx)
    test = None
    if itn[0] == "select":
        itn, test = itn[1], itn[2]
    it = ev(itn, scope)
    if ctx.stats:
        mark_used(it)
        it.ops.add("array_access")
    if it.k == "undef":
        it = A([])
    if it.k not in ("arr", "obj", "str"):
        raise JErr("Expected iterable or object type in for loop: got " + it.k)
    if it.k == "str":
        if not it.v.isascii():
            raise NotPorted("loop over a non-ASCII string")
        it = A([S(c) for c in it.v])
    if it.k == "obj":
        items = [T([k, v]) for k, v in it.v.values()]
        if ctx.stats:
            it.ops.add("object_access")
    else:
        items = list(it.v)
    chosen = []
    for x in items:
        if var[0] == "id":
            b = [(var[1], x.v[0] if it.k == "obj" else x)]
            cur = b[0][1]
        elif var[0] == "tuple":
            if x.k != "arr":
                raise JErr("Cannot unpack non-iterable type: " + x.k)
            if len(var[1]) != len(x.v):
                raise JErr("Too few/many items to unpack")
            b = [(n[1], y) for n, y in zip(var[1], x.v)]
            cur = x
        else:
            raise JErr("Invalid loop variable(s)")
        if test is not None:
            ls = Ctx(scope)
            ls.env.update(b)
            if not truthy(ev(test, ls)):
                continue
        chosen.append((cur, b))
    out = []
    n = len(chosen)
    for i, (cur, b) in enumerate(chosen):
        ls = Ctx(scope)
        ls.env["loop"] = O([("index", I(i + 1)), ("index0", I(i)), ("revindex", I(n - i)), ("revindex0", I(n - i - 1)), ("first", B(i == 0)), ("last", B(i == n - 1)),
                            ("length", I(n)), ("previtem", chosen[i - 1][0] if i else U("previtem")), ("nextitem", chosen[i + 1][0] if i < n - 1 else U("nextitem")),
                            ("changed", V("func", np("loop.changed"), name="loop.changed"))], bi=False)
        ls.env.update(b)
        for s in body:
            gather(ev(s, ls), out)
    if not n:
        for s in alt:
            gather(ev(s, ctx), out)
    return S("".join(out))


def setst(node, ctx):
    _, left, val, body = node
    r = ev(val, ctx) if val is not None else run(body, ctx)
    if left[0] == "id":
        ctx.env[left[1]] = r
    elif left[0] == "mem":
        if left[3] or left[2][0] != "id":
            raise JErr("Cannot assign to this member")
        o = ev(left[1], ctx)
        if o.k != "obj":
            raise JErr("Cannot assign to member of non-object")
        put(o, S(left[2][1]), r)
    else:
        raise NotPorted("set " + left[0])
    return U()


def macro(node, ctx):
    _, name, params, body = node

    def f(a):
        MAXM[0] = max(MAXM[0], a.ctx.md + 1)
        c = Ctx(a.ctx)
        c.md = a.ctx.md + 1
        bind(name, params, a, c)
        return run(body, c)
    ctx.env[name] = V("func", f, name=name)
    return U()


def testx(node, ctx):
    _, o, neg, t = node
    v = ev(o, ctx)
    if t[0] == "call":
        raise NotPorted("test with arguments")
    if t[0] != "id":
        raise JErr("Invalid test expression")
    if t[1] not in KINDS and t[1] not in ("defined", "true", "false"):
        raise NotPorted("test " + t[1])
    if ctx.stats:
        mark_used(v)
        v.ops.add("test_is_" + t[1])
    if t[1] == "defined":
        r = v.k != "undef"
    elif t[1] in ("true", "false"):
        r = v.k == "bool" and v.v == (t[1] == "true")
    else:
        r = v.k in KINDS[t[1]]
    return B(r != neg)


def ev(node, ctx):
    k = node[0]
    if k == "lit":
        return V(node[1], node[2])
    if k == "id":
        v = ctx.find(node[1])
        if v is not None and v.k != "undef":
            if ctx.stats:
                mark_used(v)
            return v
        if node[1] in GLOBAL:
            return V("func", GLOBAL[node[1]], name=node[1])
        return U(node[1])
    if k == "mem":
        return member(node, ctx)
    if k == "if":
        out = []
        for s in (node[2] if truthy(ev(node[1], ctx)) else node[3]):
            gather(ev(s, ctx), out)
        return S("".join(out))
    if k == "set":
        return setst(node, ctx)
    if k == "is":
        return testx(node, ctx)
    if k == "and":
        l = ev(node[1], ctx)
        return ev(node[2], ctx) if truthy(l) else l
    if k == "or":
        l = ev(node[1], ctx)
        return l if truthy(l) else ev(node[2], ctx)
    if k == "bin":
        l = ev(node[2], ctx)
        return binop(ctx, node[1], l, ev(node[3], ctx))
    if k == "not":
        return B(not truthy(ev(node[1], ctx)))
    if k == "filter":
        v = ev(node[1], ctx)
        f = node[2]
        if f[0] == "id":
            return apply_filter(ctx, f[1], v, FA(ctx))
        if f[0] == "call" and f[1][0] == "id":
            return apply_filter(ctx, f[1][1], v, callargs(ctx, f[2]))
        raise JErr("Invalid filter expression")
    if k == "call":
        a = callargs(ctx, node[2])
        f = ev(node[1], ctx)
        if f.k != "func":
            raise JErr("Callee is not a function: got " + f.k)
        return invoke(f, a)
    if k == "for":
        return forloop(node, ctx)
    if k == "comment":
        return U()
    if k == "tern":
        return ev(node[2] if truthy(ev(node[1], ctx)) else node[3], ctx)
    if k == "arr":
        return A([ev(x, ctx) for x in node[1]])
    if k == "macro":
        return macro(node, ctx)
    if k == "select":
        return ev(node[1], ctx) if truthy(ev(node[2], ctx)) else U()
    if k == "tuple":
        return T([ev(x, ctx) for x in node[1]])
    if k == "obj":
        o = O()
        for a, b in node[1]:
            put(o, ev(a, ctx), ev(b, ctx))
        return o
    if k == "sign":
        v = ev(node[2], ctx)
        if v.k not in ("int", "float"):
            raise JErr("Unary operator requires numeric operand")
        return V(v.k, -v.v if node[1] == "-" else v.v)
    if k == "chain":
        l = ev(node[1][0], ctx)
        for op, x in zip(node[2], node[1][1:]):
            r = ev(x, ctx)
            res = binop(ctx, op, l, r)
            if not truthy(res):
                break
            l = r
        return res
    raise NotPorted("node " + k)


def from_json(j):
    if j is None:
        return N()
    if isinstance(j, bool):
        return B(j)
    if isinstance(j, int):
        if not -2 ** 63 <= j < 2 ** 63:
            raise NotPorted("integer outside int64")
        return I(j)
    if isinstance(j, float):
        return V("float", j)
    if isinstance(j, str):
        return S(j)
    if isinstance(j, list):
        return A([from_json(x) for x in j])
    return O([(k, from_json(v)) for k, v in j.items()])


def compile_(text):
    toks, _ = tokenize(text)
    return Parser(toks).parse()


def render(prog, variables, stats=False):
    ctx = Ctx(stats=stats)
    for k, v in variables.items():
        ctx.env[k] = from_json(v)
    return run(prog, ctx).v, ctx


# ---------------------------------------------------------------- chat.cpp: common_chat_tools_parse_oaicompat, then back to JSON
def normalise(tool):
    f = tool["function"]
    return {"type": "function", "function": {"name": f["name"], "description": f.get("description", ""), "parameters": f.get("parameters", {})}}


# ---------------------------------------------------------------- caps.cpp (tool, content and system probes)
PROBE_TOOL = [{"name": "tool", "type": "function", "function": {"name": "tool1", "description": "Tool description", "parameters": {
    "type": "object", "properties": {"arg": {"type": "string", "description": "Arg description"}}, "required": ["arg"]}}}]


def caps(prog):
    c = dict(string_content=True, typed_content=False, tools=True, tool_calls=True, system_role=True, parallel_tool_calls=True, object_arguments=False)
    errs = []

    def go(msgs, tools):
        for attempt in (0, 1):
            ctx = Ctx(stats=True)
            for k, v in dict(messages=msgs, tools=tools or [], bos_token="", eos_token="", add_generation_prompt=True).items():
                ctx.env[k] = from_json(v)
            m, t = ctx.find("messages"), ctx.find("tools")
            ok, out = False, ""
            try:
                out = run(prog, ctx).v
                ok = True
            except JErr as e:
                errs.append(str(e))
            if not ok and attempt == 0:
                added = False
                for x in msgs:
                    if x.get("role") == "assistant" and "reasoning_content" not in x:
                        x["reasoning_content"] = ""
                        added = True
                if added:
                    continue
            return ok, m, t, out

    def at(v, *path):
        for p in path:
            v = v.v[p] if isinstance(p, int) else v.v[("s", p)][1]
        return v
    ok, m, t, out = go([{"role": "user", "content": "STRING_MARKER"}], None)
    x = at(m, 0, "content")
    chk = "test_is_string" in x.ops
    arr = bool({"selectattr", "array_access"} & x.ops)
    if arr:
        c["typed_content"] = True
    if not ok or (arr and "STRING_MARKER" not in out):
        c["string_content"] = False
    if chk:
        ok, m, t, out = go([{"role": "user", "content": [{"type": "text", "text": "STRING_MARKER"}]}], None)
        if ok and {"selectattr", "array_access"} & at(m, 0, "content").ops:
            c["typed_content"] = True
    ok, m, t, out = go([{"role": "system", "content": "System message"}, {"role": "user", "content": "User message"}], None)
    c["system_role"] = at(m, 0, "content").used

    def convo(args, n=1):
        return [{"role": "user", "content": "User message"},
                {"role": "assistant", "content": "", "tool_calls": [{"id": f"call0000{i + 1}", "type": "function", "function": {"name": "tool1", "arguments": args}} for i in range(n)]},
                {"role": "tool", "content": "Tool response", "tool_call_id": "call00001"},
                {"role": "assistant", "content": "The tool response was 'tool response'"},
                {"role": "user", "content": "User message"}]
    ok, m, t, out = go(convo({"arg": "value"}), PROBE_TOOL)
    if ok:
        if not at(t, 0, "function", "name").used:
            c["tools"] = False
        tc = at(m, 1, "tool_calls")
        if not tc.used:
            c["tool_calls"] = False
        elif at(tc, 0, "function", "arguments", "arg").used:
            c["object_arguments"] = True
    if not c["object_arguments"]:
        ok, m, t, out = go(convo('{"arg": "value"}'), PROBE_TOOL)
        if not ok:
            c["tool_calls"] = c["tools"] = False
        else:
            if not at(t, 0, "function", "name").used:
                c["tools"] = False
            if not at(m, 1, "tool_calls").used:
                c["tool_calls"] = False
    ok, m, t, out = go(convo({"arg": "value"} if c["object_arguments"] else '{"arg": "value"}', 2), PROBE_TOOL)
    if not ok or not at(m, 1, "tool_calls", 1, "function").used:
        c["parallel_tool_calls"] = False
    return c, errs
