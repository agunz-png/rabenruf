import hashlib
import json
import re
import unicodedata
import urllib.request
import time
from datetime import date, datetime
from difflib import SequenceMatcher
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup


VEHI_BASE = "https://vehi-mercatus.fr/calendrier-des-marches/"
MIRIMOR_URL = "https://www.mirimor.ch/kalender/"
FINDLING_URL = "https://fyndling.de/maerkte.html"
FINDLING_CODES = {
    "AD": "Andorra", "AL": "Albanien", "AT": "Österreich", "BA": "Bosnien und Herzegowina",
    "BE": "Belgien", "BG": "Bulgarien", "CH": "Schweiz", "CY": "Zypern",
    "CZ": "Tschechien", "DE": "Deutschland", "DK": "Dänemark", "EE": "Estland",
    "ES": "Spanien", "FI": "Finnland", "FR": "Frankreich", "GB": "Vereinigtes Königreich",
    "GE": "Georgien", "GR": "Griechenland", "HR": "Kroatien", "HU": "Ungarn",
    "IE": "Irland", "IS": "Island", "IT": "Italien", "LI": "Liechtenstein",
    "LT": "Litauen", "LU": "Luxemburg", "LV": "Lettland", "MC": "Monaco",
    "MD": "Moldau", "ME": "Montenegro", "MK": "Nordmazedonien", "MT": "Malta",
    "NL": "Niederlande", "NO": "Norwegen", "PL": "Polen", "PT": "Portugal",
    "RO": "Rumänien", "RS": "Serbien", "SE": "Schweden", "SI": "Slowenien",
    "SK": "Slowakei", "UA": "Ukraine",
}
USER_AGENT = "Mozilla/5.0 Rabenruf-Herold/1.0"
MONTHS = {
    "janvier": 1, "januar": 1, "février": 2, "februar": 2,
    "mars": 3, "märz": 3, "avril": 4, "april": 4,
    "mai": 5, "juin": 6, "juni": 6, "juillet": 7, "juli": 7,
    "août": 8, "august": 8, "septembre": 9, "september": 9,
    "octobre": 10, "oktober": 10, "novembre": 11, "november": 11,
    "décembre": 12, "dezember": 12,
}
SWISS_CANTONS = {
    "AG", "AI", "AR", "BE", "BL", "BS", "FR", "GE", "GL", "GR",
    "JU", "LU", "NE", "NW", "OW", "SG", "SH", "SO", "SZ", "TG",
    "TI", "UR", "VD", "VS", "ZG", "ZH",
}
SWISS_PLACES = (
    "Neuhausen am Rheinfall", "Sils im Domleschg", "Stein am Rhein",
    "Wangen a. Aare", "Wangen a.d.Aare", "Wangen an der Aare", "Saint-Ursanne", "St-Ursanne",
    "Biel/Bienne", "Biel/Nidau", "Le Landeron", "Neuchâtel", "Neuchatel",
    "Schaffhausen", "Winterthur", "Frauenfeld", "Bassersdorf", "Bremgarten",
    "Allmendingen", "Volketswil", "Herrendingen", "Eschenbach", "Fischingen", "Rheineck",
    "Estavayer", "Lenzburg", "Bubikon", "Altstätten", "Kemptthal", "Filzbach",
    "Wattwil", "Burgdorf", "Hallau", "Hinwil", "Zofingen", "Lausen", "Lausanne",
    "Zürich", "Zurich", "Geneve", "Genève", "Grandson", "Buttes",
    "Montreux", "Vevey", "Nyon", "Sion", "Martigny", "Fribourg", "Bulle",
    "Yverdon", "Dachsen", "Eschenz", "Altdorf", "Laupen", "Huttwil", "Zug",
    "Kiesen", "Uster", "Bern", "Basel", "Luzern", "Lucerne", "Neunkirch",
    "Ettiswil", "Köniz", "Koeniz", "Derendingen", "Abtwil", "Riedikon",
)
ITALIAN_REGIONS = {
    "abruzzo", "basilicata", "calabria", "campania", "emilia romagna",
    "friuli venezia giulia", "lazio", "liguria", "lombardia", "marche",
    "molise", "piemonte", "puglia", "sardegna", "sicilia", "toscana",
    "trentino alto adige", "umbria", "valle d'aosta", "veneto",
}
FRENCH_REGIONS = {
    "auvergne rhone alpes", "bourgogne franche comte", "bretagne",
    "centre val de loire", "corse", "grand est", "hauts de france",
    "ile de france", "normandie", "nouvelle aquitaine", "occitanie",
    "pays de la loire", "provence alpes cote d azur",
}


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=40) as response:
        return response.read().decode("utf-8", errors="ignore")


