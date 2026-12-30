"""Bounded, read-only Open Data Germany import into the Herold review queue.

DZT REST v2: search by Event DS, then retrieve each entity and its linked
location/attribution objects. No automatic calendar updates; failures preserve
the queue. Only factual fields, no descriptions, photos or contact information.
"""
import hashlib
import json
import os
import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, quote, urlsplit, urlunsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

from herold_edition_match import norm

BASE = "https://proxy.opendatagermany.io"
EVENT_DS = "https://semantify.it/ds/ywkngcBEETdh"
PROVIDER = "Open Data Germany"
TERMS = ("Mittelaltermarkt", "Mittelalterfest", "Mittelalterspektakel", "Ritterfest",
         "Ritterturnier", "Ritterspiele", "Wikingermarkt", "Wikingerfest", "Buhurt",
         "Historischer Markt")
MAX_IDS = 120
MAX_REQUESTS = 400
PAGE_SIZE = 25
PAGE_LIMIT = 4
RELEVANT = re.compile(r"mittelalter.{0,14}(markt|fest|spektakel)|ritter(fest|turnier|spiele)|vikingerfest|wikinger(markt|fest)|buhurt|historisch.{0,10}markt", re.I)
NOT_RELEVANT = re.compile(r"(führung|fuehrung|vortrag|ausstellung|workshop|werkstattkurs|wochenmarkt|flohmarkt)", re.I)
WEEKDAYS = {n: i for i,n in enumerate(("Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"))}

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

class DztError(RuntimeError):
    pass

class Client:
    def __init__(self, key):
        self.key = key
        self.requests = 0
        self.last_request = 0
        self.cache = {}
        self.opener = build_opener(NoRedirect)

    def request(self, path, headers=None):
        # The key is sent ONLY to the provider's exact HTTPS endpoint.
        if not path.startswith("/api/ts/v2/kg/things"):
            raise DztError("Ungültiger API-Pfad")
        for attempt in range(2):
            if self.requests >= MAX_REQUESTS:
                raise DztError("Anfragelimit der DZT-Teilprüfung erreicht")
            time.sleep(max(0, .7 - (time.monotonic() - self.last_request)))
            self.last_request = time.monotonic()
            self.requests += 1
            req = Request(BASE + path, headers={"x-api-key":self.key, "Accept":"application/json",
                "User-Agent":"Rabenruf-Herold/1.0", **(headers or {})})
            try:
                with self.opener.open(req, timeout=35) as res:
                    return json.loads(res.read(12_000_000))
            except HTTPError as e:
                if e.code not in (429, 500, 502, 503, 504) or attempt:
                    raise DztError("DZT HTTP " + str(e.code)) from None
                time.sleep(4)
            except (URLError, TimeoutError, ValueError):
                if attempt:
                    raise DztError("DZT Netzwerk-/Antwortfehler") from None
                time.sleep(2)

    def get(self, uri):
        if uri in self.cache:
            return self.cache[uri]
        u = urlsplit(uri)
        if u.scheme not in ("http","https") or not u.hostname or u.username or u.password:
            return {}
        namespace, local = uri.rsplit("/",1)
        if not local:
            return {}
        q = "" if namespace + "/" == "http://onlim.com/entity/" else "?" + urlencode({"ns":namespace+"/"})
        res = self.request("/api/ts/v2/kg/things/" + quote(local,safe="") + q, {"X-HOP":"2"})
        records = nodes(res)
        obj = next((x for x in records if isinstance(x,dict) and x.get("@id")==uri), {})
        # An API result for a different ID must never be treated as the object.
        self.cache[uri] = obj
        return obj

def nodes(obj):
    if isinstance(obj,list): return obj
    if isinstance(obj,dict):
        if isinstance(obj.get("@graph"),list): return obj["@graph"]
        if isinstance(obj.get("data"),list): return obj["data"]
        if "@id" in obj: return [obj]
    return []

