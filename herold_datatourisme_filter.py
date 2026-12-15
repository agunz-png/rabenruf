"""Curate the French feed without touching other sources or approval decisions."""
import argparse
from collections import Counter
from datetime import date
import json
from pathlib import Path
import re
import unicodedata

REVIEW_PATH = Path("herold-datatourisme-pruefung.json")


def normalized(value):
    text = unicodedata.normalize("NFKD", str(value or "").casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.findall(r"[a-z0-9]+", text))


def is_datatourisme(row):
    return normalized(row.get("source_provider")) == "datatourisme" and (
        str(row.get("id") or "").startswith("datatourisme-")
    )


CANCELLED = re.compile(r"^(?:evenement )?(?:annul(?:e|ee|es|ees|ation)|cancelled|abgesagt)\b")
ROUTINE = re.compile(
    r"\b(?:marche (?:traditionnel|hebdomadaire|quotidien|alimentaire|du (?:lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche))"
    r"|(?:lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche) matin marche|vide grenier|24 heures motos)\b"
)
PROGRAMME = re.compile(
    r"^(?:(?:les? |la )?(?:visites?|expositions?|ateliers?|conferences?|concerts?|spectacles?|bal |randonnees?|"
    r"parcours |promenades?|projection|chasse aux tresors|escape game|jeu de piste|jeux de piste|"
    r"animations?|soirees?|dejeuner |diner |balades?|demonstrations?|contes?)\b)"
)
PROGRAMME_SUFFIX = re.compile(
    r"^(?:(?:les? |la |des )?(?:animations?|ateliers?|spectacles?|visites?|concerts?|programme|reconstitutions?)\b)"
)
PERIOD = r"(?:medieval(?:e|es|s)?|medievaux|du moyen age|viking(?:s)?|carolingien(?:ne|s|nes)?)"
PILLAR = r"(?:fetes?|festivals?|marches?|foires?|week ends?|journees?|campements?|camps?|villages?|tournois?|estivales|rencontres?)"
STRONG = re.compile(
    rf"\b{PILLAR} {PERIOD}\b|\b(?:behourd|buhurt)\b|"
    r"\bmedievales(?: (?:de|du|des|d|au|aux|en|20\d{2}))?\b|\b\d+(?:e|eme) medievale\b|"
    r"\b(?:fetes? historiques?|reconstitution historique)\b"
)
ERA = re.compile(rf"\b(?:{PERIOD}|moyen age|vikings et carolingiens)\b")
HISTORIC = re.compile(r"\b(?:fetes? historiques?|reconstitution historique)\b")
NOISE = re.compile(r"\b(?:visite|spectacle|conferences?|balade|grand jeu|atelier)\b")
CONTEXT = re.compile(r"\b(?:dans le cadre|a l occasion|au programme|en marge|participez a)\b")


def word_location(row):
    name = normalized(str(row.get("city") or "").split("(", 1)[0])
    return "domfront" if name == "domfront en poiraie" else name


def matching_primary(candidate, primary):
    """A French source alias cannot create a second task for the same edition."""
    if not is_datatourisme(candidate) or normalized(primary.get("country")) not in ("frankreich", "france"):
        return False
    if not word_location(primary) or word_location(candidate) != word_location(primary):
        return False
    try:
        if range_dates(candidate) != range_dates(primary):
            return False
    except (KeyError, TypeError, ValueError):
        return False
    left, right = normalized(candidate.get("name")), normalized(primary.get("name"))
    if left and left == right:
        return True
    # Both name the same kind of festival, at the same place and full dates.
    # Keep named titles bearing different edition identifiers distinct.
    festival = r"\bfete medievale\b"
    return re.search(festival, left) is not None and re.search(festival, right) is not None and (
        left in ("fete medievale", "grande fete medievale")
        or right in ("fete medievale", "grande fete medievale")
        or left.startswith(right + " ") or right.startswith(left + " ")
        or ("vaudreuil" in left and "vaudreuil" in right and word_location(primary) == "le vaudreuil")
    )


def range_dates(row):
    return date.fromisoformat(row["start"]), date.fromisoformat(row.get("end") or row["start"])