def plain(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def norm(value):
    value = unicodedata.normalize("NFKD", plain(value).lower())
    return "".join(c for c in value if not unicodedata.combining(c))


def parse_iso(value):
    if not value:
        return ""
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        return str(value)[:10] if re.match(r"^20\d{2}-\d{2}-\d{2}$", str(value)) else ""


def event_hours(event):
    """Preserve opening times when a source/API provides them."""
    if not isinstance(event, dict):
        return ""
    for key in ("hours", "opening_hours", "openingHours", "opening_time",
                "openingTime", "uhrzeit", "zeiten", "time"):
        value = plain(event.get(key))
        if value:
            return value[:300]
    start = plain(event.get("time_from") or event.get("start_time") or event.get("startTime"))
    end = plain(event.get("time_to") or event.get("end_time") or event.get("endTime"))
    if start and end:
        return f"{start}–{end}"[:300]
    return start[:300]


def event_record(name, city, country, start, end, source, postcode="", hours=""):
    name, city = plain(name), plain(city)
    if not name or not city or not start:
        return None
    raw_id = f"{country}|{name}|{city}|{start}|{source}".encode("utf-8")
    event = {
        "id": "eu-source-" + hashlib.sha1(raw_id).hexdigest()[:16],
        "name": name[:180],
        "type": "Markt",
        "date": f"{start} bis {end or start}",
        "start": start,
        "end": end or start,
        "country": country,
        "city": city[:100],
        "postcode": plain(postcode),
        "source": source,
    }
    if plain(hours):
        event["hours"] = plain(hours)[:300]
    return event


def domain(value):
    host = urlsplit(str(value or "")).netloc.lower().split("@")[-1].split(":")[0]
    return host.removeprefix("www.")


def jsonld_events(soup, source):
    found = []

    def visit(obj):
        if isinstance(obj, list):
            for item in obj:
                visit(item)
            return
        if not isinstance(obj, dict):
            return
        types = obj.get("@type", [])
        if isinstance(types, str):
            types = [types]
        if any(t.lower() == "event" for t in types):
            location = obj.get("location") or {}
            if isinstance(location, list):
                location = location[0] if location else {}
            address = location.get("address") or {}
            if isinstance(address, str):
                address = {"streetAddress": address}
            country_obj = address.get("addressCountry") or location.get("addressCountry") or ""
            if isinstance(country_obj, dict):
                country_obj = country_obj.get("name", "")
            country = str(country_obj).strip()
            mapping = {"FR": "Frankreich", "France": "Frankreich", "IT": "Italien",
                       "Italy": "Italien", "CH": "Schweiz", "Switzerland": "Schweiz",
                       "Suisse": "Schweiz"}
            country = mapping.get(country, country)
            start = parse_iso(obj.get("startDate"))
            end = parse_iso(obj.get("endDate")) or start
            city = address.get("addressLocality") or location.get("name") or ""
            name = obj.get("name") or ""
            if country in {"Frankreich", "Italien", "Schweiz"}:
                item = event_record(name, city, country, start, end,
                                    obj.get("url") or source,
                                    address.get("postalCode", ""),
                                    event_hours(obj))
                if item:
                    found.append(item)
        for key in ("@graph", "itemListElement", "mainEntity", "events"):
            if key in obj:
                visit(obj[key])

    for script in soup.select('script[type="application/ld+json"]'):
        try:
            visit(json.loads(script.string or script.get_text()))
        except (json.JSONDecodeError, TypeError):
            continue
    return found


def vehi_date(text):
    # Formats include 11.–13.09.2026 and 30.07.–01.08.2027.
    cross_month = re.search(
        r"(?P<d1>\d{1,2})\.(?P<m1>\d{1,2})\.\s*[–—-]\s*"
        r"(?P<d2>\d{1,2})\.(?P<m2>\d{1,2})\.(?P<y>20\d{2})",
        text,
    )
    if cross_month:
        try:
            year = int(cross_month.group("y"))
            return (
                date(year, int(cross_month.group("m1")), int(cross_month.group("d1"))).isoformat(),
                date(year, int(cross_month.group("m2")), int(cross_month.group("d2"))).isoformat(),
            )
        except ValueError:
            return "", ""
    m = re.search(
        r"(?P<d1>\d{1,2})\.?\s*(?:[–—-]\s*(?P<d2>\d{1,2})\.)?"
        r"(?P<m1>\d{1,2})\.(?:(?P<m2>\d{1,2})\.)?(?P<y>20\d{2})",
        text,
    )
    if not m:
        return "", ""
    d1 = int(m.group("d1"))
    d2 = int(m.group("d2") or d1)
    month1 = int(m.group("m1"))
    month2 = int(m.group("m2") or month1)
    year = int(m.group("y"))
    try:
        return date(year, month1, d1).isoformat(), date(year, month2, d2).isoformat()
    except ValueError:
        return "", ""

def country_from_vehi(text, postal):
    t = norm(text)
    if any(region in t for region in ITALIAN_REGIONS) or re.search(
        r"\b(?:umb|tos|sic|fri|ven|pie|cam|pug|lom|laz|sar|mar|lig|cal|abr|emi|mol|bas|val)(?:\.|\b)", t
    ) or any(city in t for city in (
        "foligno", "gubbio", "altamura", "cividale del friuli", "venezia",
        "firenze", "siena", "bologna", "milano", "bergamo", "napoli",
        "lecce", "torino", "verona", "civita di bagnoregio", "assisi",
        "asti", "arezzo", "montecchio", "marostica", "volterra", "lavagna",
        "pisa", "roma", "rome", "ferrara", "mondaino", "servigliano",
        "schluderns", "piazza armerina",
    )) or "italia" in t or "italy" in t or "italien" in t:
        return "Italien"
    if any(region in t for region in FRENCH_REGIONS) or re.search(
        r"\b(?:bret|norm|occ|als|bre|idf|naq|pdl|ara|ges|hdf|cor)(?:\.|\b)", t
    ) or "france" in t or "frankreich" in t:
        return "Frankreich"
    french_places = (
        "ribeauvillé", "ribeauville", "rouen", "courson-monteloup",
        "saint-maximin-la-sainte-baume", "orange", "biot", "falaise",
        "montfort-sur-risle", "le puy-en-velay", "locronan", "semur-en-auxois",
        "aigues-mortes", "coucy-le-château",
    )
    if any(norm(place) in t for place in french_places):
        return "Frankreich"
    swiss_places = (
        "lenzburg", "winterthur", "bubikon", "zug", "zürich", "zurich",
        "schaffhausen", "bremgarten", "grandson", "kiesen", "uster", "derendingen",
        "lausanne", "genève", "geneve", "saint-ursanne", "st-ursanne",
        "le landeron", "biel/nidau", "nidau", "yverdon", "montreux",
        "fribourg", "bulle", "neuchâtel", "neuchatel", "sion", "martigny",
        "aargau", "bern", "berne", "st. gallen", "basel", "lucerne", "luzern",
    )
    if any(norm(place) in t for place in swiss_places) or re.search(
        r"\b(?:suisse|switzerland|schweiz|swiss)\b", t
    ) or re.search(r"\b\d{4}\\s+[\\wÀ-ÿ]", text):
        return "Schweiz"
    if re.search(r"\bfr\b", t) and postal and len(postal) == 5:
        return "Frankreich"
    return ""

def fyndling_dates(text):
    match = re.search(
        r"(?<!\d)(?P<d1>\d{1,2})\.(?P<m1>\d{1,2})\.(?P<y1>20\d{2})"
        r"(?:\s*[–—-]\s*(?P<d2>\d{1,2})\.(?P<m2>\d{1,2})\.(?P<y2>20\d{2}))?",
        plain(text),
    )
    if not match:
        return "", ""
    try:
        start = date(int(match.group("y1")), int(match.group("m1")), int(match.group("d1")))
        end = date(
            int(match.group("y2") or match.group("y1")),
            int(match.group("m2") or match.group("m1")),
            int(match.group("d2") or match.group("d1")),
        )
        if end < start:
            return "", ""
        return start.isoformat(), end.isoformat()
    except ValueError:
        return "", ""




def fyndling_mcp_request(payload, session_id=None):
    body = json.dumps(payload).encode("utf-8")
    headers = {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
    }
    if session_id:
        headers["Mcp-Session-Id"] = session_id
    request = urllib.request.Request("https://fyndling.de/mcp", data=body, headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=45) as response:
        session_id = response.headers.get("Mcp-Session-Id", session_id)
        content_type = response.headers.get("Content-Type", "").lower()
        raw = response.read().decode("utf-8", errors="replace")
    if not raw.strip():
        return None, session_id

    if "text/event-stream" in content_type:
        messages = []
        for line in raw.splitlines():
            if line.startswith("data:"):
                value = line[5:].strip()
                if value and value != "[DONE]":
                    try:
                        messages.append(json.loads(value))
                    except json.JSONDecodeError:
                        continue
        response_message = next(
            (message for message in messages
             if not isinstance(payload, dict) or "id" not in payload or message.get("id") == payload.get("id")),
            messages[-1] if messages else None,
        )
        return response_message, session_id
    return json.loads(raw), session_id


def fyndling_mcp_tool(session_id, request_id, name, arguments):
    message, session_id = fyndling_mcp_request({
        "jsonrpc": "2.0",
        "id": request_id,
        "method": "tools/call",
        "params": {"name": name, "arguments": arguments},
    }, session_id)
    if not message or message.get("error"):
        raise RuntimeError("Fyndling-MCP-Anfrage fehlgeschlagen: " + str((message or {}).get("error", "leere Antwort")))
    result = message.get("result") or {}
    if result.get("isError"):
        raise RuntimeError("Fyndling-MCP-Tool meldet einen Fehler: " + str(result.get("content", "")))
    data = result.get("structuredContent")
    if isinstance(data, dict):
        return data, session_id
    for block in result.get("content", []):
        if block.get("type") == "text":
            try:
                return json.loads(block.get("text", "")), session_id
            except (json.JSONDecodeError, TypeError):
                continue
    raise RuntimeError("Fyndling-MCP lieferte keine lesbare Terminliste.")


def scrape_fyndling_mcp():
    today = date.today()
    date_from = today.isoformat()
    date_to = date(today.year + 2, 12, 31).isoformat()
    init, session_id = fyndling_mcp_request({
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "Rabenruf-Herold", "version": "1.0"},
        },
    })
    if not init or init.get("error"):
        raise RuntimeError("Fyndling-MCP-Initialisierung fehlgeschlagen: " + str((init or {}).get("error", "leere Antwort")))
    _, session_id = fyndling_mcp_request({
        "jsonrpc": "2.0",
        "method": "notifications/initialized",
    }, session_id)

    results = []
    offset = 0
    request_id = 2
    total = None
    while True:
        page, session_id = fyndling_mcp_tool(session_id, request_id, "list_events", {
            "category": "market",
            "date_from": date_from,
            "date_to": date_to,
            "limit": 100,
            "offset": offset,
            "include_cancelled": False,
            "dedupe": True,
        })
        request_id += 1
        events = page.get("events", [])
        if not isinstance(events, list):
            raise RuntimeError("Fyndling-MCP-Antwort enthält keine Ereignisliste.")
        if total is None:
            total = int(page.get("total", len(events)) or 0)

        for event in events:
            if not isinstance(event, dict) or event.get("cancelled"):
                continue
            country_code = str(event.get("country") or "").strip().upper()
            country = FINDLING_CODES.get(country_code)
            if not country:
                continue
            start = parse_iso(event.get("date_from"))
            end = parse_iso(event.get("date_to")) or start
            if not start or not end or end < today.isoformat():
                continue
            city = plain(event.get("ort", ""))
            name = plain(event.get("name", ""))
            if not city or not name:
                continue
            source_url = plain(event.get("source_url", ""))
            detail_url = plain(event.get("fyndling_url", "")) or source_url or FINDLING_URL
            item = event_record(
                name, city, country, start, end, detail_url, event.get("plz", ""),
                event_hours(event),
            )
            if not item:
                continue
            if event.get("venue"):
                item["venue"] = plain(event["venue"])[:180]
            if event.get("description"):
                item["info"] = plain(event["description"])[:1200]
            if source_url and domain(source_url) != "fyndling.de":
                item["website"] = source_url
                item["websites"] = [source_url]
            try:
                lat, lng = float(event.get("lat")), float(event.get("lon"))
                if -90 <= lat <= 90 and -180 <= lng <= 180:
                    item["lat"], item["lng"] = lat, lng
            except (TypeError, ValueError):
                pass
            results.append(item)

        offset += len(events)
        if not page.get("has_more") or not events or offset >= total:
            break
        if request_id > 60:
            raise RuntimeError("Fyndling-MCP-Paginierung überschritt das sichere Anfrage-Limit.")
        time.sleep(1.05)

    unique = {}
    for item in results:
        unique[(norm(item["name"]), norm(item["city"]), item["start"])] = item
    print(f"Fyndling-MCP Markttermine {date_from} bis {date_to}: {len(unique)} eindeutige Funde (API meldet {total})")
    return list(unique.values())


