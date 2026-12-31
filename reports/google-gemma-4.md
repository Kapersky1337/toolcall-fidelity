Filed 31 Dec 2026: https://huggingface.co/google/gemma-4-31B-it/discussions/164

---

**Title:** Tool declarations leave out the type of anyOf and $ref parameters (368 of 9,971 real tools); tested fix

**What happens**

`format_parameters` in `chat_template.jinja` always ends a parameter with
`type:<|"|>{{ value['type'] | upper }}<|"|>` and only reads `description`, `type`, `enum`
(for strings), `items`, `nullable`, `properties` and `required`.
A parameter written as `anyOf` or `$ref` has no `type` of its own, so the model is shown an empty type and nothing else.
That is what Pydantic writes for `Optional[int]` and for any Enum or nested model, and what zod writes for a union.

Input (what `Optional[int]` and an Enum look like after Pydantic):

```json
{"properties": {
   "limit": {"anyOf": [{"type": "integer"}, {"type": "null"}], "default": null, "description": "Max results."},
   "mode":  {"$ref": "#/$defs/Mode"}},
 "$defs": {"Mode": {"type": "string", "enum": ["fast", "deep"], "description": "How hard to look."}}}
```

Rendered today:

```
limit:{description:<|"|>Max results.<|"|>,type:<|"|><|"|>},mode:{type:<|"|><|"|>}
```

With this change:

```
limit:{description:<|"|>Max results.<|"|>,nullable:true,type:<|"|>INTEGER<|"|>},mode:{description:<|"|>How hard to look.<|"|>,enum:[<|"|>fast<|"|>,<|"|>deep<|"|>],type:<|"|>STRING<|"|>}
```

**How often**

I rendered 9,971 real tool definitions from 289 published MCP servers
(the `automatelab/mcp-servers-tool-catalog` dataset) through the published template.
For each tool I changed one fact at a time (a type, an allowed value, a description, a parameter name,
whether it is required, a reference) and rendered again. If the prompt does not change, the model is never shown that fact.

- Published template: 368 tools (3.7%), from 65 servers, lose at least one such fact.
- With this change: 7 tools (0.1%).

**What the change does**

Only `format_parameters` and its one call site are touched.

1. A property given as `{"$ref": "#/$defs/Name"}` is replaced by that definition (never the same one twice on a path, at most 3 deep, so a recursive schema cannot run away).
2. Any other `$ref` is written as a pointer instead of being dropped. The template already does this inside `items`.
3. `anyOf` / `oneOf` / `allOf` with one non-null branch is read as that branch, plus `nullable:true`.
4. A type list with one non-null entry, such as `["integer", "null"]`, is read the same way. Today it is printed as the Python text `['INTEGER', 'NULL']`.
5. A real union is written as `anyOf:[...]`, the way the template already writes one inside `items`.
6. `enum` is written for number, integer and untyped parameters, not only for strings.

**Tests**

- 9,525 of the 9,971 real tools produce a byte-identical prompt before and after.
- The other 446 change, and every one gets longer (1.34M characters before, 1.54M after, summed over those 446).
- No tool fails to render before or after.
- Both published files were patched and tested: the one shared by 31B, 26B-A4B and 12B, and the one shared by E4B and E2B. This pull request changes 31B only. The patched file for the other four is in the repository below, and I can open the same pull request on each if you want it.

**What I did not do**

- I did not run the model. This shows what the model is given, not how its answers change.
- `default` is still not written (18% of the tools have one) and neither are limits such as `minimum` or `pattern`. Those look like choices about the format, so I left them alone.
- Points 5 and 6 put `anyOf` and non-string `enum` in a place the model may not have seen them in training. If you would rather not, they are separate blocks and easy to drop.
- Tested with Python Jinja as used by `transformers` 5.24.0 only, not with llama.cpp or transformers.js.

Earlier work: pull request #89 on this repository ("Preserve anyOf/$ref/$defs in Gemma tool declarations", by sigjhl, April 2026) proposed a fix for the same gap and was closed by its author the same day.

Everything needed to check this (scripts, the patched files, the per-tool results) is in https://github.com/Kapersky1337/toolcall-fidelity.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
