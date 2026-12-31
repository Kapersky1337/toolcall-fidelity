#!/usr/bin/env python
"""Derive the "extended" tool-rendering macros from the parity ones.

The parity macros copy OpenAI's library exactly, including what it leaves out.
The extended macros add three things the library does not do:
  1. `anyOf` is written the way `oneOf` already is
  2. a {"$ref": "#/$defs/Name"} is replaced by that definition
     (never the same one twice on a path, at most 3 deep)
  3. the type "null" is written as `null` instead of `any`
A description or default written next to a $ref is kept.

Usage: make_extended.py <parity.jinja> <extended.jinja>
"""
import sys

s = open(sys.argv[1], encoding="utf-8").read()
ARRAY = "{0} is defined and {0} is sequence and {0} is not string and {0} is not mapping"


def swap(old, new, count=1):
    global s
    assert s.count(old) == count, (old, s.count(old))
    s = s.replace(old, new)


def resolve(var, seen_in, seen_out):
    return (f"{{%- if {var} is mapping and {var}['$ref'] is string and root is mapping and {var}['$ref'] not in {seen_in} and {seen_in} | length < 3 -%}}\n"
            f"    {{%- set parts = {var}['$ref'].split('/') -%}}\n"
            f"    {{%- if parts | length == 3 and parts[0] == '#' and parts[1] in ['$defs', 'definitions'] and root[parts[1]] is mapping and root[parts[1]][parts[2]] is mapping -%}}\n"
            f"        {{%- set {seen_out} = {seen_in} + [{var}['$ref']] -%}}\n"
            f"        {{%- set {var} = root[parts[1]][parts[2]] -%}}\n"
            f"    {{%- endif -%}}\n"
            f"{{%- endif -%}}\n")


def union(var, name):
    one, anyof = ARRAY.format(var + "['oneOf']"), ARRAY.format(var + "['anyOf']")
    return (f"{{%- set {name} = none -%}}\n"
            f"{{%- if {var} is mapping -%}}\n"
            f"    {{%- if {one} -%}}\n"
            f"        {{%- set {name} = {var}['oneOf'] -%}}\n"
            f"    {{%- elif 'oneOf' not in {var} and {anyof} -%}}\n"
            f"        {{%- set {name} = {var}['anyOf'] -%}}\n"
            f"    {{%- endif -%}}\n"
            f"{{%- endif -%}}\n")


swap("""tool definitions as OpenAI's own library does. #}""",
     """tool definitions as OpenAI's own library does,
    plus three things the library leaves out: `anyOf` is written the way `oneOf` is, a $ref into
    the tool's own $defs is replaced by the definition, and the type "null" is written as `null`. #}""")

# variants pass the root and the path of followed references down
swap("{%- macro render_variant(variant, indent, show_description, enum_style) -%}",
     "{%- macro render_variant(variant, indent, show_description, enum_style, root=none, seen=[]) -%}")
swap('render_typescript_type(variant, indent + "   ")', 'render_typescript_type(variant, indent + "   ", root, seen)')

# the type macro: follow a reference, then find the union
swap("{%- macro render_typescript_type(schema, indent) -%}\n",
     "{%- macro render_typescript_type(schema, indent, root=none, seen=[]) -%}\n"
     + "".join("    " + l + "\n" for l in (resolve("schema", "seen", "seen") + union("schema", "union")).splitlines()))
swap("{%- elif " + ARRAY.format("schema['oneOf']") + " -%}\n        {%- for variant in schema['oneOf'] -%}",
     "{%- elif union is not none -%}\n        {%- for variant in union -%}")
swap('render_variant(variant, indent, true, "json")', 'render_variant(variant, indent, true, "json", root, seen)')

# each property: keep a description written next to the $ref, follow the reference, find the union
swap("""                        {%- set optional = "" if key in required else "?" -%}\n""",
     """                        {%- set optional = "" if key in required else "?" -%}\n"""
     """                        {%- set seen_here = seen -%}\n"""
     """                        {%- set beside_ref = val['description'] if (val is mapping and val['$ref'] is string and val['description'] is string) else none -%}\n"""
     + "".join("                        " + l + "\n" for l in resolve("val", "seen", "seen_here").splitlines())
     + """                        {%- if beside_ref is not none and val['$ref'] is not string and val['description'] != beside_ref -%}\n"""
       """                            {{- indent + "// " + beside_ref + "\\n" -}}\n"""
       """                        {%- endif -%}\n"""
     + "".join("                        " + l + "\n" for l in union("val", "punion").splitlines()))
# a default written next to the $ref still applies; whether it is an enum value is read from the definition
swap("{%- macro render_default(spec, enum_style) -%}\n    {%- set has_enum = spec['enum'] is defined and spec['enum'] is sequence and spec['enum'] is not string and spec['enum'] is not mapping and spec['enum'] | length > 0 -%}",
     "{%- macro render_default(spec, enum_style, enum_from=none) -%}\n"
     "    {%- set e = enum_from if enum_from is mapping else spec -%}\n"
     "    {%- set has_enum = e['enum'] is defined and e['enum'] is sequence and e['enum'] is not string and e['enum'] is not mapping and e['enum'] | length > 0 -%}")
swap("""                        {%- set seen_here = seen -%}\n""",
     """                        {%- set seen_here = seen -%}\n                        {%- set outer = val -%}\n""")
swap("""                        {%- set punion = none -%}\n""",
     """                        {%- set dspec = val if (val is mapping and 'default' in val) else outer -%}\n                        {%- set punion = none -%}\n""")
swap("""                            {%- if 'default' in val -%}
                                {{- indent + "// default: " -}}{{- render_default(val, "bare") -}}{{- "\\n" -}}""",
     """                            {%- if dspec is mapping and 'default' in dspec -%}
                                {{- indent + "// default: " -}}{{- render_default(dspec, "bare", val) -}}{{- "\\n" -}}""")
swap("""                                {{- " // default: " -}}{{- render_default(val, "bare") -}}""",
     """                                {{- " // default: " -}}{{- render_default(dspec, "bare", val) -}}""")
swap("{%- if 'oneOf' not in val and val['description'] is string -%}",
     "{%- if punion is none and 'oneOf' not in val and val['description'] is string -%}")
swap("{%- if val is mapping and " + ARRAY.format("val['oneOf']") + " -%}", "{%- if punion is not none -%}")
swap("{%- set first = val['oneOf'][0] if val['oneOf'] | length > 0 else none -%}",
     "{%- set first = punion[0] if punion | length > 0 else none -%}")
swap("{%- for variant in val['oneOf'] -%}", "{%- for variant in punion -%}")
swap('render_variant(variant, indent, show, "bare")', 'render_variant(variant, indent, show, "bare", root, seen_here)')
swap('render_typescript_type(val, indent + "    ")', 'render_typescript_type(val, indent + "    ", root, seen_here)')
swap("{%- if val is mapping and 'oneOf' not in val and 'default' in val -%}",
     "{%- if val is mapping and punion is none and 'oneOf' not in val and dspec is mapping and 'default' in dspec -%}")

swap("render_typescript_type(schema['items'], indent)", "render_typescript_type(schema['items'], indent, root, seen)")
swap("""            {%- elif schema['type'] == "array" -%}""",
     """            {%- elif schema['type'] == "null" -%}\n                {{- "null" -}}\n            {%- elif schema['type'] == "array" -%}""")
swap('render_typescript_type(tool.parameters, "")', 'render_typescript_type(tool.parameters, "", tool.parameters, [])')

open(sys.argv[2], "w", encoding="utf-8").write(s)
print("wrote", sys.argv[2])
