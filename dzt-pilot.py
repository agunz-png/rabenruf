import json, os, re, time, urllib.request, urllib.error
from urllib.parse import urlsplit, urlunsplit
key=os.environ.get("DZT_TEST_API_KEY","").strip()
if not key:
    raise SystemExit("DZT_TEST_API_KEY missing or inaccessible")
URL="https://proxy.opendatagermany.io/api/its/mcp"
# Never send credential to third party/redirect or print it.
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
opener=urllib.request.build_opener(NoRedirect)
def call(name,args):
    body={"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":name,"arguments":args}}
    req=urllib.request.Request(URL,data=json.dumps(body).encode(),headers={"x-api-key":key,"Content-Type":"application/json","Accept":"application/json, text/event-stream","x-output-format":"jsonld"},method="POST")
    for attempt in range(2):
        try:
            with opener.open(req,timeout=40) as f:
                raw=f.read(12_000_000).decode()
                if raw.lstrip().startswith("event:") or raw.lstrip().startswith("data:"):
                    raw=next(x[5:].strip() for x in raw.splitlines() if x.startswith("data:") and '"result"' in x)
                res=json.loads(raw)
            if "error" in res or res.get("result",{}).get("isError"): raise RuntimeError("MCP rejected request")
            result=res.get("result",{})
            s=result.get("structuredContent")
            if not isinstance(s,dict):
                s=json.loads(result["content"][0]["text"])
            return s
        except urllib.error.HTTPError as e:
            if e.code not in (429,500,502,503,504) or attempt: raise RuntimeError("HTTP "+str(e.code)) from None
            time.sleep(3)
        except (TimeoutError,urllib.error.URLError):
            if attempt: raise RuntimeError("network timeout") from None
            time.sleep(2)
def suffix(k): return re.split(r"[/#:]",k)[-1]
def values(o,k):
    if not isinstance(o,dict): return []
    v=next((v for p,v in o.items() if suffix(p)==k),[])
    return v if isinstance(v,list) else [v]
def atom(v):
    if isinstance(v,dict): return v.get("@value") or v.get("@id") or v.get("value")
    return v if isinstance(v,(str,int,float,bool)) else None
def scalars(o,k): return [a for v in values(o,k) if (a:=atom(v)) is not None]
def first(o,k): return next(iter(scalars(o,k)),None)
def keyset(o): return sorted(suffix(k) for k in o if isinstance(k,str))
def safeurl(s):
    if not isinstance(s,str): return None
    u=urlsplit(s)
    if u.scheme in ("http","https") and u.hostname: return urlunsplit((u.scheme,u.netloc,u.path,"",""))
    return None
def clean(o):
    if isinstance(o,str): return o.replace(key,"[REDACTED]")[:800]
    if isinstance(o,list): return [clean(v) for v in o[:20]]
    if isinstance(o,dict): return {k:clean(v) for k,v in o.items()}
    return o
def extract(s):
    jl=s.get("jsonld") or s.get("@graph") or []
    graph=jl.get("@graph",[]) if isinstance(jl,dict) else jl
    if not isinstance(graph,list): return [], []
    index={v["@id"]:v for v in graph if isinstance(v,dict) and "@id" in v}
    def resolve(v): return index.get(v.get("@id"),v) if isinstance(v,dict) else v
    def children(o,k): return [resolve(v) for v in values(o,k) if isinstance(v,dict)]
    rows=[]
    for node in graph:
        if not isinstance(node,dict): continue
        typ=node.get("@type",[])
        if isinstance(typ,str): typ=[typ]
        name=first(node,"name")
        if not name or not (first(node,"startDate") or values(node,"eventSchedule") or any(str(t).endswith("Event") or str(t).endswith("Market") or str(t).endswith("Festival") for t in typ)): continue
        locations=[]
        for loc in children(node,"location"):
            addresses=[]
            for a in children(loc,"address"):
                addresses.append({k:first(a,k) for k in ("streetAddress","postalCode","addressLocality","addressRegion","addressCountry") if first(a,k)})
            geo=[]
            for g in children(loc,"geo")+children(loc,"hasGeometry"):
                geo.append({k:first(g,k) for k in ("latitude","longitude","asWKT") if first(g,k) is not None})
            locations.append({"name":first(loc,"name"),"addresses":addresses,"geo":geo})
        schedule=[]
        for v in children(node,"eventSchedule"):
            schedule.append({k:scalars(v,k) for k in ("startDate","endDate","startTime","endTime","byDay","repeatFrequency") if values(v,k)})
        credit={}
        for k in ("license","copyrightHolder","creator","publisher","source","provider","isBasedOn","dateModified","copyrightNotice"):
            vals=[]
            for v in values(node,k):
                v=resolve(v)
                a=(first(v,"name") or atom(v)) if isinstance(v,dict) else atom(v)
                if a is not None: vals.append(a)
            if vals: credit[k]=vals
        rows.append({"id":node.get("@id"),"name":name,"type":typ,"start":first(node,"startDate"),"end":first(node,"endDate"),"schedule":schedule,"locations":locations,"urls":[u for x in scalars(node,"url") if (u:=safeurl(x))],"credit":credit,"keys":keyset(node)})
    return rows,[{"type":v.get("@type"),"keys":keyset(v)} for v in graph[:3] if isinstance(v,dict)]
groups=[
    ["Mittelaltermarkt","Mittelalterfest","Mittelalterspektakel","Mittelalter-Spektakel","Mittelalterlicher Markt","Mittelalter-Markt","Ritterfest","Ritterturnier"],
    ["Wikingermarkt","Wikingerfest","Buhurt","Ritterspiele","Historischer Markt","Historisches Treiben","Burgenfest","Mittelalterlich Phantasie Spectaculum"],
]
allids=set()
for n,terms in enumerate(groups,1):
    for p in range(1,11):
        s=call("get_events_by_criteria",{"dateRangeStart":"2027-01-01","dateRangeEnd":"2027-12-31","keywords_any":terms,"page":p,"language":"de"})
        rows,shape=extract(s)
        print("DZT_PAGE "+json.dumps(clean({"group":n,"page":p,"total":s.get("total"),"count":s.get("count"),"hasMore":s.get("hasMore"),"extracted":len(rows),"shape":shape,"result_keys":list(s)}),ensure_ascii=False),flush=True)
        for row in rows:
            i=row.get("id") or str(row["name"])+str(row["start"])
            if i in allids: continue
            allids.add(i)
            print("DZT_EVENT "+json.dumps(clean(row),ensure_ascii=False),flush=True)
        if not s.get("hasMore"): break
        time.sleep(0.35)
print("DZT_DONE "+str(len(allids)),flush=True)
