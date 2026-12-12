#!/usr/bin/env python3
"""Download FC Barcelona players from Wikidata and write the CSV sources in src/data/.

Usage: python scripts/fetch_wikidata.py

Rows listed in src/data/excluded.csv are skipped, and values in
src/data/overrides.csv replace what Wikidata says, so manual fixes survive a refresh.
"""
import csv, re, sys, time, unicodedata

import requests
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "src" / "data"
ENDPOINT = "https://query.wikidata.org/sparql"
UA = "barcelona-players-anki/1.0 (https://github.com/igortullio/barcelona-players-anki)"
CLUB = "Q7156"            # FC Barcelona
FOOTBALLER = "Q937857"    # association football player
FEMALE = "Q6581072"
BARCELONA_SC = "Q248782"  # Barcelona S.C. (Guayaquil), often confused with FC Barcelona
LANGS = ["pt", "en", "es"]

BASE = f"?p p:P54 ?st . ?st ps:P54 wd:{CLUB} . ?p wdt:P31 wd:Q5 ; wdt:P106 wd:{FOOTBALLER} ."

_last = [0.0]

def sparql(query):
    # The public endpoint may limit clients to about one query per minute.
    wait = 62 - (time.time() - _last[0])
    if _last[0] and wait > 0:
        time.sleep(wait)
    for attempt in range(4):
        try:
            _last[0] = time.time()
            r = requests.post(ENDPOINT, data={"query": query, "format": "json"},
                              headers={"User-Agent": UA, "Accept": "application/sparql-results+json"}, timeout=180)
            r.raise_for_status()
            rows = r.json()["results"]["bindings"]
            return [{k: v["value"].rsplit("/entity/", 1)[-1] for k, v in b.items()} for b in rows]
        except Exception as e:  # rate limit or timeout: back off and retry
            print(f"  retry {attempt + 1}: {e}", file=sys.stderr)
            time.sleep(65)
    raise SystemExit("Wikidata query failed")

def labels(var):
    return "".join(f' OPTIONAL {{ ?{var} rdfs:label ?{var}_{l} FILTER(lang(?{var}_{l})="{l}") }}' for l in LANGS)

# Wikidata items for former states that are the same country for this purpose.
COUNTRY_ALIASES = {
    "Q29999": "Q55",    # Kingdom of the Netherlands -> Netherlands
    "Q756617": "Q35",   # Kingdom of Denmark -> Denmark
    "Q174193": "Q145",  # United Kingdom of Great Britain and Ireland -> United Kingdom
}
# Teams outside FIFA (Catalonia, Basque Country) are not a nationality for this deck.
NOT_NATIONALITY = {"Q5705", "Q3995", "Q47588"}

POSITION_GROUPS = {  # English Wikidata label -> group code
    "goalkeeper": "GK", "goaltender": "GK",
    "defender": "DF", "full-back": "DF", "centre-back": "DF", "centre back": "DF", "back": "DF",
    "sweeper": "DF", "wing-back": "DF", "left-back": "DF", "right-back": "DF",
    "midfielder": "MF", "wing half": "MF", "defensive midfielder": "MF", "attacking midfielder": "MF",
    "central midfielder": "MF", "wide midfielder": "MF", "half-back": "MF",
    "forward": "FW", "centre-forward": "FW", "winger": "FW", "inside forward": "FW", "attacker": "FW",
    "second striker": "FW", "striker": "FW", "outside forward": "FW",
}
POSITIONS = [  # code, pt, en, es
    ("GK", "Goleiro", "Goalkeeper", "Portero"),
    ("DF", "Defensor", "Defender", "Defensa"),
    ("MF", "Meio-campista", "Midfielder", "Centrocampista"),
    ("FW", "Atacante", "Forward", "Delantero"),
]

def is_latin(text):
    """True for names written in the Latin alphabet (with accents)."""
    return all(ch.isspace() or ch in "'-.’" or "LATIN" in unicodedata.name(ch, "") for ch in text)


def read_csv(name):
    path = DATA / name
    return list(csv.DictReader(path.open(encoding="utf-8"))) if path.exists() else []