def scrape_fyndling():
    try:
        return scrape_fyndling_mcp()
    except Exception as exc:
        print(f"Fyndling-MCP nicht verfügbar, HTML-Fallback wird verwendet: {exc}")
        return scrape_fyndling_html()


def scrape_fyndling_html():
    """Read Fyndling's public medieval-market listing as unapproved Herold leads."""
    try:
        soup = BeautifulSoup(fetch(FINDLING_URL), "html.parser")
    except Exception as exc:
        print(f"Fyndling: Abruf fehlgeschlagen: {exc}")
        return []

    results = []
    for row in soup.find_all("tr"):
        cells = row.find_all(["td", "th"], recursive=False)
        if len(cells) < 3:
            continue
        date_text = plain(cells[0].get_text(" ", strip=True))
        start, end = fyndling_dates(date_text)
        if not start or (end or start) < date.today().isoformat():
            continue

        event_link = next(
            (link for link in row.find_all("a", href=True)
             if re.search(r"/e/[A-Za-z0-9_-]+", link["href"])),
            None,
        )
        if not event_link:
            continue
        name = plain(event_link.get_text(" ", strip=True))
        location_text = plain(cells[-1].get_text(" ", strip=True))
        code_match = re.search(r"\b(" + "|".join(FINDLING_CODES) + r")\s*\)?\s*$", location_text)
        country = FINDLING_CODES.get(code_match.group(1)) if code_match else ""
        if not country and re.search(r"\b\d{5}\s+\S", location_text):
            country = "Deutschland"
        if not country:
            continue

        city = location_text
        if code_match:
            city = location_text[:code_match.start()]
        city = re.sub(r"\s*\([^)]*(?:\)|$)\s*$", "", city)
        city = re.sub(r"^\d{4,6}\s+", "", city).strip(" ,")
        city = re.sub(r"\s+", " ", city)
        if not name or not city:
            continue
        source = urljoin(FINDLING_URL, event_link["href"])
        item = event_record(name, city, country, start, end, source)
        if item:
            results.append(item)

    unique = {}
    for item in results:
        key = (norm(item["name"]), norm(item["city"]), item["start"])
        unique[key] = item
    print(f"Fyndling Mittelaltermärkte: {len(unique)} Funde")
    return list(unique.values())


