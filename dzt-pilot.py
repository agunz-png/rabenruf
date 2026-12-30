import json, os, re, time, threading, urllib.request, urllib.error, urllib.parse
from urllib.parse import urlsplit,urlunsplit
from concurrent.futures import ThreadPoolExecutor,as_completed
key=os.environ.get("DZT_TEST_API_KEY","").strip()
if not key: raise SystemExit("Secret missing")
base="https://proxy.opendatagermany.io"
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
lock=threading.Lock()
last=0
def req(path,label,headers=None):
    global last
    h={"x-api-key":key,"Accept":"application/json, application/ld+json","User-Agent":"Rabenruf-DZT-evaluation/1.0"}
    if headers: h.update(headers)
    for attempt in range(2):
        with lock:
            time.sleep(max(0,.68-(time.monotonic()-last)));last=time.monotonic()
        try:
            with urllib.request.build_opener(NoRedirect).open(urllib.request.Request(base+path,headers=h),timeout=35) as r:
                return json.loads(r.read(12_000_000))
        except urllib.error.HTTPError as e:
            if e.code not in (429,500,502,503,504) or attempt: return {"_error":"HTTP "+str(e.code)}
            time.sleep(4)
        except (TimeoutError, urllib.error.URLError, ValueError):
            if attempt: return {"_error":"network or response error"}
            time.sleep(1)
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

def nodes(obj):
    if isinstance(obj,list): return obj
    if isinstance(obj,dict):
        if isinstance(obj.get("@graph"),list): return obj["@graph"]
        if isinstance(obj.get("data"),list): return obj["data"]
        if "@id" in obj: return [obj]
    return []
terms=["Mittelaltermarkt","Mittelalterfest","Mittelalterspektakel","Ritterfest","Ritterturnier","Ritterspiele","Wikingermarkt","Wikingerfest","Buhurt","Mittelalter 2027","Historischer Markt"]
ids={}
for term in terms:
    for p in range(1,5):
        q=urllib.parse.urlencode({"kw":term,"filterDs":"https://semantify.it/ds/ywkngcBEETdh","sortSeed":"1"})
        s=req("/api/ts/v2/kg/things?"+q,"query",{"page":str(p),"page-size":"25"})
        if isinstance(s,dict) and "_error" in s:
            print("DZT_QUERY "+json.dumps({"term":term,"page":p,"error":s["_error"]}),flush=True);break
        n=nodes(s);m=s.get("metaData",{}) if isinstance(s,dict) else {}
        print("DZT_QUERY "+json.dumps({"term":term,"page":p,"total":m.get("total"),"count":len(n)},ensure_ascii=False),flush=True)
        for t in n:
            if isinstance(t,dict) and isinstance(t.get("@id"),str):
                ids[t["@id"]]=ids.get(t["@id"],[])+[term]
        if len(n)<25 or (isinstance(m.get("total"),int) and p*25>=m["total"]):break
    if len(ids)>=150: break
print("DZT_SEARCH_IDS",len(ids),flush=True)
def detail(uri):
    if not uri.startswith(("http://","https://")): return ("invalid",[])
    ns,local=uri.rsplit("/",1)
    if not local: return ("invalid",[])
    q=urllib.parse.urlencode({"ns":ns+"/"}) if ns+"/"!="http://onlim.com/entity/" else ""
    s=req("/api/ts/v2/kg/things/"+urllib.parse.quote(local,safe="")+("?"+q if q else ""),"detail",{"X-HOP":"3"})
    if isinstance(s,dict) and "_error" in s:return(s["_error"],[])
    rows,shape=extract({"jsonld":{"@graph":nodes(s)}})
    if not rows:return ("unparsed",[])
    found=[]
    for row in rows:
        ds=[str(row.get("start") or ""),str(row.get("end") or "")]
        for sch in row["schedule"]:
            ds.extend(str(x) for k in ("startDate","endDate") for x in sch.get(k,[]))
        if not any(d.startswith("2027") for d in ds):continue
        row["matched_terms"]=ids[uri]
        found.append(row)
    return ("ok",found)
stats={}
# Bounded keyword pilot, at most 150 events. No data committed.
with ThreadPoolExecutor(max_workers=4) as pool:
    fut={pool.submit(detail,uri):uri for uri in list(ids)[:150]}
    for f in as_completed(fut):
        try: status,rows=f.result()
        except Exception: status,rows="parse error",[]
        stats[status]=stats.get(status,0)+1
        for row in rows: print("DZT_EVENT "+json.dumps(clean(row),ensure_ascii=False),flush=True)
print("DZT_DONE "+json.dumps({"search_ids":len(ids),"detail_attempted":len(fut),"detail_status":stats}),flush=True)
if not stats.get("ok"):raise SystemExit("No usable detail results")
