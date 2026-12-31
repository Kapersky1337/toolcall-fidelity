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
| [openai/gpt-oss-20b pull request 290](https://huggingface.co/openai/gpt-oss-20b/discussions/290) | The same as 240, corrected |
| google/gemma-4 pull requests: [26B-A4B 83](https://huggingface.co/google/gemma-4-26B-A4B-it/discussions/83), [12B 66](https://huggingface.co/google/gemma-4-12B-it/discussions/66), [E4B 71](https://huggingface.co/google/gemma-4-E4B-it/discussions/71), [E2B 60](https://huggingface.co/google/gemma-4-E2B-it/discussions/60) | The same as 164, corrected |

The text of each is in `reports/`. Issue 173 and pull requests 240 and 164 came first and have the faults listed under "Corrections since the first three reports". The other five carry the files that are in `fixes/` now.

## Results

### 1. OpenAI's template does not match OpenAI's library

9,971 real tool definitions from 361 published MCP servers (npm packages), each rendered by the published gpt-oss `chat_template.jinja` and by OpenAI's `openai-harmony` library, comparing the tool definition text.

| | Same text as the library | Different | Template fails |
|---|---|---|---|
| Published template | 5,597 | 4,366 | 8 |
| `fixes/gptoss/chat_template.parity.jinja` | 9,971 | 0 | 0 |

Causes of the 4,374 (a tool can have several, counted by `fixes/gptoss/differences.py`): a stray comma after a default (1,751), later lines of a tool description left outside the comment (1,377), object parameters written on one line or as `object` (956, of which 325 lose a description), tools with no parameters (766), arrays written as `any[]` (456), allowed values of a list lost (138), only other differences (62), failures (8).

### 2. Tools that reach the model with part of their definition missing

Method: change one fact of a tool at a time (a type, an allowed value, a description, a parameter name, whether it is required, a reference) and render again. If the prompt does not change, the model is never shown that fact.

| Model file | Tools that fail or lose a fact | Share of 9,971 |
|---|---|---|
| OpenAI gpt-oss, published template | 1,068 | 10.7% |
| OpenAI `openai-harmony` library 0.0.8 | 432 | 4.3% |
| gpt-oss, `chat_template.parity.jinja` (copies the library) | 432 | 4.3% |
| gpt-oss, `chat_template.extended.jinja` (also shows `anyOf`, `$ref`) | 194 | 1.9% |
| Google Gemma 4, published (all five sizes) | 369 | 3.7% |
| Gemma 4, `fixes/gemma4/` | 7 | 0.1% |
| Cohere Command R+ (tool_use) | 4,545 (1,965 of them fail to render) | 45.6% |
| ByteDance Seed-OSS | 3,562 | 35.7% |
| GigaChat 3.1 | 491 | 4.9% |
| Qwen3.6, Hermes 4.3 (they print the JSON as given) | 0 | 0% |

Not counted above: `default` (18% of tools have one; Gemma 4 shows it only inside a list's `items`, Cohere and Seed-OSS never) and limits such as `minimum` or `pattern` (20% of tools; gpt-oss shows none of them and Gemma 4 about 1 in 18).
`const`, a parameter with one allowed value, is not counted either. 44 tools have one. Counting it (`scripts/const_count.py`): Gemma 4 384 published and 25 patched, gpt-oss 1,072 published and 449 for the library and the parity template.

### 3. Census of 786 published templates

- 358 show a past tool call's arguments. In 105 of them (about 40 distinct families) a typed value and its string look-alike, such as `null` and `"null"`, render to the same prompt when the schema allows both.
- 388 put tool definitions in the prompt. 39 of them (about 15 families) do not show the type of a Pydantic `Optional` parameter or the values of a `$ref` enum.

### 4. The same files in other template engines

transformers.js: `fixes/transformers_js.html` renders every tool with `@huggingface/jinja` 0.5.13. gpt-oss is compared with the library's text, Gemma 4 with the prompt Python renders from the same file.

| File | Same | Different | Stops with an error |
|---|---|---|---|
| gpt-oss, published | 5,595 | 4,357 | 19 |
| gpt-oss, `chat_template.parity.jinja` | 9,971 | 0 | 0 |
| Gemma 4, published (all five sizes) | 9,262 | 0 | 709 |
| Gemma 4, `fixes/gemma4/` | 9,971 | 0 | 0 |

Causes of the 709: `upper` on a missing type (589), `upper` on a type list (118), `map('upper')` (2). The 19 are tools with a parameter named `items`.

llama.cpp: not run. `fixes/llama_cpp_port.py` is a Python port of the part of its engine these templates use, made from its source. In that port both gpt-oss files and both Gemma 4 files give the same prompt as Python Jinja for all 9,971 tools and for 6,000 random ones, with the rules llama.cpp had between 17 Jan and 21 Oct 2026 and with today's (the change matters here, see below).

## The fixes

| File | What it is | Test on 9,971 real tools |
|---|---|---|
| `fixes/gemma4/chat_template.31B-26B-12B.jinja`, `chat_template.E4B-E2B.jinja` | Published file with one macro replaced | 9,525 prompts byte-identical, 446 changed (all longer), 0 failures, 369 lossy tools down to 7 |
| `fixes/gptoss/chat_template.parity.jinja` | Published file with two macros replaced by a port of the library's Rust code | Same text as the library on all 9,971 |
| `fixes/gptoss/chat_template.extended.jinja` | Parity plus `anyOf`, `$ref` into `$defs`, and `null` | Differs from the library on 347 tools, all of which use those shapes |

Each is built from the published file by a script (`make_fix.py`) that refuses to run if the published text has changed.

## How it was checked

- A second agent rebuilt the census from a written spec without reading these scripts: 16,640 of 16,681 cells agree, and all 41 differences are one template that fails in this Jinja version.
- The library was measured directly and through the parity template. Both give the same 432 tools.
- 6,000 random tools with shapes the catalogue does not have (`fixes/random_tools.py`, seed 7): the gpt-oss replacement gives the library's text for all 6,000 (the published file for 721, and it fails on 220), in Python and in transformers.js.
- `fixes/gemma4/never_less.py` on the first 3,000 of them: every fact the published Gemma 4 file shows is still shown by the patched one. The published file shows 15,161 of 31,300 facts, the patched one 27,357.
- `fixes/gemma4/growth.py`: prompts grow by at most 10,279 characters on real tools. 30 objects that all refer to each other, used by 30 parameters, stop at about 170,000 characters. Rendering takes 0.4 ms for a tool instead of 0.1 ms, and 16 ms for 50 tools in one prompt instead of 3 ms.
- Three mistakes in my own measurement were found and fixed before anything was filed: integer against number counted as a hidden type, definitions that nothing points at counted as hidden, and a dropped `$ref` not counted at all.

## Corrections since the first three reports

Found by checking again after harmony issue 173 and pull requests 240 and 164 were opened. The texts and files there still have these faults.

- **Servers.** The catalogue covers 361 npm packages. 289 is the number of different short names. For the same reason 65 servers (Gemma 4) should be 79, and 76 (the library) should be 89.
- **Tools.** Only 80 facts were tried on each of the 156 tools that have more. With every fact tried, 368 became 369 (Gemma 4, published) and 429 became 432 (the library).
- **The gpt-oss file in pull request 240** stops with an error in transformers.js on 19 of the 9,971 tools. In llama.cpp builds between 17 Jan and 21 Oct 2026 it fails on 8,728 of them, going by the port: an attribute was called `values`, which was also a method there.
- **The Gemma 4 file in pull request 164** stops with an error in transformers.js on 580 of the 9,971 tools. In llama.cpp it never copies a definition in, going by the port, because the macro's arguments were passed by keyword. It also replaces a parameter's own `type` when a `$ref` or a one-branch union stands next to it, drops a description next to a reference in `items`, and drops `items` that point at an empty definition. No tool in the catalogue has one of those last three shapes, which is why they were missed.

## Limits

- No model was run. This is what the model is given, not how its answers change. That test is the obvious next step. `behaviour/run_gptoss.py` is written for it and has only been run against a stand-in, never a model.
- A template is not always what runs in production. Some servers render gpt-oss through the library, and some flatten `$ref` before the template sees it.
- The catalogue is npm servers (zod). Python servers (Pydantic) use `anyOf` and `$ref` more, so the Gemma 4 and library figures are likely low for them. Not measured.
- The census collision needs a schema that allows both types. With plain single-type schemas the prompts differ in all 105.
- Rendered with Python Jinja as used by `transformers` 5.24.0 and with `@huggingface/jinja` 0.5.13. llama.cpp itself was not run.
- A `$ref` inside a union with several branches, or past the limits of the Gemma 4 macro (3 deep, 100 in one tool), is shown as a pointer and its definition is not in the prompt.
- Counts of templates include near-copies; family counts are in `verify/REPORT.md`.

## Run it again

```bash
PY=python3   # any Python with transformers 5.24 and jinja2
git clone https://github.com/WallisoftLabs/ChatLint _web/ChatLint   # the 786 templates, used at commit 61d730a
$PY -I scripts/sweep.py _web/ChatLint/chatlint/templates _web/ChatLint/chatlint/_index.json out/census.jsonl
$PY -I scripts/realtools.py _web/mcp-catalog/tools.jsonl out/x.jsonl label=path/to/template.jinja
$PY -I scripts/realsum.py out/x.jsonl _web/mcp-catalog/tools.jsonl
$PY -I fixes/compare.py _web/mcp-catalog/tools.jsonl published.jinja patched.jinja out/compare.json
$PY -I fixes/gptoss/dump_jinja.py _web/mcp-catalog/tools.jsonl template.jinja out/a.jsonl.gz
$PY -I fixes/gptoss/dump_harmony.py _web/mcp-catalog/tools.jsonl out/b.jsonl.gz   # needs openai-harmony 0.0.8
python3 -I fixes/gptoss/agree.py out/a.jsonl.gz out/b.jsonl.gz
python3 -I fixes/gptoss/differences.py _web/mcp-catalog/tools.jsonl out/a.jsonl.gz out/b.jsonl.gz out/why.json
python3 -I fixes/random_tools.py 6000 7 out/random.jsonl   # random tools, usable in place of tools.jsonl above
$PY -I fixes/gemma4/never_less.py published.jinja patched.jinja out/random.jsonl
$PY -I fixes/gemma4/growth.py published.jinja patched.jinja _web/mcp-catalog/tools.jsonl
$PY -I fixes/llama_cpp_check.py _web/mcp-catalog/tools.jsonl template.jinja   # add --old for the rules of 17 Jan to 21 Oct 2026
python3 -m http.server 8899 --bind 127.0.0.1   # then open http://localhost:8899/fixes/transformers_js.html
```

## Where things are

- `scripts/` measurement, `spec/tests.json` the census tests as data, `verify/` the second agent's own code and report
- `fixes/` the patched files and how they are built, `reports/` the texts for OpenAI and Google
- `out/` results (`out/fix/` for the fixes and the corrected measurements)
- `_web/live/` the published templates as downloaded on 31 Dec 2026, `_web/mcp-catalog/` the tool catalogue

## Sources and earlier work

- Templates: ChatLint by WallisoftLabs (Apache-2.0, commit 61d730a, not copied here), which tests other things (crashes, turn markers, injection) and was the reason this work narrowed to what it does not cover.
- Tools: `automatelab/mcp-servers-tool-catalog` on Hugging Face (CC-BY-4.0, revision bd2ded9, snapshot of 1 Dec 2026). `_web/mcp-catalog/tools.jsonl` is that dataset's tools table as JSON lines.
- Published templates in `_web/live/`: `openai/gpt-oss-120b`, `openai/gpt-oss-20b` and `google/gemma-4-*` on Hugging Face (all Apache-2.0).
- `openai/harmony` `src/encoding.rs` at commit abd677f, and `openai-harmony` 0.0.8.
- Earlier reports of single pieces: Gemma 4 discussion #89 (sigjhl, closed by its author), gpt-oss-20b pull request #116 (daohanlu, arrays), gpt-oss-120b discussions #69 and #169, harmony #166.

## Licence

Apache-2.0 for the code and the patched templates (the templates they are built from are Apache-2.0). `fixes/llama_cpp_port.py` is ported from llama.cpp and stays under its MIT licence (`fixes/llama_cpp_port.LICENSE`). The tool catalogue stays CC-BY-4.0 by AutomateLab.