def scrape_vehi():
    results = []
    today_year = date.today().year
    # The annual Vehi pages expose the whole Europe list for each year.
    for year in range(today_year, today_year + 3):
        url = f"{VEHI_BASE}{year}/"
        try:
            soup = BeautifulSoup(fetch(url), "html.parser")
        except Exception as exc:
            print(f"Vehi Mercatus {year}: Abruf fehlgeschlagen: {exc}")
            continue

        year_results = jsonld_events(soup, url)
        # Listings are .mk-event-card articles, with title, locality and date
        # in separate elements (the event cards are not reliably plain links).
        for card in soup.select(".mk-event-card"):
            title_node = card.select_one(".mk-event-card-name")
            if not title_node:
                continue
            name = plain(title_node.get_text(" ", strip=True))
            meta = [plain(node.get_text(" ", strip=True))
                    for node in card.select(".mk-event-card-meta-item")]
            if not name or len(meta) < 2:
                continue
            city_line = meta[0]
            date_text = next((value for value in meta[1:] if re.search(r"20\d{2}", value)), "")
            start, end = vehi_date(date_text)
            if not start or (end or start) < date.today().isoformat():
                continue
            city = plain(city_line.split(",")[0]).strip(" ,–-")
            country = country_from_vehi(city_line, "")
            if not country or not city:
                continue
            source = card.get("href") or url
            if source.startswith("/"):
                source = "https://vehi-mercatus.fr" + source
            item = event_record(name, city, country, start, end, source)
            if item:
                year_results.append(item)

        # De-duplicate schema markup and listing rows.
        unique = {}
        for item in year_results:
            unique[(item["name"].lower(), item["city"].lower(), item["start"])] = item
        results.extend(unique.values())
        print(f"Vehi Mercatus {year}: {len(unique)} Funde")
    return results