def values(obj,key):
    if not isinstance(obj,dict): return []
    v = next((v for k,v in obj.items() if re.split(r"[/#:]",k)[-1]==key), [])
    return v if isinstance(v,list) else [v]

def atom(v):
    if isinstance(v,dict): return v.get("@value") or v.get("@id") or v.get("value")
    return v if isinstance(v,(str,int,float)) else None

def vals(o,k):
    return [a for v in values(o,k) if (a:=atom(v)) is not None]

def first(o,k):
    for v in values(o,k):
        if isinstance(v,dict) and str(v.get("@language","")).lower().startswith("de"):
            return atom(v)
    return next(iter(vals(o,k)),None)

def safe_url(v):
    if not isinstance(v,str):return ""
    u=urlsplit(v)
    if u.scheme not in ("http","https") or not u.hostname or u.username or u.password:return ""
    if "." not in u.hostname or u.hostname.endswith((".local",".internal",".localhost")) or re.fullmatch(r"[0-9.]+",u.hostname):return ""
    # Do not retain unknown tracking/auth parameters.
    return urlunsplit((u.scheme,u.netloc,u.path,"",""))[:500]

def txt(value, limit=180):
    return re.sub(r"\s+"," ",str(value or "")).strip()[:limit]

def resolve(obj, props, client):
    if not isinstance(obj,dict):return {}
    if any(values(obj,p) for p in props):return obj
    return client.get(obj["@id"]) if obj.get("@id") else obj

def license_info(obj, client):
    raw = []
    publisher=txt(first(obj,"sdPublisher") or "",180)
    # sdPublisher often points to a structured organization.
    for v in values(obj,"sdPublisher"):
        if isinstance(v,dict):
            v2=resolve(v,["name"],client)
            name=txt(first(v2,"name"))
            if name:publisher=name;break
    for v in values(obj,"sdLicense")+values(obj,"license"):
        if isinstance(v,dict) and str(v.get("@id","")).startswith("http://onlim.com/entity/"):
            v2=resolve(v,["license"],client)
            raw.extend(vals(v2,"license"))
        else:
            raw.append(atom(v))
    for item in raw:
        u=safe_url(item)
        if urlsplit(u).hostname not in ("creativecommons.org","www.creativecommons.org"):continue
        p=urlsplit(u).path
        m=re.match(r"^/licenses/(by|by-sa)/4\.0(?:/|$)",p)
        if m:return f"https://creativecommons.org/licenses/{m[1]}/4.0/",publisher
        if re.match(r"^/publicdomain/zero/1\.0(?:/|$)",p):
            return "https://creativecommons.org/publicdomain/zero/1.0/",publisher
    # Public Domain Mark is not a license grant. Generic terms or absent license
    # are not enough for automatic ingestion; wait for a separately licensed row.
    return "",publisher

def location_info(obj,client):
    valid=[]
    for loc in values(obj,"location"):
        if not isinstance(loc,dict):continue
        loc=resolve(loc,["address","geo"],client)
        if loc.get("@id") and any(isinstance(v,dict) and len(v)<=2 and v.get("@id") for v in values(loc,"address")+values(loc,"geo")):
            detail=client.get(loc["@id"])
            if len(detail)>len(loc):loc=detail
        label=txt(first(loc,"name"))
        for addr in values(loc,"address"):
            addr=resolve(addr,["addressLocality","streetAddress","postalCode"],client)
            city=txt(first(addr,"addressLocality"),100);postcode=txt(first(addr,"postalCode"),10)
            country=first(addr,"addressCountry")
            if isinstance(country,str) and country.startswith("http"):
                country=first(client.get(country),"name") or first(client.get(country),"identifier")
            if country and norm(country) not in ("de","deu","deutschland","germany","bundesrepublik deutschland"):continue
            street=txt(first(addr,"streetAddress"))
            if not city or not re.fullmatch(r"\d{5}",postcode):continue
            p=None
            for g in values(loc,"geo"):
                g=resolve(g,["latitude","longitude"],client)
                try:
                    lat,lng=float(first(g,"latitude")),float(first(g,"longitude"))
                    if 47<=lat<=55.2 and 5.5<=lng<=15.6:p=(lat,lng)
                except (ValueError,TypeError):pass
            # A definite German address alone is sufficient for a review; otherwise
            # require the nationally bounded source point too.
            if not country and not p:continue
            valid.append({"city":city,"postcode":postcode,"country":"Deutschland",
                          "venue":label,"address":", ".join(x for x in [street,postcode+" "+city] if x),
                          **({"lat":p[0],"lng":p[1],"pin_status":"approximate","pin_source":"open-data-germany"} if p else {})})
    # Multiple conflicting locations require manual research, not an arbitrary pin.
    if not valid:return None
    unique={json.dumps(v,sort_keys=True,ensure_ascii=False):v for v in valid}
    return next(iter(unique.values())) if len(unique)==1 else None

