# Independent check of the chat-template census

31 Dec 2026. Own code (`verify.py`), written from `spec/tests.json` only. `scripts/` was never opened. My results were saved and hashed (`results.sha256`) before `out/census.jsonl` was read. No live model or serving stack was run.

## Verdict

The numbers reproduce. 16,640 of 16,681 compared cells agree. All 41 disagreements come from one template and one cause: transformers 5.24.0 replaces Jinja's `dict` global, my plain-Jinja renderer does not. Their value is right for that transformers version. The weak points are in what the numbers are said to mean, not in the arithmetic.

## Totals

| Corpus of 786 | Mine (plain Jinja) | Theirs (transformers 5.24.0) |
|---|---|---|
| Show arguments in history | 359 | 358 |
| Collide on at least one type pair, either schema style | 105 | 105 |
| Collide on `null`, either style | 104 | 104 |
| Tool-rendering | 389 | 388 |
| Hide `pydantic_optional_type` | 40 (+1 error) | 39 (+1 error) |
| Hide `ref_enum_values` | 40 (+1 error) | 39 (+1 error) |
| Hide `enum` | 5 | 5 |
| Hide `nested_description` | 16 (+1 error) | 16 (+1 error) |
| Hide `default` | 22 | 22 |

By pair, either style: null 104, true 105, false 105, int 105, float 105, object 104, array 104. With `types` alone every figure is 2 lower: the two IQuest templates crash on a type list, and collide only under `anyOf`.
Every template compiled; every corpus file matches its index sha256; passing `documents=None` as transformers does changed no schema result.

Live files: none of the 7 collide on any pair. All 7 hide `pydantic_optional_type` and `ref_enum_values`. Gemma also hides `default`. gpt-oss shows `default` but hides `nested_description`, `array_items_description` and `array_items_enum`. The census has no rows for the live files, so there was nothing to compare there.

## Agreement

| Part | Agree | Disagree |
|---|---|---|
| History shape applicable | 785 | 1 |
| Which shape was picked | 358 | 0 |
| Argument cells (including which spelling) | 5,012 | 14 |
| Tool-rendering | 785 | 1 |
| Schema cells | 9,700 | 25 |
| Total | 16,640 | 41 |

**Not checked:** the census also has `arguments.space` and `arguments.falsy` results. They are not in `spec/tests.json`, so I did not recompute them. Treat any claim based on them as unverified.

## Every disagreement

All 41 are `ai-sage-GigaChat3.1-Audio-10B-A1.8B` (full cell list in `disagreements.json`).

- Theirs: no history, not tool-rendering (every render raises an error). Mine: renders, no collisions, tool-rendering, hides 9 of 25 schema tests, `pydantic_optional_type` and `ref_enum_values` among them.
- Cause: the template calls `dict.from_keys(...)`, which is not a real Python method. In plain Jinja the failed attribute lookup falls back to `dict['from_keys']`, which Python turns into a callable generic alias, so it works by accident. transformers 5.24.0 swaps `dict` for its own `TemplateDict`, which has no such fallback, so the template crashes whenever tools are given.
- Ruling: renderer difference. Theirs is right for transformers 5.24.0. Mine is right for any renderer that leaves Jinja's own `dict` in place. State the transformers version beside the counts. The crash itself is a real break for that model (119,401 downloads in the index).

## Hand checks

**Null collisions, 8 templates, seed 7.** In all 8 the two whole prompts are byte-identical.

| Template | null equals the string | Text around the argument |
|---|---|---|
| arcee-ai-Trinity-Large-Thinking | `None` | `<parameter=f01>\nNone\n</parameter>` |
| NVIDIA-Nemotron-3-Nano-30B-A3B-BF16 | `None` | same |
| internlm-Intern-S2-Preview-397B | `None` | same |
| tencent-Hy3 | `null` | `<arg_value:opensource>null</arg_value:opensource>` |
| IQuestLab-IQuest-Coder-V1-40B-Loop-Thinking | `null`, `anyOf` only | `<parameter=f01>\nnull\n</parameter>` |
| InternScience-Agents-A1-4B | `None` | `<parameter=f01>\nNone\n</parameter>` |
| openbmb-MiniCPM-V-4.6 | `None` | same |
| Kwaipilot-KAT-Dev | `None` | same |

The 60-character excerpts are in `hand.txt`.

**Gemma 4 (31B and E4B, same output).**
- Optional integer: `limit:{description:<|"|>Max results.<|"|>,type:<|"|><|"|>}`. Optional string: exactly the same. The type is an empty string. The model is NOT told the type, nor that null is allowed.
- `$ref` enum: `mode:{description:<|"|>The mode.<|"|>,type:<|"|><|"|>}`. The model is NOT told the type or the allowed values.
- With the reference inlined first, the enum values and `STRING` both appear. With `{"type":"integer","nullable":true}` it prints `nullable:true,type:INTEGER`.

