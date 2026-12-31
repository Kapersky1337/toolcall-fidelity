#!/usr/bin/env python
"""How often do two dumps give the same text? Usage: agree.py <a.jsonl.gz> <b.jsonl.gz> [n_examples]"""
import gzip
import json
import sys

a = [json.loads(l) for l in gzip.open(sys.argv[1], "rt", encoding="utf-8")]
b = [json.loads(l) for l in gzip.open(sys.argv[2], "rt", encoding="utf-8")]
n_ex = int(sys.argv[3]) if len(sys.argv) > 3 else 0
assert len(a) == len(b)
same = diff = ea = eb = 0
ex = []
for x, y in zip(a, b):
    if "error" in x:
        ea += 1
    if "error" in y:
        eb += 1
    if "error" in x or "error" in y:
        continue
    if x["ns"] == y["ns"]:
        same += 1
    else:
        diff += 1
        if len(ex) < n_ex:
            ex.append((x["i"], x["ns"], y["ns"]))
print(json.dumps({"tools": len(a), "same_text": same, "different_text": diff, "errors_a": ea, "errors_b": eb}))
for i, x, y in ex:
    print(f"\n----- tool {i}\n[A]\n{x[:900]}\n[B]\n{y[:900]}")
