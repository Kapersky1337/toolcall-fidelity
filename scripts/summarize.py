#!/usr/bin/env python
"""Summarise out/census.jsonl. Usage: summarize.py out/census.jsonl"""
import json, sys, collections
recs=[json.loads(l) for l in open(sys.argv[1])]
N=len(recs); R=sum(r["repos"] for r in recs)
print(f"templates {N}, repos {R}")
print("compile errors:", sum('compile_error' in r for r in recs))
hist=[r for r in recs if r.get("history_shape")]
print(f"\n== ARGUMENTS: templates that show a tool call's argument in the history: {len(hist)} ({sum(r['repos'] for r in hist)} repos)")
print("shape used:", collections.Counter(json.dumps(r['history_shape'],sort_keys=True) for r in hist).most_common(6))
nohist=[r for r in recs if not r.get("history_shape") and 'compile_error' not in r]
print("no usable history shape:", len(nohist), "of which mention tool_calls:", sum(r['mentions_tool_calls'] for r in nohist))
def cnt(pred, pool):
    sel=[r for r in pool if pred(r)]
    return len(sel), sum(r['repos'] for r in sel), sel
for key in ("types","types_anyof"):
    print(f"\n-- {key}: string indistinguishable from value")
    for name in ["null","true","false","int","float","object","array"]:
        c,rp,_=cnt(lambda r: r['arguments'][key][name].get('collides_with') is not None, hist)
        e=sum('error' in r['arguments'][key][name] for r in hist)
        sp=collections.Counter(r['arguments'][key][name].get('collides_with') for r in hist if r['arguments'][key][name].get('collides_with') is not None)
        print(f"  {name:7s} {c:4d} templates ({rp:5d} repos)  errors {e:3d}  spellings {dict(sp)}")
    c,rp,sel=cnt(lambda r: any(v.get('collides_with') is not None for v in r['arguments'][key].values()), hist)
    print(f"  ANY     {c:4d} templates ({rp:5d} repos) of {len(hist)}")
any_t=lambda r: any(v.get('collides_with') is not None for k in ('types','types_anyof') for v in r['arguments'][k].values())
c,rp,coll=cnt(any_t,hist)
print(f"\nANY type collision (either schema style): {c} templates, {rp} repos")
print("\n-- whitespace")
for name in ["lead_space","trail_space","lead_newline","trail_newline"]:
    c,rp,_=cnt(lambda r: r['arguments']['space'][name].get('same') is True, hist)
    print(f"  {name:14s} {c:4d} templates ({rp:5d} repos)")
c,rp,ws=cnt(lambda r: any(v.get('same') is True for v in r['arguments']['space'].values()), hist)
print(f"  ANY            {c:4d} templates ({rp:5d} repos)")
print("\n-- falsy")
for name in ["empty_vs_null","zero_vs_null","false_vs_null","zero_vs_false"]:
    c,rp,_=cnt(lambda r: r['arguments']['falsy'][name].get('same') is True, hist)
    e=sum('error' in r['arguments']['falsy'][name] for r in hist)
    print(f"  {name:14s} {c:4d} templates ({rp:5d} repos) errors {e}")
c,rp,anyarg=cnt(lambda r: any_t(r) or any(v.get('same') is True for k in ('space','falsy') for v in r['arguments'][k].values()), hist)
print(f"\nANY argument-fidelity loss: {c} templates ({rp} repos) of {len(hist)} ({sum(r['repos'] for r in hist)} repos)")
sch=[r for r in recs if r.get("schema")]
print(f"\n== SCHEMA: templates that put tool definitions in the prompt: {len(sch)} ({sum(r['repos'] for r in sch)} repos)")
names=list(sch[0]['schema'].keys())
for name in names:
    inv=[r for r in sch if r['schema'][name].get('visible') is False]
    err=[r for r in sch if 'error' in r['schema'][name]]
    print(f"  {name:26s} hidden in {len(inv):4d} templates ({sum(r['repos'] for r in inv):5d} repos)   crash {len(err):3d} ({sum(r['repos'] for r in err):4d} repos)")
c,rp,anys=cnt(lambda r: any(v.get('visible') is False for k,v in r['schema'].items() if k!='function_description'), sch)
print(f"  ANY hidden: {c} templates ({rp} repos)")
core=["param_description","enum","required","type","nested_property_name","nested_description","array_items_enum","defs_ref_description","anyof_branch_description","default"]
c,rp,_=cnt(lambda r: any(r['schema'][k].get('visible') is False for k in core), sch)
print(f"  ANY of core ({','.join(core)}) hidden: {c} templates ({rp} repos)")
json.dump({"collide":[r['name'] for r in coll],"whitespace":[r['name'] for r in ws]},open(sys.argv[1].replace('census.jsonl','lists.json'),'w'))
