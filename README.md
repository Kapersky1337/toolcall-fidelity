# What a model is shown of a tool

When you give an open model a tool, a small text file (the chat template) turns the tool's definition into the prompt.
This project measures how much of the definition survives that step, on real tools, and fixes the two files where the gap is the publisher's own: OpenAI's gpt-oss and Google's Gemma 4.

State as of 31 Dec 2026. Built with Claude Code. Every number below comes from a script in this repository and can be run again.

## Filed on 31 Dec 2026

| Where | What |
|---|---|
| [openai/harmony issue 173](https://github.com/openai/harmony/issues/173) | The library writes `any` for `anyOf` and `$ref` parameters |
| [openai/gpt-oss-120b pull request 240](https://huggingface.co/openai/gpt-oss-120b/discussions/240) | Replacement `chat_template.jinja` that matches the library on all 9,971 tools |
| [google/gemma-4-31B-it pull request 164](https://huggingface.co/google/gemma-4-31B-it/discussions/164) | Patched `format_parameters` for `anyOf`, `$ref` and type lists |

The text of each is in `reports/`. No pull request was opened on gpt-oss-20b or the other four Gemma 4 sizes; the patched files for them are in `fixes/`.

## Results

### 1. OpenAI's template does not match OpenAI's library

9,971 real tool definitions from 289 published MCP servers, each rendered by the published gpt-oss `chat_template.jinja` and by OpenAI's `openai-harmony` library, comparing the tool definition text.

| | Same text as the library | Different | Template fails |
|---|---|---|---|
| Published template | 5,597 | 4,366 | 8 |
| `fixes/gptoss/chat_template.parity.jinja` | 9,971 | 0 | 0 |

Causes of the 4,374 (a tool can have several): a stray comma after a default (1,751), later lines of a tool description left outside the comment (1,377), nested descriptions missing (956), tools with no parameters (766), arrays written as `any[]` (432), 8 failures.

### 2. Tools that reach the model with part of their definition missing

Method: change one fact of a tool at a time (a type, an allowed value, a description, a parameter name, whether it is required, a reference) and render again. If the prompt does not change, the model is never shown that fact.

| Model file | Tools that fail or lose a fact | Share of 9,971 |
|---|---|---|
| OpenAI gpt-oss, published template | 1,068 | 10.7% |
| OpenAI `openai-harmony` library 0.0.8 | 429 | 4.3% |
| gpt-oss, `chat_template.parity.jinja` (copies the library) | 429 | 4.3% |
| gpt-oss, `chat_template.extended.jinja` (also shows `anyOf`, `$ref`) | 182 | 1.8% |
| Google Gemma 4, published (all five sizes) | 368 | 3.7% |
| Gemma 4, `fixes/gemma4/` | 7 | 0.1% |
| Cohere Command R+ (tool_use) | 4,545 (1,965 of them fail to render) | 45.6% |
| ByteDance Seed-OSS | 3,562 | 35.7% |
| GigaChat 3.1 | 488 | 4.9% |
| Qwen3.6, Hermes 4.3 (they print the JSON as given) | 0 | 0% |

Not counted above: `default` (18% of tools have one; Gemma 4, Cohere and Seed-OSS never show it) and limits such as `minimum` or `pattern` (20% of tools; gpt-oss shows none of them and Gemma 4 about 1 in 15).

### 3. Census of 786 published templates

- 358 show a past tool call's arguments. In 105 of them (about 40 distinct families) a typed value and its string look-alike, such as `null` and `"null"`, render to the same prompt when the schema allows both.
- 388 put tool definitions in the prompt. 39 of them (about 15 families) do not show the type of a Pydantic `Optional` parameter or the values of a `$ref` enum.

## The fixes

| File | What it is | Test on 9,971 real tools |
|---|---|---|
| `fixes/gemma4/chat_template.31B-26B-12B.jinja`, `chat_template.E4B-E2B.jinja` | Published file with one macro replaced | 9,525 prompts byte-identical, 446 changed (all longer), 0 failures, 368 lossy tools down to 7 |
| `fixes/gptoss/chat_template.parity.jinja` | Published file with two macros replaced by a port of the library's Rust code | Same text as the library on all 9,971 |
| `fixes/gptoss/chat_template.extended.jinja` | Parity plus `anyOf`, `$ref` into `$defs`, and `null` | Differs from the library on 347 tools, all of which use those shapes |

Each is built from the published file by a script (`make_fix.py`) that refuses to run if the published text has changed.

## How it was checked

- A second agent rebuilt the census from a written spec without reading these scripts: 16,640 of 16,681 cells agree, and all 41 differences are one template that fails in this Jinja version.
- The library was measured directly and through the parity template. Both give 429.
- Three mistakes in my own measurement were found and fixed before these numbers: integer against number counted as a hidden type, definitions that nothing points at counted as hidden, and a dropped `$ref` not counted at all.

## Limits

- No model was run. This is what the model is given, not how its answers change. That test is the obvious next step. `behaviour/run_gptoss.py` is written for it and has only been run against a stand-in, never a model.
- A template is not always what runs in production. Some servers render gpt-oss through the library, and some flatten `$ref` before the template sees it.
- The catalogue is npm servers (zod). Python servers (Pydantic) use `anyOf` and `$ref` more, so the Gemma 4 and library figures are likely low for them. Not measured.
- The census collision needs a schema that allows both types. With plain single-type schemas the prompts differ in all 105.
- Rendered with Python Jinja as used by `transformers` 5.24.0 only, not llama.cpp or transformers.js.
- Counts of templates include near-copies; family counts are in `verify/REPORT.md`.

## Run it again

```bash
PY=python3   # any Python with transformers 5.24 and jinja2
git clone https://github.com/WallisoftLabs/ChatLint _web/ChatLint   # the 786 templates, used at commit 61d730a
$PY -I scripts/sweep.py _web/ChatLint/chatlint/templates _web/ChatLint/chatlint/_index.json out/census.jsonl
$PY -I scripts/realtools.py _web/mcp-catalog/tools.jsonl out/x.jsonl label=path/to/template.jinja
$PY -I scripts/realsum.py out/x.jsonl
$PY -I fixes/compare.py _web/mcp-catalog/tools.jsonl published.jinja patched.jinja out/compare.json
$PY -I fixes/gptoss/dump_jinja.py _web/mcp-catalog/tools.jsonl template.jinja out/a.jsonl.gz
$PY -I fixes/gptoss/dump_harmony.py _web/mcp-catalog/tools.jsonl out/b.jsonl.gz   # needs openai-harmony 0.0.8
python3 -I fixes/gptoss/agree.py out/a.jsonl.gz out/b.jsonl.gz
```

## Where things are

- `scripts/` measurement, `spec/tests.json` the census tests as data, `verify/` the second agent's own code and report
- `fixes/` the patched files and how they are built, `reports/` the three reports for OpenAI and Google
- `out/` results (`out/fix/` for the fixes and the corrected measurements)
- `_web/live/` the published templates as downloaded on 31 Dec 2026, `_web/mcp-catalog/` the tool catalogue

## Sources and earlier work

- Templates: ChatLint by WallisoftLabs (Apache-2.0, commit 61d730a, not copied here), which tests other things (crashes, turn markers, injection) and was the reason this work narrowed to what it does not cover.
- Tools: `automatelab/mcp-servers-tool-catalog` on Hugging Face (CC-BY-4.0, revision bd2ded9, snapshot of 1 Dec 2026). `_web/mcp-catalog/tools.jsonl` is that dataset's tools table as JSON lines.
- Published templates in `_web/live/`: `openai/gpt-oss-120b`, `openai/gpt-oss-20b` and `google/gemma-4-*` on Hugging Face (all Apache-2.0).
- `openai/harmony` `src/encoding.rs` at commit abd677f, and `openai-harmony` 0.0.8.
- Earlier reports of single pieces: Gemma 4 discussion #89 (sigjhl, closed by its author), gpt-oss-20b pull request #116 (daohanlu, arrays), gpt-oss-120b discussions #69 and #169, harmony #166.

## Licence

Apache-2.0 for the code and the patched templates (the templates they are built from are Apache-2.0). The tool catalogue stays CC-BY-4.0 by AutomateLab.
