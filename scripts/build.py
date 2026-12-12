#!/usr/bin/env python3
"""Build one Anki package per language from the CSV sources.

Usage: python scripts/build.py            # all languages
       python scripts/build.py pt         # only Portuguese

Output: build/Barcelona_Players_<lang>.apkg

Photos: put a file named after the player's Wikidata ID (e.g. src/media/Q615.jpg)
and the "Photo -> Name" card is created for that player automatically.
"""
import csv
import random
import sys
from pathlib import Path

import genanki

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
BUILD = ROOT / "build"
LANGS = {"pt": "Português", "en": "English", "es": "Español"}
DECK_NAMES = {"pt": "Jogadores do Barcelona", "en": "Barcelona Players", "es": "Jugadores del Barcelona"}
PHOTO_EXT = (".jpg", ".jpeg", ".png", ".webp", ".gif")

# Fixed IDs keep the note type and the decks stable across builds, so a new
# version imported into Anki updates the existing cards instead of duplicating them.
MODEL_ID = 1733960001
DECK_IDS = {"pt": 1733960101, "en": 1733960102, "es": 1733960103}

FIELDS = ["Wikidata", "Name", "Given name", "Family name", "Full name", "Nationality",
          "Position", "Birth date", "Years", "Photo"]


def read_csv(name):
    with (SRC / "data" / name).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def template(name):
    return (SRC / "templates" / name).read_text(encoding="utf-8")


def build_model():
    back = template("back.html")
    return genanki.Model(
        MODEL_ID,
        "Barcelona Player",
        fields=[{"name": f} for f in FIELDS],
        templates=[
            {"name": "Name → Nationality", "qfmt": template("front_nationality.html"), "afmt": back},
            {"name": "Name → Position", "qfmt": template("front_position.html"), "afmt": back},
            {"name": "Photo → Name", "qfmt": template("front_photo.html"), "afmt": back},
        ],
        css=template("style.css"),
        sort_field_index=1,
    )


class PlayerNote(genanki.Note):
    @property
    def guid(self):
        # Same GUID in every language: switching languages updates the notes in place.
        return genanki.guid_for("barcelona-players", self.fields[0])


def years(p):
    first, last = p["first_year"], p["last_year"]
    if not first:
        return ""
    if not last:
        return f"{first}–"
    return first if first == last else f"{first}–{last}"


def tag_word(text):
    return "".join(ch for ch in text.replace(" ", "_") if ch.isalnum() or ch in "_-")


SKIP = {"reserve", "other_club", "not_listed"}  # see scripts/verify_wikipedia.py


def verification():
    path = SRC / "data" / "verification.csv"
    status = {r["wikidata"]: r["status"] for r in read_csv("verification.csv")} if path.exists() else {}
    for r in read_csv("overrides.csv"):  # manual verdicts win
        if r.get("status"):
            status[r["wikidata"]] = r["status"]
    return status


def build(lang, model, players, countries, positions):
    deck = genanki.Deck(DECK_IDS[lang], DECK_NAMES[lang])
    media = []
    for p in players:
        nat = [countries[c] for c in p["nationality"].split(";") if c in countries]
        pos = [positions[c] for c in p["position"].split(";") if c in positions]
        photo = ""
        for ext in PHOTO_EXT:
            f = SRC / "media" / f"{p['wikidata']}{ext}"
            if f.exists():
                photo = f'<img src="{f.name}">'
                media.append(str(f))
                break
        full = p["full_name"]
        tags = ["BCN::Nationality::" + tag_word(c["en"]) for c in nat]
        tags += ["BCN::Position::" + tag_word(x["en"]) for x in pos]
        if p["first_year"]:
            tags.append(f"BCN::Decade::{int(p['first_year']) // 10 * 10}s")
        if not photo:
            tags.append("BCN::NoPhoto")
        if p.get("status") == "unverified":
            tags.append("BCN::Unverified")
        deck.add_note(PlayerNote(
            model=model,
            fields=[
                p["wikidata"],
                p["name"],
                p["given_name"],
                p["family_name"],
                full if full != p["name"] and len(full.split()) > 1 else "",  # skip a lone given name
                " / ".join(c[lang] for c in nat),
                " / ".join(x[lang] for x in pos),
                p["birth_date"],
                years(p),
                photo,
            ],
            tags=tags,
        ))
    BUILD.mkdir(exist_ok=True)
    out = BUILD / f"Barcelona_Players_{lang}.apkg"
    package = genanki.Package(deck)
    package.media_files = media
    package.write_to_file(out)
    print(f"{out.relative_to(ROOT)}: {len(deck.notes)} players, {len(media)} photos")


def main():
    langs = sys.argv[1:] or list(LANGS)
    status = verification()
    players = [dict(p, status=status.get(p["wikidata"], "unverified")) for p in read_csv("players.csv")]
    skipped = [p for p in players if p["status"] in SKIP]
    players = [p for p in players if p["status"] not in SKIP]
    print(f"Skipping {len(skipped)} players that Wikipedia does not list in Barcelona's first team")
    # Random but fixed order (same seed every build), so new cards come mixed
    # and rebuilding does not reshuffle the deck for people who already imported it.
    random.Random(1899).shuffle(players)
    countries = {r["wikidata"]: r for r in read_csv("countries.csv")}
    positions = {r["code"]: r for r in read_csv("positions.csv")}
    model = build_model()
    for lang in langs:
        if lang not in LANGS:
            raise SystemExit(f"Unknown language: {lang} (use {', '.join(LANGS)})")
        build(lang, model, players, countries, positions)


if __name__ == "__main__":
    main()