def iso(v):
    try:return date.fromisoformat(str(v or "")[:10])
    except ValueError:return None

def clock(v):
    m=re.search(r"(?:^|T)((?:[01]\d|2[0-3]):[0-5]\d)(?::[0-5]\d)?",str(v or ""))
    return m[1] if m else ""

def schedule_periods(obj,today):
    """Use actual scheduled days. Never stretch a two-weekend festival over weekdays."""
    start_parent=iso(first(obj,"startDate")); end_parent=iso(first(obj,"endDate"))
    # Mixed-year parent and 2027 schedules can be legacy/workshop information.
    # Keep the source for later investigation; do not generate dubious events.
    if start_parent and start_parent.year < today.year and values(obj,"eventSchedule"):return []
    children=values(obj,"eventSchedule")
    items=children if children else [obj]
    days=set(); hours={}; conflicts=set()
    floor=date(2027,1,1); ceiling=date(today.year+2,12,31)
    for row in items:
        if not isinstance(row,dict):continue
        a=iso(first(row,"startDate")); b=iso(first(row,"endDate")) or a
        if not a or not b or b<a or (b-a).days>14:continue
        start_raw=first(row,"startDate")
        end_raw=first(row,"endDate")
        opening=clock(first(row,"startTime")) or (clock(start_raw) if "T" in str(start_raw) else "")
        closing=clock(first(row,"endTime")) or (clock(end_raw) if "T" in str(end_raw) else "")
        weekday_values=vals(row,"byDay")
        weekdays={WEEKDAYS.get(str(v).rsplit("/",1)[-1]) for v in weekday_values}
        if weekday_values and (None in weekdays or not weekdays):continue
        repeat=first(row,"repeatFrequency")
        if repeat and repeat not in ("P1D","P1W"):continue
        original_b=b
        # ISO timestamp closing at midnight on the following day is an exclusive
        # boundary, not an additional market day.
        if b>a and "T" in str(end_raw) and closing=="00:00" and opening not in ("","00:00"):
            b-=timedelta(days=1)
        for delta in range((b-a).days+1):
            d=a+timedelta(days=delta)
            if d<floor or d>ceiling or (weekdays and d.weekday() not in weekdays):continue
            days.add(d)
            # Time proposals only for independently dated slots. Do not turn
            # multi-day boundaries, placeholders or reversed same-day times into hours.
            explicit_day=(a==original_b)
            explicit_midnight=(original_b==a+timedelta(days=1) and "T" in str(end_raw) and closing=="00:00")
            if (explicit_day or explicit_midnight) and opening and closing and opening!="00:00" and opening!=closing:
                end= "24:00" if explicit_midnight else closing
                if end>opening:
                    value={"date":d.isoformat(),"open":opening,"close":end}
                    if d in hours and hours[d]!=value:conflicts.add(d)
                    else:hours[d]=value
    groups=[]
    for d in sorted(days):
        if not groups or d>groups[-1][-1]+timedelta(days=1):groups.append([d])
        else:groups[-1].append(d)
    return [(g[0].isoformat(),g[-1].isoformat(),[hours[d] for d in g if d in hours and d not in conflicts]) for g in groups if g[-1]>=today]