def decision(row):
    title = normalized(row.get("name"))
    desc = str(row.get("info") or "").split("Datenquelle:", 1)[0]
    lead = normalized(re.split(r"[.!?\n]", desc, maxsplit=1)[0])
    detail = normalized(desc)
    if CANCELLED.search(title) or re.match(r"^(?:evenement |cette manifestation )?(?:est )?annul(?:e|ee)\b", lead):
        return "ignore", "abgesagt"
    if ROUTINE.search(title):
        return "ignore", "regulaerer-markt-oder-fremdthema"
    main, sep, suffix = str(row.get("name") or "").partition(",")
    if PROGRAMME.search(title) or (sep and STRONG.search(normalized(main)) and PROGRAMME_SUFFIX.search(normalized(suffix))):
        return "programme", "programm-statt-eigenem-fest"
    hit = STRONG.search(title)
    if hit and (not HISTORIC.fullmatch(hit[0]) or ERA.search(detail)):
        return "keep", ""
    # Description-only inclusion needs a fest-like title and an explicit title
    # sentence, not a passing mention of a festival in a programme blurb.
    if re.search(r"\b(?:fete|festival|marche|foire|week end)\b", title):
        if STRONG.search(lead) and ERA.search(lead) and not CONTEXT.search(lead) and not NOISE.search(lead):
            return "keep", ""
        if STRONG.search(detail) or ERA.search(title):
            return "review", "moegliches-fest-bestaetigen"
    if hit or re.search(r"\b(?:campements?|tournois?|reconstitutions?)\b", title) and ERA.search(detail):
        return "review", "historischen-rahmen-pruefen"
    return "ignore", "kein-klarer-mittelalteranlass"


def parent_alias(candidate, parent):
    if word_location(candidate) != word_location(parent) or not word_location(parent):
        return False
    a, b = range_dates(candidate)
    c, d = range_dates(parent)
    if a > d or c > b:
        return False
    title = normalized(parent["name"])
    if len(title.split()) < 3:
        return False
    candidate_title = normalized(candidate["name"])
    detail = normalized(str(candidate.get("info") or "").split("Datenquelle:", 1)[0])
    return candidate_title.startswith(title + " ") or (
        PROGRAMME.search(candidate_title)
        and re.search(r"\b" + re.escape(title) + r"\b", detail)
    )


def merge_same_weekend(rows):
    # The feed often gives a multi-day festival as one record per day under the
    # same UUID. Keep the first ID; never join different weeks/editions.
    groups = {}
    for row in rows:
        series = re.sub(r"-\d{4}-\d{2}-\d{2}$", "", row["id"])
        groups.setdefault((series, normalized(row["name"]), word_location(row)), []).append(row)
    result = []
    merged = []
    for group in groups.values():
        current = None
        for row in sorted(group, key=lambda r: (r["start"], r["id"])):
            start, end = range_dates(row)
            if current is not None:
                cstart, cend = range_dates(current)
                # Also join adjacent dates within one short continuous edition.
                if (start - cend).days <= 1 and (max(cend, end) - cstart).days <= 3:
                    current = dict(current, end=max(cend, end).isoformat())
                    current["date"] = f'{current["start"]} bis {current["end"]}'
                    # Do not extrapolate hours for one day to the whole edition.
                    if current.get("hours") != row.get("hours"):
                        current.pop("hours", None)
                    merged.append((row["id"], current["id"]))
                    result[-1] = current
                    continue
            current = row
            result.append(current)
    return result, merged


def curate(events):
    untouched = [row for row in events if not is_datatourisme(row)]
    dt = [row for row in events if is_datatourisme(row)]
    votes = [(row, *decision(row)) for row in dt]
    accepted, merged = merge_same_weekend([row for row, verdict, _ in votes if verdict == "keep"])
    counts = Counter(verdict for _, verdict, _ in votes)
    review = []
    for row, verdict, reason in votes:
        if verdict == "programme" and any(parent_alias(row, parent) for parent in accepted):
            counts["programme-in-fest"] += 1
        elif verdict == "review":
            review.append({**{k: row.get(k) for k in ("id", "name", "city", "start", "end", "source")}, "reason": reason})
    primaries = [row for row in untouched if normalized(row.get("source_provider")) == "manual"]
    filtered = []
    for row in accepted:
        if any(matching_primary(row, primary) for primary in primaries):
            counts["bereits-manuell-erfasst"] += 1
            continue
        if re.search(r"\b(?:behourd|buhurt)\b", normalized(row.get("name"))):
            row = dict(row, type="Buhurt")
        filtered.append(row)
    counts["merged-days"] = len(merged)
    return untouched + filtered, sorted(review, key=lambda r: r["id"]), dict(counts), merged


def write_review(rows, seen_ids):
    previous = json.loads(REVIEW_PATH.read_text(encoding="utf-8")) if REVIEW_PATH.exists() else []
    today = date.today().isoformat()
    still_open = [r for r in previous if r["id"] not in seen_ids and (r.get("end") or r["start"]) >= today]
    combined = sorted(still_open + rows, key=lambda r: r["id"])
    REVIEW_PATH.write_text(json.dumps(combined, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Update the local queue; default is read-only.")
    args = parser.parse_args()
    queue = Path("herold-funde.json")
    events = json.loads(queue.read_text(encoding="utf-8"))
    kept, review, counts, _ = curate(events)
    print("DATAtourisme Fundschutz:", sum(map(is_datatourisme, kept)), "passende Vorschläge;", counts)
    if args.apply:
        queue.write_text(json.dumps(kept, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        write_review(review, {r["id"] for r in events if is_datatourisme(r)})


if __name__ == "__main__":
    main()