def month_context(text, year, month):
    normalized = norm(text)
    year_match = re.search(r"\b(20\d{2})\b", normalized)
    if year_match:
        year = int(year_match.group(1))
    for name, number in MONTHS.items():
        if re.search(rf"\b{re.escape(norm(name))}\b", normalized):
            month = number
            break
    return year, month


def mirimor_date(text, year, month):
    text = plain(text)
    # Examples: 25-27.09, 30.10-01.11, 10.10, 05, 12, 18, 19.
    m = re.search(
        r"(?<!\d)(\d{1,2})(?:\s*[-–]\s*(\d{1,2}))?\.(\d{1,2})"
        r"(?:\s*[-–]\s*(\d{1,2})\.(\d{1,2}))?(?:\.(20\d{2}))?",
        text,
    )
    if m:
        d1 = int(m.group(1))
        d2 = int(m.group(2) or m.group(1))
        m1 = int(m.group(3) or month)
        d3 = int(m.group(4) or d2)
        m2 = int(m.group(5) or m1)
        yr = int(m.group(6) or year)
        try:
            return date(yr, m1, d1).isoformat(), date(yr, m2, d3).isoformat()
        except ValueError:
            return "", ""
    # Occasionally Mirimor lists several isolated days, e.g. "05, 12, 18, 19".
    day = re.match(r"^\s*(\d{1,2})\s*$", text)
    if day and year and month:
        try:
            value = date(year, month, int(day.group(1))).isoformat()
            return value, value
        except ValueError:
            pass
    return "", ""


