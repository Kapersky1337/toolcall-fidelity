NOT FILED YET. Where it goes: a pull request on huggingface.co/openai/gpt-oss-20b (the same change as pull request 240 on gpt-oss-120b).

---

**Title:** chat_template.jinja writes tool definitions differently from openai-harmony for 44% of real tools; replacement that matches on all of them

This is the same change as https://huggingface.co/openai/gpt-oss-120b/discussions/240, for the file in this repository. The two repositories publish the same `chat_template.jinja`, byte for byte.
The file here is a corrected version of the one there (see "The change"), so please use this one for both repositories.

In https://huggingface.co/openai/gpt-oss-120b/discussions/69 Rocketknight1 of Hugging Face wrote that they tried to follow the output of Harmony, and asked to hear where the two differ.
I compared how the two write tool definitions. They differ often.

**What I compared**

9,971 real tool definitions from 361 published MCP servers (npm packages, from the `automatelab/mcp-servers-tool-catalog` dataset).
Each tool was rendered once with the published `chat_template.jinja` (through `transformers` 5.24.0)
and once with `openai-harmony` 0.0.8, and I compared the `namespace functions { ... }` text.

| | Same text as openai-harmony | Different | Template fails |
|---|---|---|---|
| Published template | 5,597 | 4,366 | 8 |
| Replacement in this pull request | 9,971 | 0 | 0 |

I also made 6,000 random tool definitions with awkward shapes (nested unions, odd defaults, missing types).
The replacement gives the library's text for all 6,000. The published template does for 721, and fails on 220.

In the Jinja engine of transformers.js (`@huggingface/jinja` 0.5.13) the replacement gives the library's text for both sets too.
The published template stops with an error there on 19 of the real tools, all of them with a parameter named `items`.

**Where the published template differs** (a tool can be in several rows)

| Tools | Difference |
|---|---|
| 1,751 | A stray comma after a default: `count?: number, // default: 10,` where the library writes `// default: 10` |
| 1,377 | A tool description with more than one line: only the first line is a comment, the rest is bare text inside the namespace |
| 956 | An object parameter is written on one line, or as `object` if it has no properties, where the library writes an indented block. In 325 of these tools a description of one of its properties is lost |
| 766 | A tool with no parameters: `() => any` where the library writes `(_: {\n}) => any` |
| 456 | An array whose item type is longer than 50 characters, or that has no `items`, is written as `any[]` |
| 138 | An array of allowed strings is written without its values, nearly always as `string[]` |
| 62 | Only other differences |
| 8 | The template raises `TypeError` (a default that is not a string next to an enum) |

Example:

```json
{"name": "search", "description": "Search the index.\nReturns the best matches.",
 "parameters": {"type": "object", "properties": {
   "limit": {"type": "integer", "description": "Max results.", "default": 10},
   "filters": {"type": "array", "description": "Filters to apply.", "items": {
     "type": "object", "required": ["field"], "properties": {
       "field": {"type": "string", "description": "Column name."},
       "op": {"type": "string", "enum": ["eq", "gt"]}}}}}}}
```

Published template:

```
// Search the index.
Returns the best matches.
type search = (_: {
// Max results.
limit?: number, // default: 10,
// Filters to apply.
filters?: any[],
}) => any;
```

openai-harmony, and the replacement:

```
// Search the index.
// Returns the best matches.
type search = (_: {
// Max results.
limit?: number, // default: 10
// Filters to apply.
filters?: {
    // Column name.
    field: string,
    op?: "eq" | "gt",
    }[],
}) => any;
```

**What this costs**

For each tool I changed one fact at a time (a type, an allowed value, a description, a parameter name,
whether it is required, a reference) and rendered again. If the prompt does not change, the model is never shown that fact.

- Published template: 1,068 of 9,971 tools (10.7%) fail or lose at least one such fact.
- Replacement: 432 (4.3%), the same tools for which openai-harmony itself loses one (see the note at the end).

**The change**

The two macros that write tool definitions, `render_typescript_type` and `render_tool_namespace`, are replaced, with three small helper macros beside them.
They are a port of `json_schema_to_typescript` and `template_tools_section` from `src/encoding.rs`.
Nothing else in the file is touched.

The earlier file, in the gpt-oss-120b pull request, gives the same prompts for these 9,971 tools in Python. But it stops with an error in transformers.js on 19 of them and, going by llama.cpp's source, on most of them in llama.cpp builds between 17 January and 21 October 2026. Both are fixed here.

**What I did not do**

- I did not run the model. This shows what the model is given, not how its answers change.
- I compared tool definitions only. The rest of the prompt has known differences too, for example #218 here, and this change does not touch them.
- I did not run llama.cpp itself. A Python port of its template engine, in the repository below, gives the library's text for all 9,971 tools. llama.cpp fills in an empty schema when a tool is sent without `parameters`, so such a tool prints `(_: any) => any` there.
- `const` is not counted above, and the library does not write it. Counting it, 449 tools lose a fact instead of 432.
- Floating point defaults in exponent form (`1e-05`) and whole numbers beyond 64 bits may print differently from Rust. None of the 9,971 tools has one.

Earlier reports of single pieces: #116 here (types nested in arrays, August 2025, open)
and https://huggingface.co/openai/gpt-oss-120b/discussions/169 (a null tool description, December 2025).

Note: the library itself writes `any` for `anyOf` and `$ref`, which is where most of the remaining 432 come from. The rest are mainly `enum` on numbers, descriptions of list items, `allOf` and `oneOf`.
The first part is reported separately: https://github.com/openai/harmony/issues/173. This pull request copies the library as it is.

Everything needed to check this (scripts, both files, the per-tool results) is in https://github.com/Kapersky1337/toolcall-fidelity.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
