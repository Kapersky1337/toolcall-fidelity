Filed 31 Dec 2026: https://github.com/openai/harmony/issues/173

---

**Title:** `anyOf` and `$ref` parameters are rendered as `any` (429 of 9,971 real tools lose part of their definition)

**What happens**

`json_schema_to_typescript` in `src/encoding.rs` handles `oneOf`, a `type` list and a plain `type`.
A schema with none of these falls through to `"any"`. That covers two very common shapes:

- `anyOf`, which is what Pydantic writes for `Optional[int]` and what zod writes for a union
- `$ref`, which is what Pydantic writes for an Enum or a nested model

The type `"null"` also becomes `any`, so `oneOf: [{"type": "string"}, {"type": "null"}]` reads `string | any`.

```python
from pydantic import BaseModel
from enum import Enum
from typing import Optional

class Mode(str, Enum):
    fast = "fast"
    deep = "deep"

class Search(BaseModel):
    query: str
    limit: Optional[int] = None
    mode: Mode = Mode.fast
```

`Search.model_json_schema()` rendered by openai-harmony 0.0.8:

```
type search = (_: {
// Query
//
query: string,
// Limit
//
limit?: any, // default: null
mode?: any, // default: "fast"
}) => any;
```

The model is not told that `limit` is a number or that `mode` has two allowed values.

**How often**

I rendered 9,971 real tool definitions from 289 published MCP servers
(the `automatelab/mcp-servers-tool-catalog` dataset) through the library.
For each tool I changed one fact at a time (a type, an allowed value, a description, a parameter name,
whether it is required, a reference) and rendered again. If the output does not change, the model is never shown that fact.

- 429 tools (4.3%), from 76 servers, lose at least one such fact.
- In that catalogue 3.8% of tools use `anyOf` and 1.1% use `$ref`. It is made of npm servers, where zod is the norm. Python servers built on Pydantic use both far more.

**A fix that I tested**

I have not written the Rust change. I tested it as a Jinja copy of this function
(first checked to give byte-identical output to the library on all 9,971 tools), then added three things:

1. `anyOf` is handled by the code that already handles `oneOf`.
2. `{"$ref": "#/$defs/Name"}` is replaced by that definition, never the same one twice on a path and at most 3 deep. A description or default written next to the `$ref` is kept.
3. The type `"null"` is written as `null`.

Result: 429 tools drop to 182. The output changes for 347 tools, all of which use one of those three shapes; the other 9,624 are byte-identical.
What is left is mostly `$ref` pointers into the same schema (zod writes `#/properties/a/items`) and `enum` on numbers.

With that change the example above reads:

```
type search = (_: {
// Query
//
query: string,
// Limit
//
// default: null
limit?:
 | number
 | null
,
// Mode
//
mode?: "fast" | "deep", // default: fast
}) => any;
```

**What I did not do**

- I did not run the model. This shows what the model is given, not how its answers change.
- The model has presumably never seen `anyOf` written this way in training, although it has presumably seen `oneOf` written this way, since that is what this library prints. Whether that helps is yours to judge.

I am glad to turn this into a pull request against `encoding.rs` with tests if you want it.
Related: #166 already covers the missing brackets in `"a" | "b"[]`.

Everything needed to check this (scripts, the Jinja copy, the per-tool results) is in https://github.com/Kapersky1337/toolcall-fidelity. The work was done with Claude Code, and every number above can be run again from that repository.