def mirimor_canton(text):
    upper = text.upper()
    for canton in SWISS_CANTONS:
        # Mirimor commonly puts the canton abbreviation after the locality,
        # e.g. "8608 Bubikon ZH" or "Eschenbach LU". Search the full event
        # block too, because some entries place the location on a separate line.
        if re.search(rf"\b{canton}\b", upper):
            return canton
    # Some listings omit the canton abbreviation entirely.
    normalized = norm(text)
    if any(norm(place) in normalized for place in SWISS_PLACES):
        return "Schweiz"
    # Swiss postcodes have four digits. Exclude known neighbouring-country
    # listings on Mirimor (which notes that the calendar has a few exceptions).
    if re.search(r"\b\d{4}\s+[\wÀ-ÿ]", text) and not re.search(
        r"(?i)\b(?:deutschland|germany|österreich|austria|frankreich|france|italien|italy|südtirol|south tyrol)\b|\b(?:bad säckingen|weil am rhein)\b",
        text,
    ):
        return "Schweiz"
    return ""


def mirimor_city(text):
    normalized = norm(text)
    # Prefer the municipality after a venue/street comma, and the town after
    # "bei" when Mirimor gives a smaller locality plus its nearby municipality.
    candidates = [normalized.rsplit(",", 1)[-1]]
    if " bei " in normalized:
        candidates.insert(0, normalized.rsplit(" bei ", 1)[-1])
    for candidate in candidates:
        match = next((place for place in sorted(SWISS_PLACES, key=len, reverse=True)
                      if norm(place) in candidate), "")
        if match:
            return match
    return next((place for place in sorted(SWISS_PLACES, key=len, reverse=True)
                 if norm(place) in normalized), "")


def scrape_mirimor():
    try:
        soup = BeautifulSoup(fetch(MIRIMOR_URL), "html.parser")
    except Exception as exc:
        print(f"Mirimor: Abruf fehlgeschlagen: {exc}")
        return []

    results = jsonld_events(soup, MIRIMOR_URL)
    year, month = date.today().year, date.today().month
    seen_text = set()

    # Walk visible text in document order so month/year headings provide context.
    for node in soup.find_all(string=True):
        value = plain(node)
        if not value:
            continue
        if re.search(r"20\d{2}", value) or any(norm(m) in norm(value) for m in MONTHS):
            year, month = month_context(value, year, month)
        start, end = mirimor_date(value, year, month)
        if not start:
            continue

        # Select the smallest card/container that has one date and its location.
        container = node.parent
        for _ in range(5):
            if not container or not getattr(container, "get_text", None):
                break
            text = plain(container.get_text(" ", strip=True))
            date_count = len(re.findall(
                r"\b\d{1,2}(?:\s*[-–]\s*\d{1,2})?\.\d{1,2}(?:\.20\d{2})?",
                text,
            ))
            if date_count == 1 and len(text) <= 900 and mirimor_canton(text):
                break
            container = container.parent
        if not container:
            continue
        block = plain(container.get_text(" ", strip=True))
        if block in seen_text or not mirimor_canton(block):
            continue
        seen_text.add(block)
        # Derive event title and city from the location/canton text.
        parts = [plain(x) for x in container.stripped_strings if plain(x)]
        # Mirimor marks workshops, meals, courses and similar listings as
        # "Sonstiges". This source is being used here for markets and festivals.
        if any(re.fullmatch(r"Sonstiges", part, re.I) for part in parts):
            continue
        parts = [p for p in parts if not re.fullmatch(r"(?:Sonstiges|Markt|Image)", p, re.I)]
        title = ""
        for part in parts:
            if part == value or mirimor_date(part, year, month)[0]:
                continue
            if any(word in norm(part) for word in (
                "markt", "march", "medieval", "mittelalter", "spectacle",
                "spektakel", "fete", "festival", "tournoi", "handwerker",
            )):
                title = part
                break
        if not title:
            title = next((p for p in parts if len(p) > 8 and not re.search(r"\b\d{4}\b", p)), "")
        canton = mirimor_canton(block)
        canton_pattern = r"\b(?:" + "|".join(sorted(SWISS_CANTONS)) + r")\b"
        location_line = next((p for p in parts if re.search(canton_pattern, p, re.I)), "")
        if location_line:
            city = mirimor_city(location_line)
            if not city:
                cleaned = re.sub(r"\b\d{4}\b", "", location_line)
                cleaned = re.sub(canton_pattern, "", cleaned, flags=re.I)
                cleaned = plain(re.sub(r"^[,\s]+|[,\s]+$", "", cleaned))
                city = cleaned.split(",")[-1].strip() if "," in cleaned else cleaned
        else:
            city = mirimor_city(block)
            if not city:
                postal_line = next((p for p in parts if re.search(r"\b\d{4}\s+[\wÀ-ÿ]", p)), "")
                postal_match = re.search(r"\b\d{4}\s+(.+)$", postal_line)
                city = plain(postal_match.group(1)) if postal_match else ""
        if not title or not city or re.search(
            r"(?i)\b(?:kalender|termine|veranstaltungen|kein mittelaltermarkt|kein markt)\b", title
        ):
            continue
        item = event_record(title, city, "Schweiz", start, end, MIRIMOR_URL)
        if item:
            item["websites"] = [
                href for link in container.find_all("a", href=True)
                if (href := plain(link.get("href"))).startswith(("https://", "http://"))
                and domain(href) not in {"mirimor.ch", "www.mirimor.ch"}
                and not href.lower().endswith(".pdf")
            ]
            item["website"] = item["websites"][0] if item["websites"] else ""
        if item and (item["end"] or item["start"]) >= date.today().isoformat():
            results.append(item)

    unique = {}
    for item in results:
        unique[(item["name"].lower(), item["city"].lower(), item["start"])] = item
    print(f"Mirimor Schweiz (Märkte/Feste): {len(unique)} Funde")
    final_results = list(unique.values())
    for item in final_results:
        item["source_provider"] = "Mirimor"
    return final_results