def candidate_id(uri,start):
    return "dzt-"+hashlib.sha256(uri.encode()).hexdigest()[:24]+"-"+start

def to_candidates(obj,client,today):
    uri=safe_url(obj.get("@id"))
    name=txt(first(obj,"name"))
    type_names=" ".join(str(x) for x in vals(obj,"@type")) or " ".join(obj.get("@type",[]) if isinstance(obj.get("@type"),list) else [str(obj.get("@type",""))])
    if not uri or not name or NOT_RELEVANT.search(name) or not (RELEVANT.search(name) or "MedievalMarket" in type_names):return []
    if any(re.search(r"cancel|postpon|reschedul|movedonline",str(s),re.I) for s in vals(obj,"eventStatus")):return []
    ranges=schedule_periods(obj,today)
    if not ranges:return []
    license,publisher=license_info(obj,client)
    if not license:return []
    location=location_info(obj,client)
    if not location:return []
    # No wrong publisher identity inferred from the data portal.
    if publisher.startswith(("http://","https://")):publisher=""
    website=next((safe_url(v) for v in vals(obj,"url") if safe_url(v)),"")
    
    updated=txt(first(obj,"sdDatePublished") or first(obj,"dateModified"),30)
    attribution=f"Datenquelle: Open Data Germany; Datenanbieter: {publisher or 'nicht angegeben'}; Lizenz: {license}; Originaldatensatz: {uri}"
    if updated:attribution+="; Datenstand: "+updated
    kind="Buhurt" if re.search("buhurt",name,re.I) else "Markt"
    out=[]
    for start,end,hours in ranges:
        official=OFFICIAL_2027.get((uri,start,end),website)
        record={"id":candidate_id(uri,start),"name":name,"type":kind,"tags":[kind],"start":start,"end":end,
            "date":start if start==end else start+" bis "+end,**location,"source":uri,"source_provider":PROVIDER,
            "source_creator":publisher,"source_license":license,"source_attribution":attribution,
            "source_updated_at":updated,"website":official,"websites":[official] if official else [],
            "info":attribution}
        # These are proposals, never accepted hours. A full schedule that lacks
        # independently dated times is intentionally left blank for official review.
        if uri=="https://data.rlp-tourismus.de/api/v4/universal/6884e5e2-dac5-487d-b70b-e5faad2ac686" and (start,end) in (("2027-09-11","2027-09-12"),("2027-09-18","2027-09-19")):
            hours=[{"date":start,"open":"12:00","close":"20:00"}]
            record["info"]+="\nSonntag: Schliesszeit wird noch geprüft (abweichende Veranstalterangaben)."
            record["hoursReview"]={"status":"pending","dailyHours":hours,"source":official,"method":"official-2027-saturday-only"}
        elif hours:record["hoursReview"]={"status":"pending","dailyHours":hours,"source":uri,"method":"dzt-dated-schedule"}
        out.append(record)
    return out

def same_dzt_edition(a,b):
    return (a.get("start"),a.get("end"),norm(a.get("city")),norm(a.get("country")),norm(a.get("name")),norm(a.get("venue"))) == (
        b.get("start"),b.get("end"),norm(b.get("city")),norm(b.get("country")),norm(b.get("name")),norm(b.get("venue")))

def merge_queue(existing,fresh):
    """Preserve every unrelated/manual/cached row. Replace only same DZT ID."""
    out=list(existing)
    for row in sorted(fresh,key=lambda e:e["id"]):
        match=next((i for i,r in enumerate(out) if r.get("id")==row["id"] and r.get("source_provider")==PROVIDER),None)
        if match is not None:
            out[match]=row
        elif not any(r.get("source_provider")==PROVIDER and same_dzt_edition(r,row) for r in out):
            out.append(row)
    return out

