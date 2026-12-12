#!/usr/bin/env python3
"""Check each player against the career infobox of their Wikipedia article.

Wikidata often links reserve-team players, other sections of the club and players
of other "Barcelona" clubs (Barcelona S.C., Ecuador) to FC Barcelona. This script
reads the English and Spanish articles and writes src/data/verification.csv:

  first       senior career lists FC Barcelona            -> kept
  reserve     only Barcelona B / C / Atlètic              -> skipped by build.py
  other_club  another club or section named Barcelona     -> skipped
  not_listed  article found, Barcelona not in senior career -> skipped
  unverified  no English/Spanish article or no infobox    -> kept, tagged BCN::Unverified

Usage: python scripts/verify_wikipedia.py      (takes ~20 min: Wikipedia rate limits)
Run it after fetch_wikidata.py. Fix a wrong verdict with src/data/overrides.csv
(column "status").
"""
import csv
import json
import os
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "src" / "data"
HEADERS = {"User-Agent": "barcelona-players-anki/1.0 (https://github.com/igortullio/barcelona-players-anki)"}
WIKIS = ("en", "es")
FIRST_TEAM = {"fc barcelona", "futbol club barcelona", "fútbol club barcelona", "f.c. barcelona", "barcelona fc",
              "cf barcelona", "club de fútbol barcelona", "c.f. barcelona"}  # named CF Barcelona 1941–1973
RESERVE = re.compile(r"atl[eè]tic|\bb\b|\"b\"|\bc\b|amateur|juvenil|reserve")


def get(url, params):
    for _ in range(10):
        r = requests.get(url, params=params, headers=HEADERS, timeout=60)
        if r.status_code == 200 and '"query"' in r.text[:300]:
            return r.json()
        time.sleep(int(r.headers.get("Retry-After") or 20) + 5)
    raise SystemExit(f"Request failed: {url}")


def article_titles(qids):
    """Wikidata sitelinks: {qid: {"en": title, "es": title}}."""
    titles = defaultdict(dict)
    ids = sorted(qids)
    for i in range(0, len(ids), 50):
        d = get("https://www.wikidata.org/w/api.php", {
            "action": "wbgetentities", "ids": "|".join(ids[i:i + 50]), "props": "sitelinks",
            "sitefilter": "|".join(w + "wiki" for w in WIKIS), "format": "json"})
        for qid, ent in d.get("entities", {}).items():
            for site, link in ent.get("sitelinks", {}).items():
                titles[qid][site[:-4]] = link["title"]
        time.sleep(1)
    return titles


def wikitext(titles):
    """{qid: {"en": text, "es": text}}"""
    out = defaultdict(dict)
    for lang in WIKIS:
        todo = [(q, t[lang]) for q, t in titles.items() if lang in t]
        for i in range(0, len(todo), 50):
            by_title = {t: q for q, t in todo[i:i + 50]}
            d = get(f"https://{lang}.wikipedia.org/w/api.php", {
                "action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main",
                "format": "json", "formatversion": "2", "redirects": "1", "maxlag": "5",
                "titles": "|".join(by_title)})["query"]
            moved = {x["from"]: x["to"] for x in d.get("normalized", []) + d.get("redirects", [])}
            for t in list(by_title):
                final = moved.get(moved.get(t, t), moved.get(t, t))
                by_title[final] = by_title[t]
            for page in d["pages"]:
                if "revisions" in page and page["title"] in by_title:
                    out[by_title[page["title"]]][lang] = page["revisions"][0]["slots"]["main"]["content"]
            print(f"  {lang}: {min(i + 50, len(todo))}/{len(todo)}", file=sys.stderr)
            time.sleep(3)
    return out


def senior_career(lang, text):
    """Pieces of wikitext that describe the senior career (not youth, not prose)."""
    if lang == "en":
        return re.findall(r"(?<![a-z_])clubs\d+\s*=\s*((?:\[\[[^\]]*\]\]|[^|\n\[])*)", text)
    parts = re.findall(r"\|\s*(?:equipo_debut|club|equipo_retiro|equipos)\s*=((?:\[\[[^\]]*\]\]|[^|\[])*)", text, re.I)
    return parts + re.findall(r"\{\|.*?\n\|\}", text, re.S)  # career tables


def classify(texts):
    # The English infobox is the most structured source; Spanish tables can also
    # list coaching jobs, so Spanish is used only when English has no career data.
    for lang in WIKIS:
        if lang in texts:
            verdict = classify_one(lang, texts[lang])
            if verdict != "unverified":
                return verdict
    return "unverified"


def classify_one(lang, text):
    seen, has_career = set(), False
    for text in [text]:
        for part in senior_career(lang, text):
            has_career = True
            for link in re.findall(r"\[\[([^\]|]+)", part):
                target = link.strip().replace("_", " ").lower()
                if "barcelona" not in target:
                    continue
                seen.add("first" if target in FIRST_TEAM else "reserve" if RESERVE.search(target) else "other_club")
            plain = re.sub(r"\[\[[^\]]*\]\]", "", part)
            if re.search(r"\bF\.? ?C\.? Barcelona\b(?! ?[\"']?B\b| Atl)", plain):
                seen.add("first")
    if "first" in seen:
        return "first"
    if not has_career:
        return "unverified"
    if "other_club" in seen:
        return "other_club"
    return "reserve" if "reserve" in seen else "not_listed"


def main():
    players = {r["wikidata"]: r["name"] for r in csv.DictReader((DATA / "players.csv").open(encoding="utf-8"))}
    cache = os.environ.get("WIKITEXT_CACHE")  # optional JSON from an earlier run
    if cache and Path(cache).exists():
        texts = json.load(open(cache, encoding="utf-8"))
    else:
        print("Wikipedia titles...", file=sys.stderr)
        titles = article_titles(players)
        print("Articles...", file=sys.stderr)
        texts = wikitext(titles)
        if cache:
            json.dump(texts, open(cache, "w", encoding="utf-8"))
    rows = []
    for qid, name in sorted(players.items(), key=lambda x: (x[1], x[0])):
        rows.append({"wikidata": qid, "name": name, "status": classify(texts[qid]) if qid in texts else "unverified"})
    with (DATA / "verification.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["wikidata", "name", "status"])
        w.writeheader()
        w.writerows(rows)
    counts = defaultdict(int)
    for r in rows:
        counts[r["status"]] += 1
    print(dict(counts))


if __name__ == "__main__":
    main()