def event_key(item):
    return (
        norm(item.get("name", "")),
        norm(item.get("city", "")),
        item.get("start", ""),
    )


def load_app_events():
    """Read current calendar entries so source imports do not create duplicates."""
    try:
        with open("index.html", "r", encoding="utf-8") as handle:
            content = handle.read()
    except OSError:
        return []

    events_in_app = []
    for block in re.findall(r"\{.*?\}", content, re.S):
        name = re.search(r"name:\s*[\"']([^\"']+)[\"']", block)
        start = re.search(r"start:\s*[\"'](20\d{2}-\d{2}-\d{2})[\"']", block)
        city = re.search(r"city:\s*[\"']([^\"']*)[\"']", block)
        if name and start and city:
            website = re.search(r"website:\s*[\"'](https?://[^\"']+)[\"']", block)
            events_in_app.append({
                "name": name.group(1),
                "city": city.group(1),
                "start": start.group(1),
                "websites": [website.group(1)] if website else [],
            })
    return events_in_app


SOURCE_DOMAINS = {
    domain(MIRIMOR_URL),
    domain(VEHI_BASE),
    "fyndling.de",
    "mittelalterkalender.info",
    "mittelaltermarkt-info.de",
    "datatourisme.fr",
}


def event_range(item):
    start_text = parse_iso(item.get("start"))
    end_text = parse_iso(item.get("end")) or start_text
    if not start_text:
        return None, None
    try:
        return date.fromisoformat(start_text), date.fromisoformat(end_text)
    except ValueError:
        return None, None


def organizer_domains(item):
    urls = [item.get("source", ""), item.get("website", "")]
    urls.extend(item.get("websites", []) or [])
    return {
        domain(url) for url in urls
        if domain(url) and domain(url) not in SOURCE_DOMAINS
    }


