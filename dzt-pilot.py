import json, os, re, urllib.request, urllib.error, urllib.parse, time
key=os.environ.get("DZT_TEST_API_KEY","").strip()
if not key: raise SystemExit("Secret missing")
base="https://proxy.opendatagermany.io"
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
opener=urllib.request.build_opener(NoRedirect)
def req(path,label,accept="application/json",data=None,headers=None):
    h={"x-api-key":key,"Accept":accept,"User-Agent":"Rabenruf-DZT-evaluation/1.0"}
    if headers: h.update(headers)
    try:
        with opener.open(urllib.request.Request(base+path,data=data,headers=h),timeout=45) as r:
            print("DZT_STATUS",label,r.status,flush=True)
            return json.loads(r.read(10_000_000))
    except urllib.error.HTTPError as e:
        body=e.read(2000).decode("utf-8","replace").lower()
        markers=[x for x in ("invalid api key","missing api key","invalid subscription key","access denied","forbidden","unauthorized","cloudflare","request blocked","api key","not authorized","subscription","authentication failed","rate limit") if x in body]
        print("DZT_STATUS",label,e.code,"markers",markers,"type",e.headers.get("Content-Type",""),flush=True)
    except (TimeoutError, urllib.error.URLError, ValueError):
        print("DZT_STATUS",label,"network or response error",flush=True)
    return None
# Read auth response, never print personal account details.
me=req("/api/cam/users/me","auth")
q=urllib.parse.urlencode({"kw":"Mittelaltermarkt","filterDsList":"https://semantify.it/list/CRkyvcqGqeUu"})
test=req("/api/ts/v2/kg/things?"+q,"query",headers={"page":"1","page-size":"5"})
if test is not None:
    print("DZT_QUERY_SHAPE",list(test) if isinstance(test,dict) else "list",flush=True)
# Authenticated-only read query. Avoid retrieving any personal data.
if me is None and test is None:
    raise SystemExit("Both documented REST requests failed; access is not verified")
query='''PREFIX schema: <https://schema.org/>
SELECT DISTINCT ?event ?name ?start ?end ?venue ?city ?postcode ?street ?lat ?lon ?website ?license ?creator
WHERE {
  ?event schema:name ?name .
  FILTER(REGEX(STR(?name),"mittelaltermarkt|mittelalterfest|mittelalter.?spektakel|ritterfest|ritterturnier|ritterspiele|wikingermarkt|wikingerfest|buhurt|historischer markt|historisches treiben|mittelalterlich phantasie", "i"))
  { ?event schema:startDate ?start . OPTIONAL { ?event schema:endDate ?end } }
  UNION
  { ?event schema:eventSchedule ?schedule . ?schedule schema:startDate ?start . OPTIONAL { ?schedule schema:endDate ?end } }
  FILTER(STRSTARTS(STR(?start),"2027"))
  OPTIONAL { ?event schema:location ?loc . OPTIONAL { ?loc schema:name ?venue } OPTIONAL { ?loc schema:address ?address . OPTIONAL { ?address schema:addressLocality ?city } OPTIONAL { ?address schema:postalCode ?postcode } OPTIONAL { ?address schema:streetAddress ?street } } OPTIONAL { ?loc schema:geo ?geo . OPTIONAL { ?geo schema:latitude ?lat } OPTIONAL { ?geo schema:longitude ?lon } } }
  OPTIONAL { ?event schema:url ?website }
  OPTIONAL { ?event schema:license ?license }
  OPTIONAL { ?event schema:creator/schema:name ?creator }
  FILTER(LANG(?name)="" || LANGMATCHES(LANG(?name),"de"))
} LIMIT 600'''
res=req("/api/ts/v1/kg/sparql","sparql","application/sparql-results+json",query.encode(),{"Content-Type":"text/plain"})
if res is None: raise SystemExit("Authenticated but event query failed")
rows=res.get("results",{}).get("bindings",[])
print("DZT_COUNT",len(rows),flush=True)
for row in rows:
    out={k:str(v.get("value","")).replace(key,"[REDACTED]")[:650] for k,v in row.items()}
    if "website" in out:
        u=urllib.parse.urlsplit(out["website"]);out["website"]=urllib.parse.urlunsplit((u.scheme,u.netloc,u.path,"",""))
    print("DZT_ROW "+json.dumps(out,ensure_ascii=False),flush=True)