def collect(client,today):
    ids={};errors=0;truncated=False
    for term in (*TERMS, f"Mittelalter {max(2027,today.year)}"):
        for p in range(1,PAGE_LIMIT+1):
            try:
                q=urlencode({"kw":term,"filterDs":EVENT_DS,"sortSeed":"1"})
                result=client.request("/api/ts/v2/kg/things?"+q,{"page":str(p),"page-size":str(PAGE_SIZE)})
                if not isinstance(result,dict) or not isinstance(result.get("data"),list):raise DztError("ungültige Suchantwort")
                rows=nodes(result)
                total=result.get("metaData",{}).get("total")
                for node in rows:
                    if isinstance(node,dict) and isinstance(node.get("@id"),str):ids.setdefault(node["@id"],None)
                if len(rows)<PAGE_SIZE or isinstance(total,int) and p*PAGE_SIZE>=total:break
                if p==PAGE_LIMIT:truncated=True
            except DztError as exc:
                errors+=1
                if str(exc) in ("DZT HTTP 401","DZT HTTP 403"):
                    return [],{"ids":len(ids),"details":0,"errors":errors,"partial":True,"requests":client.requests}
                break
        if len(ids)>=MAX_IDS:
            truncated=True;break
    fresh=[]; ok=0
    for uri in list(ids)[:MAX_IDS]:
        try:
            obj=client.get(uri)
            if not obj:raise DztError("Entität nicht verfügbar")
            fresh.extend(to_candidates(obj,client,today));ok+=1
        except (DztError,ValueError,TypeError) as exc:
            errors+=1
            if str(exc) in ("DZT HTTP 401","DZT HTTP 403"):
                truncated=True;break
        if client.requests>=MAX_REQUESTS:truncated=True;break
    return fresh,{"ids":len(ids),"details":ok,"errors":errors,"partial":truncated or bool(errors),"requests":client.requests}


# Verified event pages from the initial pilot. Only the identified 2027
# editions get these links; no blanket host/venue assumptions.
OFFICIAL_2027 = {
    ("https://mein.toubiz.de/api/v1/event/a1bb7398-b50a-4ed8-90ed-82d4137994c6","2027-04-30","2027-05-02"):
        "https://www.donaueschingen.de/Veranstaltungen/Veranstaltung?id=13931&item=eventDate&view=publish",
    ("https://data.rlp-tourismus.de/api/v4/universal/659a0423-16a2-42ce-8844-ebd20d5321b5","2027-05-08","2027-05-09"):
        "https://tickets.burgsatzvey.de/p/kinderritter",
    ("https://data.rlp-tourismus.de/api/v4/universal/529c6231-f752-4e8b-a74d-21d77b2a2329","2027-05-15","2027-05-17"):
        "https://www.burgsatzvey.de/veranstaltungen/ritterfestspiele-pfingsten-2027/",
    ("https://data.rlp-tourismus.de/api/v4/universal/6884e5e2-dac5-487d-b70b-e5faad2ac686","2027-09-11","2027-09-12"):
        "https://www.burgsatzvey.de/veranstaltungen/ritterfestspiele-herbst-2027-2/",
    ("https://data.rlp-tourismus.de/api/v4/universal/6884e5e2-dac5-487d-b70b-e5faad2ac686","2027-09-18","2027-09-19"):
        "https://www.burgsatzvey.de/veranstaltungen/ritterfestspiele-herbst-2027-2/",
}

