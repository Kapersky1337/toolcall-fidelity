#!/usr/bin/env python
"""Build the patched Gemma 4 chat template from the published one.

Only two things are replaced: the `format_parameters` macro, and its one call site
(so the macro can see the whole `parameters` object and follow references into it).
The rest of the published file is copied byte for byte.

What the patched macro does that the published one does not:
  1. a property given as {"$ref": "#/$defs/Name"} (what Pydantic writes for an Enum or a
     nested model) is replaced by that definition: never the same one twice on a path, at
     most 3 deep, and at most 100 in one tool. Descriptions met on the way are joined
  2. any other $ref (zod writes pointers such as "#/properties/a/items") is written as a
     pointer instead of being dropped; its target is already in the declaration
  3. anyOf / oneOf / allOf with one non-null branch is read as that branch, plus nullable:true
  4. a type list with one non-null entry, such as ["integer", "null"], is read the same way;
     one with several is written as a list, as the published template does inside `items`
  5. a real union (several branches) is written as anyOf:[...], the way the published
     template already writes one inside `items`
  6. `enum` is written for number, integer and untyped parameters, not only for strings
  7. array items given as a $ref into $defs are replaced the same way as 1, if nothing but a
     description stands next to the reference
A property with a `type` of its own keeps it: a reference or union next to it is written beside it.

Usage: make_fix.py <published.jinja> <patched.jinja>
"""
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PUBLISHED_MACRO_SHA256 = "a3e438e89bbdffddfb8240d8aeaabc3381d8b4a96e1a1462a2e3b804ce02b02c"

src = open(sys.argv[1], encoding="utf-8").read()
start = src.index("{%- macro format_parameters(")
end = src.index("{%- endmacro -%}", start) + len("{%- endmacro -%}")
old_macro = src[start:end]
digest = hashlib.sha256(old_macro.encode()).hexdigest()
if "--print-sha" in sys.argv:
    print(digest)
    sys.exit(0)
assert digest == PUBLISHED_MACRO_SHA256, f"the published macro has changed: {digest}"

new_macro = open(os.path.join(HERE, "format_parameters.patched.jinja"), encoding="utf-8").read().rstrip("\n")
out = src[:start] + new_macro + src[end:]

CALL = "properties:{ {{- format_parameters(params['properties'], params['required']) -}} },"
assert out.count(CALL) == 1
out = out.replace(CALL, "properties:{ {{- format_parameters(params['properties'], params['required'], false, namespace(root=params, left=100), []) -}} },")

open(sys.argv[2], "w", encoding="utf-8").write(out)
print("wrote", sys.argv[2], len(out), "bytes (published:", len(src), "bytes)")
