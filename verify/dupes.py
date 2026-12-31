import sys,json,re,collections,hashlib,statistics
R=sys.argv[1]; sys.path.insert(0,R+"/verify")
from verify import load
P={n:p for n,p,_ in load()}
M={r["name"]:r for r in map(json.loads,open(R+"/verify/results.jsonl"))}
C={n:r for n,r in M.items() if not n.startswith("live/")}
coll=lambda r:any(c.get("collides_with") is not None for st in(r.get("arguments")or{}).values() for c in st.values())
hid=lambda k:(lambda r:"schema" in r and r["schema"][k].get("visible") is False)
src={n:open(P[n],encoding="utf-8").read() for n in C}
# shingle clustering: jaccard over 6-token shingles, single link
sh={n:{hash(tuple(w[i:i+6])) for w in [re.findall(r"\w+|[^\w\s]",s)] for i in range(max(1,len(w)-5))} for n,s in src.items()}
def clusters(ns,th):
    ns=list(ns);out=[]
    for n in ns:
        # greedy leader clustering (no chaining)
        for c in out:
            a,b=sh[n],sh[c[0]]
            if len(a&b)>=th*len(a|b): c.append(n);break
        else: out.append([n])
    return sorted(out,key=len,reverse=True)
def rep(label,ns,denom):
    d=[C[n]["downloads"] or 0 for n in ns]
    print(f"\n{label}: {len(ns)} of {len(denom)}; downloads: null/0 {sum(x==0 for x in d)}, <1000 {sum(x<1000 for x in d)}, median {statistics.median(d) if d else 0}, share of group's downloads {sum(d)/max(1,sum(C[n]['downloads'] or 0 for n in denom)):.0%}")
    for th in(.8,.5):
        k=clusters(ns,th); print("  clusters at jaccard",th,":",len(k),"of",len(clusters(denom,th)),"| biggest",[(len(c),c[0]) for c in k[:4]])
H=[n for n,r in C.items() if r.get("arguments")]; Tl=[n for n,r in C.items() if "schema" in r]
co=[n for n in H if coll(C[n])]
rep("collide any",co,H)
for k in["pydantic_optional_type","ref_enum_values","enum","nested_description","default"]: rep("hide "+k,[n for n in Tl if hid(k)(C[n])],Tl)
rep("all corpus",list(C),list(C))
x=[n for n in co if re.search(r"<parameter=",src[n])]; y=[n for n in co if "arg_value" in src[n]]
print("\ncolliders with <parameter= :",len(x),"; <arg_value> :",len(y),"; other:",[n for n in co if n not in x and n not in y])
print("colliders top downloads",sorted(((C[n]["downloads"] or 0,n) for n in co),reverse=True)[:12])
print("opt-type hiders top downloads",sorted(((C[n]["downloads"] or 0,n) for n in Tl if hid("pydantic_optional_type")(C[n])),reverse=True)[:12])
print("opt-type hiders all:",[n for n in Tl if hid("pydantic_optional_type")(C[n])])
sa=lambda n:(C[n]["args_as_string"]["history_shape"] is not None)
print("colliders that accept JSON-string args:",sum(map(sa,co)),"; non-colliders:",sum(sa(n) for n in H if n not in co))
pc=collections.Counter(tuple(p for p in["null","true","false","int","float","object","array"] if any(C[n]["arguments"][s][p].get("collides_with") is not None for s in("types","types_anyof"))) for n in co);print("pair patterns",pc)
print("spelling",collections.Counter((p,c["collides_with"]) for n in co for p,c in C[n]["arguments"]["types_anyof"].items() if c.get("collides_with") is not None))
print("types-vs-anyof differ",[n for n in co if C[n]["arguments"]["types"]!=C[n]["arguments"]["types_anyof"]])
print("arg errors",[(n,p,c["error"]) for n in H for p,c in C[n]["arguments"]["types"].items() if "error" in c][:12])
print("schema errors",[(n,p,c["error"]) for n in Tl for p,c in C[n]["schema"].items() if p[0]!="_" and "error" in c])
