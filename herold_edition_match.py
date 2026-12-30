"""Conservative matching: exact edition or a review suggestion; never merge weekends."""
import re
import unicodedata


def norm(value):
    return re.sub(r"[^a-z0-9]+", " ", "".join(
        c for c in unicodedata.normalize("NFKD", str(value or "")).lower().replace("ß", "ss")
        if not unicodedata.combining(c))).strip()


def date_range(event):
    start = str(event.get("start") or "")
    end = str(event.get("end") or start)
    return (start, end) if re.fullmatch(r"20\d{2}-\d{2}-\d{2}", start) and re.fullmatch(r"20\d{2}-\d{2}-\d{2}", end) and start <= end else None


def edition_evidence(a, b):
    """Return 2 for a strong same-edition match, 1 for review, 0 otherwise."""
    country = norm(a.get("country"))
    if not country or country != norm(b.get("country")):
        return 0
    x, y = date_range(a), date_range(b)
    if not x or not y or x[1] < y[0] or y[1] < x[0]:
        return 0
    exact = x == y

    def title(e):
        t = re.sub(r"\bmittelalterlich(?:es|e|er)? phantasie spectaculum\b", "mps", norm(e.get("name")))
        return re.sub(r"\s+", " ", re.sub(r"\b20\d{2}\b", "", re.sub(r"^\d+\s+", "", t))).strip()

    def city(e):
        c = norm(e.get("city"))
        if country == "schweiz":
            c = re.sub(r"\b(?:ag|ai|ar|be|bl|bs|fr|ge|gl|gr|ju|lu|ne|nw|ow|sg|sh|so|sz|tg|ti|ur|vd|vs|zg|zh)$", "", c).strip()
        return c

    def whole(s, v):
        return bool(v and f" {v} " in f" {s} ")

    c, d, t, u = city(a), city(b), title(a), title(b)
    if not all((c, d, t, u)):
        return 0
    def near_city(x, y):
        if x == y:
            return True
        if min(len(x),len(y)) < 6 or abs(len(x)-len(y)) > 1:
            return False
        if len(x)==len(y):
            return sum(a!=b for a,b in zip(x,y))<=1
        longer,shorter=(x,y) if len(x)>len(y) else (y,x)
        return any(longer[:i]+longer[i+1:]==shorter for i in range(len(longer)))
    related = c == d or near_city(c,d) or len(c) >= 4 and len(d) >= 4 and (whole(c,d) or whole(d,c) or whole(t,d) or whole(u,c))
    v, w = norm(a.get("venue")), norm(b.get("venue"))
    generic_venue = r"^(altstadt|innenstadt|marktplatz|stadtpark|schlosspark|festplatz|festwiese|burg|schloss|park)$"
    same_venue = len(v) >= 8 and v == w and not re.fullmatch(generic_venue,v)
    distinct_venue = len(v) >= 8 and len(w) >= 8 and v != w and not whole(v,w) and not whole(w,v) and not re.fullmatch(generic_venue,v) and not re.fullmatch(generic_venue,w)
    pa, pb = (re.sub(r"\s","",str(e.get("postcode") or "")) for e in (a,b))
    zip_conflict = pa and pb and pa != pb

    def significant(s):
        return [k for k in s.split() if len(k)>=4 and not re.fullmatch(
          r"(mittelalter.*|historisch.*|ritter.*|markt.*|fest.*|spektakel|spectaculum|festival|schloss|burg|kloster|oster.*|pfingst.*|weihnacht.*|advent.*|phantasie|fantasy|phantastisch.*|kunsthandwerk.*|tage|turnier|wochenende|grosse|veranstaltung|mittelalterlich.*)",k)]

    ta,tb=significant(t),significant(u)
    shared=[k for k in ta if k in tb]
    same_core=bool(ta and tb and ta==tb)
    distinct_core=same_core and any(not whole(c,k) and not whole(d,k) for k in ta)

    def site(e):
        return re.split(r"[?#]",re.sub(r"^https?://(?:www\.)?","",str(e.get("website") or "").lower()))[0].rstrip("/")

    sa,sb=site(a),site(b)
    path="/".join(sa.split("/")[1:])
    specific_site=bool(sa and sa==sb and len(path)>=6 and not re.search(r"(^|/)(?:termine|events|veranstaltungen|terminuebersicht|kalender|home|index|5vents)(?:\.[a-z]+)?$",path) and not re.search(r"(?:facebook\.com|fyndling\.de|mittelalterkalender\.info)",sa))
    if distinct_venue and not any(not whole(c,k) and not whole(d,k) for k in shared) and t!=u and not specific_site:
        return 0
    if exact and not zip_conflict and not distinct_venue and (
        (c==d and t in ("mps","mps "+c,"retro mps "+c) and u in ("mps","mps "+d,"retro mps "+d)) or
        ((c==d or same_venue) and distinct_core) or
        (same_venue and t==u) or
        (specific_site and (c==d or same_venue) and (shared or t==u))):
        return 2
    if same_venue and (not zip_conflict or shared):
        return 1
    if related and (t==u or shared or specific_site or t in u or u in t or
                    re.search(r"(?:mittelalter|ritter|mps)",t) and re.search(r"(?:mittelalter|ritter|mps)",u)):
        return 1
    if exact and same_core and any(len(k)>=5 for k in ta):
        return 1
    if exact and shared and any(len(k)>=6 for k in shared) and (len(ta)==1 or len(tb)==1 or len(shared)>=2):
        return 1
    return 0


def exact_approved_target(candidate, approved_targets):
    """Unique strong target only. Ambiguity stays in the queue."""
    matches={target_id for target_id,event in approved_targets if edition_evidence(candidate,event)==2}
    return next(iter(matches)) if len(matches)==1 else None
