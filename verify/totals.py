import sys,json,collections
R=[json.loads(l) for l in open(sys.argv[1]+"/verify/results.jsonl")]
C=[r for r in R if not r["name"].startswith("live/")]
print("corpus",len(C),"compile errors",[(r["name"],r["compile_error"]) for r in C if "compile_error" in r],"sha mismatch",sum(1 for r in C if not r.get("sha_ok",1)))
print("docs=None changes schema:",[r["name"] for r in R if r.get("documents_none_changes_schema")])
def summ(rows,key=lambda r:r.get("arguments") or {}):
    h=[r for r in rows if key(r)]; print(" with history",len(h))
    anyc=set()
    for p in ["null","true","false","int","float","object","array"]:
        s={st:{r["name"] for r in h if key(r)[st][p].get("collides_with") is not None} for st in("types","types_anyof")}
        er=sum("error" in key(r)[st][p] for r in h for st in s); se=sum("spelling_error" in key(r)[st][p] for r in h for st in s)
        u=s["types"]|s["types_anyof"]; anyc|=u
        print("  ",p,"types",len(s["types"]),"anyof",len(s["types_anyof"]),"either",len(u),"both",len(s["types"]&s["types_anyof"]),"err",er,"spellerr",se)
    print("  any pair",len(anyc))
print("DICT ARGS");summ(C)
print("STRING ARGS");summ(C,lambda r:(r.get("args_as_string")or{}).get("arguments")or{})
t=[r for r in C if "schema" in r];print("tool-rendering",len(t),"fallback",sum(r["schema"]["_fallback"] for r in t))
for k in [k for k in t[0]["schema"] if k[0]!="_"]:
    c=collections.Counter("ERR" if "error" in r["schema"][k] else "vis" if r["schema"][k]["visible"] else "HID" for r in t);print("  ",k,dict(c))
print("LIVE")
for r in R:
    if r["name"].startswith("live/"):print(r["name"],r["history_shape"],{s:{p:c.get("collides_with",c.get("error")) for p,c in v.items()} for s,v in r["arguments"].items()},"HIDDEN:",[k for k,v in r.get("schema",{}).items() if k[0]!="_" and not v.get("visible")])
