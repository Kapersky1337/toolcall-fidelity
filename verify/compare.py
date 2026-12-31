import sys,json,collections
root=sys.argv[1]
M={r["name"]:r for r in map(json.loads,open(root+"/verify/results.jsonl"))}
T=[json.loads(l) for l in open(root+"/out/census.jsonl")]
print("their rows",len(T),"keys",collections.Counter(k for r in T for k in r))
print(json.dumps({k:v for k,v in T[0].items() if k not in("schema","arguments")})[:600]); 
print("names only theirs",set(r["name"] for r in T)-set(M),"only mine",[n for n in M if n not in {r["name"] for r in T}])
ag=collections.Counter();dis=[]
def cmp(n,test,a,b):
    g="arguments" if test.startswith("arg") else "schema" if test.startswith("schema.") else test
    if a==b: ag[g,"agree"]+=1
    else: ag[g,"DISAGREE"]+=1;dis.append((n,test,a,b))
def ca(c): return "MISSING" if c is None else "ERR" if c.get("error") else c.get("collides_with")
def cs(c): return "MISSING" if c is None else "ERR" if c.get("error") else c.get("visible")
for r in T:
    m=M[r["name"]];n=r["name"]
    def sh(x): return None if not x else x if isinstance(x,str) else tuple(str(x.get(k)) for k in("content","id","result"))
    cmp(n,"history_applicable",bool(r.get("history_shape")),bool(m.get("history_shape")))
    if r.get("history_shape"):
        cmp(n,"history_shape",sh(r["history_shape"]),sh(m["history_shape"]))
    for st in("types","types_anyof"):
        a=(r.get("arguments")or{}).get(st)or{};b=(m.get("arguments")or{}).get(st)or{}
        for p in sorted(set(a)|set(b)): cmp(n,f"arg.{st}.{p}",ca(a.get(p)),ca(b.get(p)))
    a=r.get("schema")or{};b=m.get("schema")or{}
    cmp(n,"tool_rendering",bool(a),bool(b))
    for k in sorted(k for k in set(a)|set(b) if k[0]!="_"): cmp(n,"schema."+k,cs(a.get(k)),cs(b.get(k)))
for k,v in sorted(ag.items()):print(k,v)
print("DISAGREEMENTS (template,test,theirs,mine)",len(dis))
for d in dis[:200]:print(d)
json.dump(dis,open(root+"/verify/disagreements.json","w"),indent=1)
