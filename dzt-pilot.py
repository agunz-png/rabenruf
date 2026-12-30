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
URIS=["http://onlim.com/entity/deb2c379-97f7-4368-8f8f-3c3947b8f107","http://onlim.com/entity/2921b6f4-656b-4358-9caf-b98754707c4d","http://onlim.com/entity/0f8d5d57-e1ad-4816-8c4c-df25348fd73a","http://onlim.com/entity/2306fc30-18b9-41b8-be2a-b855a481f535","http://onlim.com/entity/a8e4cbb1-fd95-4b33-be00-cbc716ec2f4b","http://onlim.com/entity/2aa87de1-b6d9-46d2-ad65-1ab3ca185911","http://onlim.com/entity/b2c9b574-631f-4625-a257-a170a8f37487","http://onlim.com/entity/8e9a6c3a-78eb-4d57-b6b7-f952c4b91e65","http://onlim.com/entity/d5933020-a4db-4640-8bcf-5944626c12ba","http://onlim.com/entity/2329f0ad-7df2-4fe2-8345-2cf4ccd06830","http://onlim.com/entity/73682321-e75d-4a73-89bd-508ee9bc378e","http://onlim.com/entity/fd32e21c-4327-4bca-96e3-e70cbd853fa4","http://onlim.com/entity/e3f94e43-42ad-4b43-968c-667051a3bdd0"]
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

with ThreadPoolExecutor(max_workers=4) as pool:
    fs={pool.submit(get,uri):uri for uri in URIS}
    for f in as_completed(fs):
        try:
            obj=f.result()
            # License record: print only title, license URL and identifiers, never personal/contact data.
            result={"id":fs[f],"keys":keyset(obj),"props":{k:scalars(obj,k) for k in ("name","url","license","identifier","sameAs","value","licenseType","description") if k!="description" and values(obj,k)}}
            if obj.get("error"):result["error"]=obj["error"]
        except Exception:result={"id":fs[f],"error":"parse failure"}
        print("DZT_LICENSE "+json.dumps(clean(result),ensure_ascii=False),flush=True)
print("DZT_LICENSE_DONE",len(URIS),flush=True)
