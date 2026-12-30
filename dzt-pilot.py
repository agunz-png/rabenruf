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
URIS=["https://thuecat.org/resources/e_101410889-hubev","https://thuecat.org/resources/e_101406979-hubev","https://dztkg.destination.one/item/open-data-niedersachsen-tourismus/Event/e_101406979","https://dztkg.destination.one/item/open-data-nrw-only/Event/e_100480623","https://mein.toubiz.de/api/v1/event/c0aeeb8b-256a-4703-81de-8f179a5b4e2f","https://mein.toubiz.de/api/v1/event/9d4c722b-3954-4ce6-96f2-641ea6f3ceb5","https://mein.toubiz.de/api/v1/event/fd345b3a-fb94-47f1-8b23-06162976ad53","https://mein.toubiz.de/api/v1/event/661db75b-2db1-4159-a6c3-baa2f231260c","https://data.rlp-tourismus.de/api/v4/universal/333becbb-d3f0-455c-bcae-983e9d3b1690","https://mein.toubiz.de/api/v1/event/823ce78d-c6a6-4388-9fd3-0e7a495a496d","https://dztkg.destination.one/item/open-data-niedersachsen-tourismus/Event/e_101202577","https://dztkg.destination.one/item/open-data-niedersachsen-tourismus/Event/e_100298039","https://dztkg.destination.one/item/open-data-nrw-only/Event/e_100747534","https://dztkg.destination.one/item/open-data-nrw-only/Event/e_100794989","https://dztkg.destination.one/item/open-data-nrw-only/Event/e_101149010","https://data.rlp-tourismus.de/api/v4/universal/659a0423-16a2-42ce-8844-ebd20d5321b5","https://data.rlp-tourismus.de/api/v4/universal/6884e5e2-dac5-487d-b70b-e5faad2ac686","https://data.rlp-tourismus.de/api/v4/universal/529c6231-f752-4e8b-a74d-21d77b2a2329","https://thuecat.org/resources/e_101385276-hubev","https://thh.tours/resources/e_d565c499-7e40-476c-9a8f-8c658d0e6792-feratel","https://data.rlp-tourismus.de/api/v4/universal/db08847a-23bc-41e4-a17c-67b65cab7779","https://mein.toubiz.de/api/v1/event/a1bb7398-b50a-4ed8-90ed-82d4137994c6"]

def nodes(obj):
    if isinstance(obj,list): return obj
    if isinstance(obj,dict):
        if isinstance(obj.get("@graph"),list): return obj["@graph"]
        if isinstance(obj.get("data"),list): return obj["data"]
        if "@id" in obj:return [obj]
    return []
def get(uri):
    u=urlsplit(uri)
    if u.scheme not in ("https","http") or not u.hostname: return {}
    ns,local=uri.rsplit("/",1)
    if not local:return {}
    q=urllib.parse.urlencode({"ns":ns+"/"}) if ns+"/"!="http://onlim.com/entity/" else ""
    res=req("/api/ts/v2/kg/things/"+urllib.parse.quote(local,safe="")+("?"+q if q else ""),"detail",{"X-HOP":"2"})
    if isinstance(res,dict) and "_error" in res: return {"error":res["_error"]}
    graph=nodes(res)
    return next((n for n in graph if isinstance(n,dict) and n.get("@id")==uri),graph[0] if graph and isinstance(graph[0],dict) else {})
def localfirst(o,k):
    v=values(o,k)
    for item in v:
        if isinstance(item,dict) and item.get("@language","").startswith("de"):
            return atom(item)
    return first(o,k)
def resolve(o,properties):
    if not isinstance(o,dict): return {}
    if any(values(o,k) for k in properties):return o
    uri=o.get("@id")
    if not uri:return o
    return get(uri)
def collect(uri):
    e=get(uri)
    if e.get("error"):return {"id":uri,"error":e["error"]}
    c={}
    for k in ("sdLicense","license","sdPublisher","copyrightHolder","creator","publisher","sdDatePublished"):
        vals=[]
        for v in values(e,k):
            if isinstance(v,dict):
                # Licence URLs are themselves identifiers, never fetched as websites.
                a=localfirst(v,"name") or first(v,"url") or atom(v)
            else:a=atom(v)
            if a:vals.append(a)
        if vals:c[k]=vals
    locs=[]
    for l in values(e,"location"):
        if not isinstance(l,dict):continue
        # Even if name already present, re-fetch venue if address or geo are reference-only.
        loc=resolve(l,["address","geo","hasGeometry"])
        if not loc.get("error") and any(isinstance(v,dict) and len(v)<=2 and v.get("@id") for v in values(loc,"address")+values(loc,"geo")) and loc.get("@id"):
            ret=get(loc["@id"])
            if not ret.get("error") and len(ret)>len(loc):loc=ret
        aout=[];gout=[]
        for a in values(loc,"address"):
            a=resolve(a,["addressLocality","streetAddress","postalCode"])
            aout.append({k:localfirst(a,k) for k in ("streetAddress","postalCode","addressLocality","addressRegion","addressCountry") if localfirst(a,k) is not None})
        for g in values(loc,"geo")+values(loc,"hasGeometry"):
            g=resolve(g,["latitude","longitude","asWKT"])
            gout.append({k:first(g,k) for k in ("latitude","longitude","asWKT") if first(g,k) is not None})
        locs.append({"label":localfirst(loc,"name") or localfirst(l,"name"),"address":aout,"geo":gout})
    return {"id":uri,"name":localfirst(e,"name"),"status":scalars(e,"eventStatus"),"credit":c,"locations":locs}
with ThreadPoolExecutor(max_workers=4) as pool:
    fs={pool.submit(collect,uri):uri for uri in URIS}
    for f in as_completed(fs):
        try:r=f.result()
        except Exception:r={"id":fs[f],"error":"parse failure"}
        print("DZT_QUALITY "+json.dumps(clean(r),ensure_ascii=False),flush=True)
print("DZT_QUALITY_DONE",len(URIS),flush=True)