def same_event(left, right):
    if any(x.get("source_provider") == "Open Data Germany" for x in (left,right)):
        from herold_edition_match import edition_evidence, date_range, norm as edition_norm
        if not edition_norm(left.get("country")) or edition_norm(left.get("country")) != edition_norm(right.get("country")):
            return False
        if not date_range(left) or date_range(left) != date_range(right):
            return False
        # No city-only or partial-date matching for DZT. Keep ambiguous aliases
        # for the normal calendar review, rather than dropping them silently.
        return edition_evidence(left,right)==2
    left_name, right_name = norm(left.get("name", "")), norm(right.get("name", ""))
    left_city, right_city = norm(left.get("city", "")), norm(right.get("city", ""))
    if not left_name or not right_name or not left_city or not right_city:
        return False

    name_similarity = SequenceMatcher(None, left_name, right_name).ratio()
    if left_city != right_city:
        return False

    left_start, left_end = event_range(left)
    right_start, right_end = event_range(right)
    overlapping_dates = bool(
        left_start and left_end and right_start and right_end
        and left_start <= right_end and right_start <= left_end
    )
    same_official_site = bool(organizer_domains(left) & organizer_domains(right))

    if name_similarity >= 0.90 and overlapping_dates:
        return True

    return name_similarity >= 0.86 and overlapping_dates and same_official_site


def is_manual_event(item):
    return norm(item.get("source_provider", "")) == "manual" or str(item.get("id") or "").startswith("manual-")


def source_priority(item):
    provider = norm(item.get("source_provider", ""))
    if item.get("source_provider") == "Open Data Germany":
        return 20
    if provider == "mirimor" or domain(item.get("source", "")) == domain(MIRIMOR_URL):
        return 0
    if domain(item.get("source", "")) in SOURCE_DOMAINS:
        return 10
    return -10


def detail_score(item):
    return sum(bool(item.get(field)) for field in (
        "website", "websites", "venue", "postcode", "info", "lat", "lng"
    ))


def deduplicate_events(events):
    kept = []
    removed = 0
    ordered = sorted(
        enumerate(events),
        key=lambda pair: (
            not is_manual_event(pair[1]),
            source_priority(pair[1]),
            -detail_score(pair[1]),
            pair[0],
        ),
    )
    for _, candidate in ordered:
        match_index = next(
            (index for index, current in enumerate(kept)
             if not (is_manual_event(candidate) and is_manual_event(current)
                     and candidate.get("id") != current.get("id"))
             and same_event(candidate, current)),
            None,
        )
        if match_index is None:
            kept.append(candidate)
        else:
            removed += 1
    return kept, removed


# Verified source alias for the 2027 Luhmühlen MPS, not Rastede.
# Scope to this stable source ID and edition; other places/dates are untouched.
def correct_verified_luhmuehlen(item):
    if (item.get("id") == "eu-source-93cdf1f5685d22e6"
            and item.get("country") == "Deutschland"
            and item.get("city") == "Luhmühlen"
            and item.get("start") == "2027-09-04"
            and item.get("end") == "2027-09-05"
            and item.get("source") == "https://fyndling.de/e/2d47c859614666ed"):
        item = dict(item)
        url = "https://www.spectaculum.de/termine/luhmuehlen/"
        item.update(city="Salzhausen-Luhmühlen", website=url, websites=[url],
                    event_id="mittelalterkalender-71ce79ad183792fa")
        # Never reuse opening times from the incorrect source.
        if (item.get("hoursReview") or {}).get("source") != url:
            item.pop("hoursReview", None)
    return item


def main():
    try:
        with open("herold-funde.json", "r", encoding="utf-8") as handle:
            existing = json.load(handle)
    except (FileNotFoundError, json.JSONDecodeError):
        existing = []

    app_events = load_app_events()

    # Remove malformed page headings left by earlier Mirimor parser runs.
    existing = [
        item for item in existing
        if not (
            item.get("source") == MIRIMOR_URL
            and any(word in norm(item.get("name", "")) for word in (
                "kalender", "termine", "veranstaltungen",
                "kein mittelaltermarkt", "kein markt",
            ))
        )
        and not str(item.get("source", "")).startswith(VEHI_BASE)
        and "fyndling.de" not in domain(item.get("source", ""))
    ]

    # Mirimor is the preferred calendar for Swiss findings. Other sources
    # remain active for European events outside Mirimor's coverage.
    scraped = [correct_verified_luhmuehlen(item) for item in
               scrape_mirimor() + scrape_vehi() + scrape_fyndling()]
    fresh = [
        candidate for candidate in scraped
        if (candidate.get("end") or candidate.get("start") or "9999-12-31")
        >= date.today().isoformat()
        and not any(same_event(candidate, approved) for approved in app_events)
    ]

    combined, removed = deduplicate_events(fresh + existing)
    with open("herold-funde.json", "w", encoding="utf-8") as handle:
        json.dump(combined, handle, ensure_ascii=False, indent=2)

    print("Neue Funde aus Mirimor, Vehi Mercatus und Fyndling:", len(fresh))
    print("Doppelte Herold-Funde zusammengeführt:", removed)
    print("Herold-Funde insgesamt:", len(combined))




if __name__ == "__main__":
    main()