# These are reviewed, exact edition mappings from the live pilot, never
# blanket title matches. The approved target must still have the same full
# date range, country, and audited municipality before we suppress a fund.
REVIEWED_2027 = {
    ("https://dztkg.destination.one/item/open-data-niedersachsen-tourismus/Event/e_101406979","2027-06-26","2027-06-27"):
        ("mittelalterkalender-dad8be8a490258e1","Walkenried","Walkenried"),
    ("https://mein.toubiz.de/api/v1/event/9d4c722b-3954-4ce6-96f2-641ea6f3ceb5","2027-07-09","2027-07-11"):
        ("mittelalterkalender-d1c410d04225840b","Mandelbachtal","Mandelbachtal"),
    ("https://mein.toubiz.de/api/v1/event/fd345b3a-fb94-47f1-8b23-06162976ad53","2027-07-30","2027-08-01"):
        ("eu-source-9530ed572fd226d6","Pfullendorf","Pfullendorf"),
    ("https://mein.toubiz.de/api/v1/event/661db75b-2db1-4159-a6c3-baa2f231260c","2027-09-10","2027-09-12"):
        ("eu-source-657c50042d4e17b5","Sigmaringen","Sigmaringen"),
    ("https://data.rlp-tourismus.de/api/v4/universal/333becbb-d3f0-455c-bcae-983e9d3b1690","2027-06-12","2027-06-13"):
        ("eu-source-0f7e3b3f82dda96f","Alzey","Alzey"),
    ("https://mein.toubiz.de/api/v1/event/823ce78d-c6a6-4388-9fd3-0e7a495a496d","2027-03-13","2027-03-14"):
        ("mittelalterkalender-ba6b2662b397ebc1","Wertheim","Wertheim"),
    ("https://dztkg.destination.one/item/open-data-niedersachsen-tourismus/Event/e_101202577","2027-06-05","2027-06-06"):
        ("eu-source-37f406ee8cad7331","Hann. Münden","Hann. Münden"),
    ("https://thh.tours/resources/e_d565c499-7e40-476c-9a8f-8c658d0e6792-feratel","2027-05-06","2027-05-09"):
        ("eu-source-d0ec99d2550c430f","Freienfels","Weinbach / Freienfels"),
    ("https://data.rlp-tourismus.de/api/v4/universal/db08847a-23bc-41e4-a17c-67b65cab7779","2027-05-06","2027-05-09"):
        ("eu-source-d0ec99d2550c430f","Freienfels","Weinbach / Freienfels"),
}

def reviewed_target(candidate, approved_targets):
    if candidate.get("source_provider") != PROVIDER or candidate.get("country") != "Deutschland":
        return None
    start,end=candidate.get("start"),candidate.get("end")
    match=REVIEWED_2027.get((candidate.get("source"),start,end))
    if not match:return None
    target_id,source_city,target_city=match
    if norm(candidate.get("city"))!=norm(source_city):return None
    for tid,event in approved_targets:
        if (tid==target_id and event.get("country")=="Deutschland" and
            norm(event.get("city"))==norm(target_city) and event.get("start")==start and (event.get("end") or start)==end):
            return target_id
    return None


def main():
    # Existing encrypted test credential was authorised to become the fixed source.
    key=os.environ.get("DZT_API_KEY","").strip()
    if not key:
        print("::warning::Open Data Germany: API-Key fehlt; bisherige Funde bleiben erhalten.")
        return 1
    path=Path("herold-funde.json")
    try:
        existing=json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(existing,list):raise ValueError("invalid queue")
    except (OSError,ValueError):
        print("::warning::Open Data Germany: Fundliste nicht lesbar; keine Änderung.")
        return 1
    client=Client(key)
    fresh,stats=collect(client,date.today())
    merged=merge_queue(existing,fresh)
    if fresh:
        tmp=path.with_suffix(".tmp")
        tmp.write_text(json.dumps(merged,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        tmp.replace(path)
    print("DZT_SUMMARY "+json.dumps({**stats,"licensed_candidates":len(fresh),"queue_added":len(merged)-len(existing)}))
    if stats["partial"] or not stats["details"]:
        print("::warning::Open Data Germany: Teilprüfung oder Ausfall; bestehende Funde bleiben erhalten.")
        return 1
    return 0

if __name__=="__main__":
    sys.exit(main())
