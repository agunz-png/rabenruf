"""Add future French medieval events from DATAtourisme to the Herold queue.

DATATourisme API credentials are supplied as the GitHub Actions secret
DATATOURISME_API_KEY. The key is never written to files or logs.
"""

import json
import os
import re
import sys
import time
from datetime import date
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

from herold_weitere_quellen import deduplicate_events, load_app_events, same_event


API_URL = "https://api.datatourisme.fr/v1/entertainmentAndEvent"
SOURCE_ROOT = "https://www.datatourisme.fr/"
SEARCH = 'médiéval OR médiévale OR médiévaux OR medieval OR "marché médiéval" OR "fête médiévale" OR "festival médiéval"'
FIELDS = "uuid,uri,label,type,isLocatedAt,takesPlaceAt,hasDescription,hasBeenCreatedBy,lastUpdate,hasContact,hasBookingContact,hasCommunicationContact"
PAGE_LIMIT = 6


def text(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return re.sub(r"\s+", " ", value).strip()
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        return next((text(part) for part in value if text(part)), "")
    if isinstance(value, dict):
        for key in ("@fr", "fr", "label", "name", "value", "@value"):
            if key in value and text(value[key]):
                return text(value[key])
    return ""


def first_dict(value):
    if isinstance(value, list):
        return next((item for item in value if isinstance(item, dict)), {})
    return value if isinstance(value, dict) else {}


def get_address(place):
    address = first_dict(place.get("address"))
    city = text(address.get("addressLocality"))
    if not city:
        city = text(first_dict(address.get("hasAddressCity")).get("label"))
    postcode = text(address.get("postalCode"))
    country_labels = []
    node = address.get("hasAddressCity")
    for _ in range(5):
        node = first_dict(node)
        if not node:
            break
        label = text(node.get("label"))
        if label:
            country_labels.append(label.casefold())
        node = node.get("isPartOfCountry") or node.get("isPartOfDepartment") or node.get("isPartOfRegion")
    country = text(address.get("addressCountry")).casefold()
    labels = " ".join(country_labels + [country])
    is_france = any(value in labels for value in ("france", "français", "france métropolitaine"))
    # DATAtourisme is a French national tourism dataset. A five-digit French
    # postcode is a fallback when its normalized country relation is absent.
    if not is_france and not re.fullmatch(r"\d{5}", postcode):
        return "", ""
    return city, postcode


def iso_date(value):
    match = re.match(r"^(20\d{2}-\d{2}-\d{2})", text(value))
    if not match:
        return ""
    try:
        return date.fromisoformat(match.group(1)).isoformat()
    except ValueError:
        return ""


def geo(place):
    point = first_dict(place.get("geo") or place.get("geoPoint"))
    lat = point.get("latitude", point.get("lat"))
    lng = point.get("longitude", point.get("lon", point.get("long")))
    try:
        lat, lng = float(lat), float(lng)
        if 41 <= lat <= 52 and -6 <= lng <= 10:
            return lat, lng
    except (TypeError, ValueError):
        pass
    return None, None


def organizer_url(event):
    for field in ("hasContact", "hasBookingContact", "hasCommunicationContact"):
        for contact in event.get(field) or []:
            if not isinstance(contact, dict):
                continue
            url = text(contact.get("homepage") or contact.get("website"))
            if url.startswith(("https://", "http://")):
                return url
    return ""


def descriptions(event):
    for item in event.get("hasDescription") or []:
        if isinstance(item, dict):
            for field in ("shortDescription", "abstract", "description"):
                value = text(item.get(field))
                if value:
                    return value[:700]
    return ""


def creator(event):
    creators = event.get("hasBeenCreatedBy") or []
    if isinstance(creators, dict):
        creators = [creators]
    if not isinstance(creators, list):
        return ""
    return next((text(item.get("label") or item.get("legalName")) for item in creators
                 if isinstance(item, dict) and text(item.get("label") or item.get("legalName"))), "")


def to_events(event):
    if not isinstance(event, dict):
        return []
    name = text(event.get("label"))
    uuid = text(event.get("uuid"))
    if not name or not uuid:
        return []
    place = first_dict(event.get("isLocatedAt"))
    city, postcode = get_address(place)
    if not city:
        return []
    lat, lng = geo(place)
    periods = event.get("takesPlaceAt") or []
    if isinstance(periods, dict):
        periods = [periods]
    if not periods:
        return []
    today = date.today().isoformat()
    out = []
    page_url = text(event.get("uri"))
    if not page_url.startswith(("https://", "http://")):
        page_url = SOURCE_ROOT
    website = organizer_url(event)
    detail = descriptions(event)
    publisher = creator(event)
    updated = iso_date(event.get("lastUpdate"))
    for period in periods:
        if not isinstance(period, dict):
            continue
        start = iso_date(period.get("startDate"))
        end = iso_date(period.get("endDate")) or start
        if not start or end < today or end < start:
            continue
        hours = ""
        start_time = text(period.get("startTime"))[-8:]
        end_time = text(period.get("endTime"))[-8:]
        if re.match(r"^\d{2}:\d{2}", start_time):
            hours = start_time[:5]
            if re.match(r"^\d{2}:\d{2}", end_time):
                hours += "–" + end_time[:5]
        info_parts = [detail] if detail else []
        attribution = "Datenquelle: DATAtourisme"
        if publisher:
            attribution += f"; Datenanbieter: {publisher}"
        if updated:
            attribution += f"; Datenstand: {updated}"
        info_parts.append(attribution)
        record = {
            "id": f"datatourisme-{uuid}-{start}",
            "name": name[:180],
            "type": "Markt",
            "date": f"{start} bis {end}",
            "start": start,
            "end": end,
            "country": "Frankreich",
            "city": city[:100],
            "postcode": postcode,
            "source": page_url,
            "source_provider": "DATAtourisme",
            "source_creator": publisher,
            "source_updated_at": updated,
            "source_attribution": attribution,
            "website": website,
            "websites": [website] if website else [],
            "info": "\n".join(info_parts)[:1200],
        }
        if hours:
            record["hours"] = hours
        if lat is not None and lng is not None:
            record["lat"], record["lng"] = lat, lng
        out.append(record)
    return out


def fetch_candidates(api_key):
    params = {"search": SEARCH, "lang": "fr", "page_size": 100, "fields": FIELDS}
    url = API_URL + "?" + urlencode(params)
    headers = {"X-API-Key": api_key, "Accept": "application/json", "User-Agent": "Rabenruf-Herold/1.0"}
    collected = {}
    for page in range(PAGE_LIMIT):
        if urlparse(url).netloc != "api.datatourisme.fr":
            raise RuntimeError("DATAtourisme API returned an unexpected pagination host.")
        request = Request(url, headers=headers)
        try:
            with urlopen(request, timeout=45) as response:
                payload = json.load(response)
        except HTTPError as exc:
            if exc.code == 401 or exc.code == 403:
                raise RuntimeError(f"DATAtourisme refused the API key (HTTP {exc.code}). Check the GitHub secret.") from exc
            raise RuntimeError(f"DATAtourisme API returned HTTP {exc.code}.") from exc
        except (URLError, TimeoutError) as exc:
            raise RuntimeError(f"DATAtourisme API could not be reached: {exc}") from exc
        objects = payload.get("objects", [])
        if not isinstance(objects, list):
            raise RuntimeError("Unexpected DATAtourisme response: objects is not a list.")
        for source_event in objects:
            for record in to_events(source_event):
                collected[record["id"]] = record
        next_url = (payload.get("meta") or {}).get("next")
        if not next_url or not objects:
            break
        url = next_url
        time.sleep(0.25)
    return list(collected.values())


def main():
    api_key = os.environ.get("DATATOURISME_API_KEY", "").strip()
    if not api_key:
        print("DATAtourisme: GitHub Actions secret DATATOURISME_API_KEY fehlt; Quelle wird übersprungen.")
        return 0
    try:
        fresh = fetch_candidates(api_key)
    except (RuntimeError, json.JSONDecodeError) as exc:
        # An unavailable optional source must not stop the remaining checks.
        print(f"DATAtourisme übersprungen; vorhandene Funde bleiben erhalten: {exc}", file=sys.stderr)
        return 0
    existing = []
    try:
        with open("herold-funde.json", encoding="utf-8") as handle:
            existing = json.load(handle)
        if not isinstance(existing, list):
            existing = []
    except (OSError, json.JSONDecodeError):
        pass
    app_events = load_app_events()
    fresh = [candidate for candidate in fresh
             if not any(same_event(candidate, approved) for approved in app_events)]
    # The paginated response is capped: absence is not evidence a find was withdrawn.
    fresh_ids = {item["id"] for item in fresh}
    combined, removed = deduplicate_events(
        fresh + [item for item in existing if item.get("id") not in fresh_ids
                 or item.get("source_provider") != "DATAtourisme"]
    )
    with open("herold-funde.json", "w", encoding="utf-8") as handle:
        json.dump(combined, handle, ensure_ascii=False, indent=2)
    print(f"DATAtourisme Frankreich: {len(fresh)} neue/aktuelle Kandidaten; {removed} Dubletten entfernt.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"DATAtourisme-Import fehlgeschlagen: {exc}", file=sys.stderr)
        sys.exit(1)