def main():
    excluded = {r["wikidata"] for r in read_csv("excluded.csv")}
    overrides = {r["wikidata"]: r for r in read_csv("overrides.csv")}

    print("players...")
    people = sparql(f"""SELECT ?p ?sex ?birth ?birthname {" ".join("?p_" + l for l in LANGS)} WHERE {{ {BASE}
      OPTIONAL {{ ?p wdt:P21 ?sex }} OPTIONAL {{ ?p wdt:P1477 ?birthname }} OPTIONAL {{ ?p wdt:P569 ?birth }} {labels("p")} }}""")
    print("stints...")
    stints = sparql(f"SELECT ?p ?start ?end WHERE {{ {BASE} OPTIONAL {{ ?st pq:P580 ?start }} OPTIONAL {{ ?st pq:P582 ?end }} }}")
    print("names...")
    names = sparql(f"""SELECT ?p ?kind ?ord ?lm ?le WHERE {{ {BASE}
      {{ ?p p:P735 ?s . ?s ps:P735 ?x . BIND("given" AS ?kind) }} UNION {{ ?p p:P734 ?s . ?s ps:P734 ?x . BIND("family" AS ?kind) }}
      OPTIONAL {{ ?s pq:P1545 ?ord }}
      OPTIONAL {{ ?x rdfs:label ?lm FILTER(lang(?lm)="mul") }} OPTIONAL {{ ?x rdfs:label ?le FILTER(lang(?le)="en") }} }}""")
    print("nationalities...")
    nat = {}
    for prop in ("P1532", "P27"):  # country for sport first, citizenship as fallback
        nat[prop] = sparql(f"SELECT DISTINCT ?p ?x {' '.join('?x_' + l for l in LANGS)} WHERE {{ {BASE} ?p wdt:{prop} ?x . {labels('x')} }}")
    print("positions...")
    positions = sparql(f"SELECT DISTINCT ?p ?x ?x_en WHERE {{ {BASE} ?p wdt:P413 ?x . OPTIONAL {{ ?x rdfs:label ?x_en FILTER(lang(?x_en)='en') }} }}")
    print("Wikipedia titles...")
    titles = sparql(f"""SELECT ?p ?wiki ?title WHERE {{ {BASE} ?a schema:about ?p ; schema:isPartOf ?wiki ; schema:name ?title .
      FILTER(?wiki IN (<https://en.wikipedia.org/>, <https://es.wikipedia.org/>)) }}""")
    print("Barcelona S.C. links...")
    bsc = {r["p"] for r in sparql(f"SELECT DISTINCT ?p WHERE {{ {BASE} ?p wdt:P54 wd:{BARCELONA_SC} . }}")}

    # --- assemble ---
    person = {}
    for r in people:
        person.setdefault(r["p"], r)
    title = defaultdict(dict)
    for r in titles:
        lang = r["wiki"].split("//")[1].split(".")[0]
        title[r["p"]][lang] = re.sub(r"\s*\(.*\)$", "", r["title"]).strip()  # "Nano (footballer, born 1984)" -> "Nano"
    years = defaultdict(list)
    for r in stints:
        if r.get("start"):
            years[r["p"]].append((int(r["start"][:4]), int(r["end"][:4]) if r.get("end") else None))

    name_parts = defaultdict(lambda: {"given": [], "family": []})
    seen = set()
    for r in names:
        label = r.get("le") or r.get("lm")  # English label first: "mul" is often in the native script
        key = (r["p"], r["kind"], label)
        if not label or key in seen:
            continue
        seen.add(key)
        order = int(r["ord"]) if r.get("ord", "").isdigit() else 99
        name_parts[r["p"]][r["kind"]].append((order, label))

    countries, player_countries = {}, defaultdict(dict)
    for prop in ("P1532", "P27"):
        for r in nat[prop]:
            qid = COUNTRY_ALIASES.get(r["x"], r["x"])
            if qid in NOT_NATIONALITY:
                continue
            if r["x"] == qid or qid not in countries:
                countries.setdefault(qid, {l: r.get("x_" + l, "") for l in LANGS})
            player_countries[r["p"]].setdefault(prop, [])
            if qid not in player_countries[r["p"]][prop]:
                player_countries[r["p"]][prop].append(qid)

    player_pos, unknown_pos = defaultdict(set), set()
    for r in positions:
        group = POSITION_GROUPS.get(r.get("x_en", "").lower())
        if group:
            player_pos[r["p"]].add(group)
        else:
            unknown_pos.add(r.get("x_en", r["x"]))

    rows, dropped = [], defaultdict(int)
    order = [c for c, *_ in POSITIONS]
    for qid, r in person.items():
        pc = player_countries.get(qid, {})
        nationality = pc.get("P1532") or pc.get("P27") or []
        if qid in excluded:
            dropped["excluded.csv"] += 1; continue
        if r.get("sex") == FEMALE:
            dropped["women's team"] += 1; continue
        if "Q736" in pc.get("P27", []) or (qid in bsc and not years[qid]):
            dropped["likely Barcelona S.C. (Ecuador)"] += 1; continue
        # Wikipedia titles are watched more closely than Wikidata labels, so they win.
        name = title[qid].get("en") or title[qid].get("es") or r.get("p_en") or r.get("p_es") or r.get("p_pt")
        if not name or name == qid:
            dropped["no name"] += 1; continue
        parts = name_parts.get(qid, {"given": [], "family": []})
        starts = [s for s, _ in years[qid]]
        ends = [e for _, e in years[qid] if e]
        row = {
            "wikidata": qid,
            "name": name,
            "given_name": " ".join(l for _, l in sorted(parts["given"])),
            "family_name": " ".join(l for _, l in sorted(parts["family"])),
            "full_name": r.get("birthname", ""),
            "nationality": ";".join(nationality),
            "position": ";".join(sorted(player_pos[qid], key=order.index)),
            "birth_date": r.get("birth", "")[:10] if r.get("birth", "")[:4].isdigit() else "",
            "first_year": min(starts) if starts else "",
            "last_year": (max(ends) if ends and len(ends) == len(starts) else "") if starts else "",
        }
        row.update({k: v for k, v in overrides.get(qid, {}).items() if k in row and v})
        if not is_latin(row["full_name"]):
            row["full_name"] = ""  # vandalism or a name in another script
        if not is_latin(row["given_name"] + row["family_name"]):
            row["given_name"] = row["family_name"] = ""
        if not row["full_name"]:
            row["full_name"] = " ".join(x for x in (row["given_name"], row["family_name"]) if x)
        rows.append(row)

    rows.sort(key=lambda x: (x["name"], x["wikidata"]))
    used = {c for row in rows for c in row["nationality"].split(";") if c}

    fields = list(rows[0])
    with (DATA / "players.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)
    with (DATA / "countries.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["wikidata"] + LANGS)
        for qid in sorted(used, key=lambda q: countries[q]["en"]):
            w.writerow([qid] + [countries[qid][l] or countries[qid]["en"] for l in LANGS])
    with (DATA / "positions.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["code"] + LANGS); w.writerows(POSITIONS)

    print(f"\n{len(rows)} players, {len(used)} countries")
    for why, n in dropped.items():
        print(f"  dropped {n}: {why}")
    if unknown_pos:
        print("  positions not mapped:", ", ".join(sorted(unknown_pos)))

if __name__ == "__main__":
    main()
