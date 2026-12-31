#!/usr/bin/env python
"""Summarise realtools output. Usage: realsum.py out/fix/realtools_gptoss_fix.jsonl _web/mcp-catalog/tools.jsonl
A server is an npm package: 361 of them. `server` in the results is a short name that several packages share."""
import json, sys, collections
rows=[json.loads(l) for l in open(sys.argv[1])]
package=[json.loads(l)['package'] for l in open(sys.argv[2],encoding='utf-8')]
labels=list(rows[0]['t'].keys())
CORE=("type","enum","description","property","required","reference")
print(f"tools {len(rows)}, servers {len({package[r['i']] for r in rows})}, truncated {sum(r['truncated'] for r in rows)}, tools with no parameters facts {sum(r['facts']==0 for r in rows)}")
out={}
for lab in labels:
    crash=sum('crash' in r['t'][lab] for r in rows)
    ok=[r for r in rows if 'crash' not in r['t'][lab]]
    cats=collections.Counter(); tot=collections.Counter(); tools_hit=collections.Counter()
    core_tools=0; any_tools=0; servers_core=set(); mutcrash=0
    for r in ok:
        t=r['t'][lab]; mutcrash+=t['mut_crash']
        for c,n in t['total'].items(): tot[c]+=n
        for c,n in t['hidden'].items():
            cats[c]+=n; tools_hit[c]+=1
        if any(c in t['hidden'] for c in CORE): core_tools+=1; servers_core.add(package[r['i']])
        if t['hidden']: any_tools+=1
    print(f"\n== {lab}: rendered {len(ok)}, crashed on {crash} tools, mutation crashes {mutcrash}")
    print(f"   tools with a CORE fact hidden (type/enum/description/parameter/required/reference): {core_tools} = {100*core_tools/len(rows):.1f}% of all tools; from {len(servers_core)} servers")
    print(f"   tools with ANY fact hidden: {any_tools} = {100*any_tools/len(rows):.1f}%   unusable or lossy (crash + core): {100*(crash+core_tools)/len(rows):.1f}%")
    for c in ("type","enum","description","property","required","reference","default","constraint"):
        if tot[c]: print(f"     {c:12s} facts hidden {cats[c]:6d} / {tot[c]:6d} = {100*cats[c]/tot[c]:5.1f}%   tools affected {tools_hit[c]:5d} ({100*tools_hit[c]/len(rows):.1f}%)")
    out[lab]={"rendered":len(ok),"crashed":crash,"core_tools":core_tools,"any_tools":any_tools,"servers_core":len(servers_core),
              "by_cat":{c:{"hidden":cats[c],"total":tot[c],"tools":tools_hit[c]} for c in tot}}
json.dump({"tools":len(rows),"servers":len({package[r['i']] for r in rows}),"templates":out}, open(sys.argv[1].replace('.jsonl','_summary.json'),'w'), indent=1)
