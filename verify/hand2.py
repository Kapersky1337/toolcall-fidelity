import sys,json,copy
R=sys.argv[1]; sys.path.insert(0,R+"/verify")
from verify import *
P={n:p for n,p,_ in load()}
n="live/openai_gpt-oss-120b"; _,t=compile_(P[n])
r=S["sentinel_tests"]["ref_enum_values"]; inl=copy.deepcopy(r); pr=inl[0]["function"]["parameters"]; pr["properties"]["mode"]={**pr.pop("$defs")["Mode"],"description":"The mode."}
for k,x in(("ref enum",r),("ref inlined",inl)):
    o=render(t,S["messages"],x,True)[0]; i=o.find("type lookup"); print("gpt-oss",k,repr(o[i:i+130]),"sentinel present:",SPEC["sentinel"] in o)
d=S["diff_tests"]["pydantic_optional_type"]
for n in P:
    if n.startswith("live/"):
        _,t=compile_(P[n]); a,b=(render(t,S["messages"],d[k],True)[0] for k in"ab"); print(n,"optional int/str prompts identical:",a==b)
live={hashlib.sha256(open(P[n],"rb").read()).hexdigest():n for n in P if n.startswith("live/")}
print("corpus templates byte-equal to live:",[(q["name"],live[q["sha256"]]) for _,_,q in load() if q.get("sha256") in live])
# how many hiders recover when schema is pre-flattened
M=[json.loads(l) for l in open(R+"/verify/results.jsonl")]
def hidn(k): return [m["name"] for m in M if not m["name"].startswith("live/") and "schema" in m and m["schema"][k].get("visible") is False]
def vis(n,x):
    o=render(compile_(P[n])[1],S["messages"],x,True)[0]; return o is not None and SPEC["sentinel"] in o
h=hidn("ref_enum_values"); print("ref_enum hiders",len(h),"show the enum once $ref is inlined:",sum(vis(n,inl) for n in h),"still not:",[n for n in h if not vis(n,inl)])
h=hidn("pydantic_optional_type"); c=0; bad=[]
for n in h:
    q=[]
    for ty in("integer","string"):
        x=copy.deepcopy(d["a"]); x[0]["function"]["parameters"]["properties"]["limit"]={"type":ty,"description":"Max results."}; q.append(render(compile_(P[n])[1],S["messages"],x,True)[0])
    if q[0]!=q[1]: c+=1
    else: bad.append(n)
print("optional-type hiders",len(h),"show type if collapsed to plain type:",c,"not:",bad)
# collision without a union: schema says exactly string vs exactly the other type
co=[m for m in M if any(c.get("collides_with") is not None for s in (m.get("arguments")or{}).values() for c in s.values())]
