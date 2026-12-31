Filed 31 Dec 2026: https://huggingface.co/google/gemma-4-E4B-it/discussions/71 and https://huggingface.co/google/gemma-4-E2B-it/discussions/60

---

**Title:** Tool declarations lose part of 369 of 9,971 real tools, mostly the type of anyOf and $ref parameters; tested fix

This is the same change as https://huggingface.co/google/gemma-4-31B-it/discussions/164, for the copy of the file in this repository. I am opening it on each size because each repository has its own copy.
E4B and E2B publish the same `chat_template.jinja`, byte for byte. Apart from a blank line it differs from the 31B one only in the generation prompt, and the numbers below were measured on it.

**What happens**

`format_parameters` in `chat_template.jinja` always ends a parameter with
`type:<|"|>{{ value['type'] | upper }}<|"|>` and only reads `description`, `type`, `enum`
(for strings), `items`, `nullable`, `properties` and `required`.
A parameter written as `anyOf` or `$ref` has no `type` of its own, so all the model is shown is its description, if it has one, and an empty type.
That is what Pydantic writes for `Optional[int]` and for any Enum or nested model, and what zod writes for many unions.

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

I rendered 9,971 real tool definitions from 361 published MCP servers
(npm packages, from the `automatelab/mcp-servers-tool-catalog` dataset) through the published template, with Python Jinja as used by `transformers` 5.24.0.
For each tool I changed one fact at a time (a type, an allowed value, a description, a parameter name,
whether it is required, a reference) and rendered again. If the prompt does not change, the model is never shown that fact.

- Published template: 369 tools (3.7%), from 79 servers, lose at least one such fact.
- With this change: 7 tools (0.1%).

**What the change does**

Only `format_parameters` and its one call site are touched.

1. A property given as `{"$ref": "#/$defs/Name"}` is replaced by that definition. So is the `items` of a list, if nothing but a description stands next to the reference. Descriptions met on the way are joined. Limits: never the same definition twice on a path, at most 3 deep, at most 100 in one tool.
2. Any other `$ref` is written as a pointer instead of being dropped. The template already does this inside `items`.
3. `anyOf` / `oneOf` / `allOf` with one non-null branch is read as that branch, with `nullable:true` if there was a null one.
4. A type list with one non-null entry, such as `["integer", "null"]`, is read the same way. One with several is written as `[...]`, as the template already does inside `items`. Today both are printed as Python text: `['INTEGER', 'NULL']`.
5. A real union is written as `anyOf:[...]`, the way the template already writes one inside `items`. The empty `type` after it stays.
6. `enum` is written for number, integer and untyped parameters, not only for strings.

A parameter with a `type` of its own is never replaced: the reference or union is written beside it.

**Tests**

- 9,525 of the 9,971 real tools produce a byte-identical prompt before and after. The other 446 change, and every one gets longer (1.33M characters before, 1.53M after, summed over those 446).
- No tool fails to render before or after, and nothing outside the tool declarations changes.
- On 3,000 random tool definitions with awkward shapes, every fact the published file shows is still shown. It shows 15,161 of their 31,300 facts; with this change 27,357 are shown.
- In the Jinja engine of transformers.js (`@huggingface/jinja` 0.5.13) the published file stops with an error on 709 of the 9,971 real tools, mostly because `upper` is applied to a missing type. With this change all 9,971 render, byte for byte as in Python.
- Length: the most any real prompt grows is 10,279 characters, for a Microsoft 365 mail tool (1,964 to 12,243), because a union is written out. Copied definitions add little here (at most 766 characters), but only 22 of these tools have any, all from one server, so this set says little about Python servers. In a worst case, 30 objects that all refer to each other and 30 parameters that use them, the limit of 100 stops the prompt at about 170,000 characters.
- Speed in Python Jinja: 0.4 ms for a tool instead of 0.1 ms, and 16 ms for 50 tools in one prompt instead of 3 ms.

**Compared with the file in the 31B pull request**

That earlier file gives the same declarations for these 9,971 tools in Python Jinja. This one also:

- runs in transformers.js, where the earlier one stops with an error on 580 of them
- passes the macro's arguments by position; going by llama.cpp's source, the earlier one never copies a definition in there
- keeps a parameter's own `type` when a reference or a one-branch union stands next to it, where the earlier one replaced it
- keeps the description next to a reference in `items`, and a reference to an empty definition
- lets an `enum` next to a reference win over the definition's own, accepts a `required` that is not a list, and has the limit of 100

So if you take this change, please use the file here for E4B and E2B, and the one in https://huggingface.co/google/gemma-4-26B-A4B-it/discussions/83 for 31B, 26B-A4B and 12B.

**What I did not do**

- I did not run the model. This shows what the model is given, not how its answers change.
- Points 2, 4, 5 and 6 write things in places where the model may not have seen them in training. If you would rather not have one of them, each can be taken out on its own.
- A `$ref` inside a union with several branches, or past one of the limits in point 1, is written as a pointer, and the definition it names is not in the prompt.
- Outside `items` and written-out unions, `default` is still not written (18% of the tools have one), and neither are limits such as `minimum` or `pattern`. Those look like choices about the format, so I left them alone.
- The same goes for `const`, and it is not counted above. Counting it, 384 tools lose a fact today and 25 with this change.
- An object without `properties` still has its other keys, such as `additionalProperties`, printed as if they were parameters. I left that alone.
- I did not run llama.cpp itself. A Python port of its template engine, in the repository below, gives the same prompts as Python Jinja for all 9,971 tools.

Earlier work: https://huggingface.co/google/gemma-4-31B-it/discussions/89 ("Preserve anyOf/$ref/$defs in Gemma tool declarations", by sigjhl, April 2026) proposed a fix for the same gap and was closed by its author the same day.

Everything needed to check this (scripts, the patched files, the per-tool results) is in https://github.com/Kapersky1337/toolcall-fidelity.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
