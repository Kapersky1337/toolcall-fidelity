#!/usr/bin/env python
"""Build a patched gpt-oss chat template from the published one.

Replaces exactly two macros, `render_typescript_type` and `render_tool_namespace`
(the part of the file that writes tool definitions). Everything else is copied byte for byte.

Usage: make_fix.py <published.jinja> <macros.jinja> <patched.jinja>
"""
import hashlib
import sys

PUBLISHED_BLOCK_SHA256 = "cade8d16fa9735ad50edc51e524d60be49f84702045848f9c307d32e76b8847f"

src = open(sys.argv[1], encoding="utf-8").read()
start = src.index("{#- Tool Definition Rendering")
mid = src.index("{%- macro render_tool_namespace(", start)
end = src.index("{%- endmacro -%}", mid) + len("{%- endmacro -%}")
digest = hashlib.sha256(src[start:end].encode()).hexdigest()
if "--print-sha" in sys.argv:
    print(digest)
    sys.exit(0)
assert digest == PUBLISHED_BLOCK_SHA256, f"the published macros have changed: {digest}"
new = open(sys.argv[2], encoding="utf-8").read().rstrip("\n")
out = src[:start] + new + src[end:]
open(sys.argv[3], "w", encoding="utf-8").write(out)
print("wrote", sys.argv[3], len(out), "bytes (published:", len(src), "bytes)")
