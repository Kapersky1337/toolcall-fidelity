import sys,json,random,re,copy
R=sys.argv[1]; sys.path.insert(0,R+"/verify")
from verify import *
P={n:p for n,p,_ in load()}
M={r["name"]:r for r in map(json.loads,open(R+"/verify/results.jsonl"))}
T={r["name"]:r for r in map(json.loads,open(R+"/out/census.jsonl"))}
g="ai-sage-GigaChat3.1-Audio-10B-A1.8B"
print("== GigaChat theirs:",json.dumps(T[g].get("history_errors"))[:700],T[g].get("schema_error"),"| repo dl",T[g]["downloads"])
s=open(P[g]).read(); print([ (m.start(),s[max(0,m.start()-60):m.end()+60]) for m in re.finditer(r"generation *-?%|strftime|tojson\([^)]*\)|import|break|continue",s) if "add_gen" not in m.group()][:6])
_,t=compile_(P[g]); print("mine:",repr(render(t,S["messages"],S["sentinel_tests"]["function_description"],True)[0])[-900:])
print("\n== 8 null colliders seed 7")
names=[r["name"] for r in T.values() if any(((r.get("arguments")or{}).get(st)or{}).get("null",{}).get("collides_with") is not None for st in STYLES)]
print(len(names),"theirs either style")
for n in random.Random(7).sample(sorted(names),8):
    _,t=compile_(P[n]); sh=M[n]["history_shape"]
    for st in STYLES:
        sp=T[n]["arguments"][st]["null"].get("collides_with")
        if sp is None: print(n,st,"no collision");continue
        ps=STYLES[st]("null"); a=rh(t,sh,None,ps)[0]; b=rh(t,sh,sp,ps)[0]; c=rh(t,sh,"cobalt",ps)[0]
        i=next(k for k in range(len(a)) if a[k]!=c[k])
        print(n,"|",st,"| None vs",repr(sp),"| identical bytes:",a.encode()==b.encode(),len(a),"|",repr(a[max(0,i-32):i+28]))
print("\n== live")
def show(n,key,tools,pat):
    _,t=compile_(P[n]); r,e=render(t,S["messages"],tools,True)
    i=r.find(pat); print(n,key,"->",repr(r[max(0,i-90):i+190]))
for n in ["live/google_gemma-4-31B-it","live/google_gemma-4-E4B-it","live/openai_gpt-oss-120b"]:
    d=S["diff_tests"]["pydantic_optional_type"]
    show(n,"opt int",d["a"],"limit");show(n,"opt str",d["b"],"limit")
    re_=S["sentinel_tests"]["ref_enum_values"]; show(n,"ref enum",re_,"mode")
    inl=copy.deepcopy(re_); pr=inl[0]["function"]["parameters"]; pr["properties"]["mode"]={**pr.pop("$defs")["Mode"],"description":"The mode."}
    show(n,"ref INLINED",inl,"mode")
    lst=copy.deepcopy(d["a"]); lst[0]["function"]["parameters"]["properties"]["limit"]={"type":["integer","null"],"description":"Max results."}; show(n,"type list",lst,"limit")
    lst=copy.deepcopy(d["a"]); lst[0]["function"]["parameters"]["properties"]["limit"]={"type":"integer","nullable":True,"description":"Max results."}; show(n,"nullable:true",lst,"limit")