**gpt-oss (120b).**
- Optional integer and optional string both give `limit?: any, // default: null`. NOT told the type; it is told the parameter is optional with default null.
- `$ref` enum gives `mode?: any`. NOT told the values. Inlined, it gives `mode?: "zqsentinel7" | "other"`. `["integer","null"]` gives `integer | null`.

**File identity.** Confirmed: five Gemma files are two distinct files (12B, 26B-A4B, 31B = `ae53464b...`; E2B, E4B = `0a2c8073...`). The two gpt-oss files are identical (`a4c9919c...`). Corpus entries `google-gemma-4-26B-A4B-it`, `google-gemma-4-E4B-it` and `openai-gpt-oss-120b` are byte-equal to live files, so live and corpus results are not separate evidence.

## Method weaknesses, most important first

Points marked (memory) are what I recall of serving software; they were not checked here and must be before publishing.

1. **The template is not always what production runs.** The tests render the Jinja file. Servers may pre-process schemas or bypass Jinja. In particular, vLLM serves gpt-oss through OpenAI's harmony library, not this template (memory). So "gpt-oss hides X" is proven for the template only. Clients can also flatten schemas: inlining `$ref` restores the enum in 35 of my 40 hiders, and collapsing the optional to a plain type restores the type in all 40.
2. **A collision needs an ambiguous schema, and the test always supplies one.** Every pair uses a union of string and the other type. With a plain schema (`integer` with 42 against `string` with "42") the whole prompt differs in 105 of 105, because the tool definition settles it. The honest claim is "ambiguous when a parameter may be a string or something else". No measure of how common such parameters are is given here.
3. **The collision is mostly the model's own output format, not a history-rendering slip.** 65 of 105 use `<parameter=...>` and 31 use `<arg_value>`, with values written raw. A model writing in that format cannot mark the difference either, so the parser must guess from the schema. Equal text does mean the model cannot tell from that prompt (same text, same tokens). It does not show any drop in task success; no model was run.
4. **Counts are inflated by copies.** The corpus removes only exact duplicates. Grouping by text similarity (6-token shingles, Jaccard 0.8 / 0.5): colliders 105 become 42 / 27 groups; optional-type hiders 40 become 15 / 12; the corpus 786 becomes 495 / 343. One group alone holds 27 colliders. Similarity groups are my own rough measure.
5. **The tests are not separate findings.** 104 of 105 colliders collide on all seven pairs, so that is one property, not seven. The templates hiding `pydantic_optional_type` and those hiding `ref_enum_values` are the same set: one property too (the template reads `type` and ignores the rest).
6. **Small repos weigh as much as large ones.** 42 of 105 colliders and 23 of 40 optional-type hiders have under 1,000 downloads or none recorded; the hiders' median is 304. In the other direction, both groups hold about 23% of their denominator's downloads, mostly from a few names (Qwen3.6, Gemma 4 26B). Say both.
7. **Arguments as dict or JSON string.** The spec passes a dict. The OpenAI wire format is a JSON string, which vLLM and similar parse to a dict first (memory). If a caller passes the string straight through, only 7 of the 105 colliders render the argument at all, and none collide. The claim holds only for the parsed-dict path.
8. **The denominator matters.** 105 of 786 is 13%; 105 of the 358 that show arguments is 29%. "Not applicable" also includes templates the 12 shapes could not drive: 30 mention `tool_calls` and 20 mention tools without qualifying.
9. **"Visible" is a low bar, "hidden" is narrow.** Visible means the string appears somewhere, even as a Python-style list (Gemma prints `['INTEGER', 'NULL']`). Hidden means absent from the prompt; descriptions, defaults or constrained decoding may still carry or enforce the information.
10. **Null spelling depends on the engine.** 54 templates print Python's `None`. Non-Python Jinja engines such as llama.cpp's may print another word, so the exact spelling is not universal.

## Suggested wording

"In transformers 5.24.0, 105 of the 358 templates that show past tool arguments render a typed value and its string look-alike identically when the schema allows both (about 40 distinct template families)." And: "Google's Gemma 4 and OpenAI's gpt-oss templates, rendered as published, do not show the type of a Pydantic `Optional` parameter or the values of a `$ref` enum."

## Files

`verify.py`, `results.jsonl`, `totals.py` / `totals.txt`, `compare.py`, `disagreements.json`, `hand.py` / `hand.txt`, `hand2.py` / `hand2.txt`, `dupes.py` / `dupes.txt`.
