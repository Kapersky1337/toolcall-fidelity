Filed 31 Dec 2026: https://huggingface.co/openai/gpt-oss-120b/discussions/240
The published template of openai/gpt-oss-20b is the same file, byte for byte. No pull request was opened there.

---

**Title:** chat_template.jinja writes tool definitions differently from openai-harmony for 44% of real tools; replacement that matches on all of them

In discussion #69 the answer was that the template follows the output of Harmony, and to report any place where the two differ.
I compared them at scale. They differ often, always in the tool definitions.

**What I compared**

9,971 real tool definitions from 289 published MCP servers (the `automatelab/mcp-servers-tool-catalog` dataset).
Each tool was rendered once with the published `chat_template.jinja` (through `transformers` 5.24.0)
and once with `openai-harmony` 0.0.8, and I compared the `namespace functions { ... }` text.

| | Same text as openai-harmony | Different | Template fails |
|---|---|---|---|
| Published template | 5,597 | 4,366 | 8 |
| Replacement in this pull request | 9,971 | 0 | 0 |

**Where the published template differs** (a tool can be in several rows)

| Tools | Difference |
|---|---|
| 1,751 | A stray comma after a default: `count?: number, // default: 10,` where the library writes `// default: 10` |
| 1,377 | A tool description with more than one line: only the first line is a comment, the rest is bare text inside the namespace |
| 956 | A nested object: its properties have no descriptions |
| 766 | A tool with no parameters: `() => any` where the library writes `(_: {\n}) => any` |
| 432 | An array of objects, or of a long union, is written as `any[]` |
| 8 | The template raises `TypeError` (a default that is not a string next to an enum) |

Example. Published template:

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
- Replacement: 429 (4.3%), which is exactly what openai-harmony itself loses (see the note at the end).

**The change**

The two macros that write tool definitions, `render_typescript_type` and `render_tool_namespace`, are replaced, with three small helper macros beside them.
They are now a line-for-line port of `json_schema_to_typescript` and `template_tools_section` from `src/encoding.rs`.
Nothing else in the file is touched.

**What I did not do**

- I did not run the model. This shows what the model is given, not how its answers change.
- I compared tool definitions only, not the rest of the prompt.
- Tested with Python Jinja as used by `transformers` 5.24.0, not with llama.cpp or transformers.js.
- Floating point defaults in exponent form (`1e-05`) may print differently from Rust. None of the 9,971 tools has one.

Earlier reports of single pieces: https://huggingface.co/openai/gpt-oss-20b/discussions/116 (types nested in arrays, August 2025, open)
and #169 here (a null tool description, December 2025).

Note: the library itself writes `any` for `anyOf` and `$ref`, which is where the remaining 429 come from.
That is reported separately: https://github.com/openai/harmony/issues/173. This pull request copies the library as it is.

The `chat_template.jinja` of openai/gpt-oss-20b is byte-identical to this one, so the same file applies there. I can open the same pull request on that repository if you want it.

Everything needed to check this (scripts, both files, the per-tool results) is in https://github.com/Kapersky1337/toolcall-fidelity.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
