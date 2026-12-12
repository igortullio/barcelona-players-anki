# Barcelona Players – Anki deck

An [Anki](https://apps.ankiweb.net/) deck with the players who have played for
**FC Barcelona**, from every season, inspired by
[Ultimate Geography](https://github.com/anki-geo/ultimate-geography).

Available in **Português**, **English** and **Español**.

## Cards

Each player is one note, which can generate up to three cards:

| Card | Front | Back |
| --- | --- | --- |
| Name → Nationality | 🌍 + name | nationality |
| Name → Position | ⚽ + name | position (Goalkeeper, Defender, Midfielder or Forward) |
| Photo → Name | 👤 + photo | name |

The back always shows everything known about the player: photo, name, full
name, nationality, position and years at the club.

There are no "Nationality → Name" or "Position → Name" cards, because many players
share the same answer. A card is only created when its field is filled, so the
photo card appears only after you add a photo (see [`src/media`](src/media/README.md)).

New cards come in a random order (the same in every build, so updating the deck
does not reshuffle it).

## Download

Grab the `.apkg` for your language from the
[latest release](../../releases/latest), or from the artifacts of the latest
*Build decks* workflow run, and open it with Anki.

Updating is safe: notes have stable IDs, so importing a newer version (or
another language) updates your existing cards and keeps your review history.

## Tags

Use them in the browser or to create filtered decks:

- `BCN::Nationality::Brazil`, `BCN::Nationality::Netherlands`, …
- `BCN::Position::Goalkeeper`, `BCN::Position::Forward`, …
- `BCN::Decade::1990s` – decade the player joined (when known)
- `BCN::NoPhoto` – players still without a photo
- `BCN::Unverified` – players Wikipedia could not confirm (no English or Spanish
  article with a career infobox, mostly from the club's early years)

Example: a filtered deck with `tag:BCN::Decade::2010s tag:BCN::Position::Forward`.

## Repository layout

```
src/data/players.csv     one row per player (generated from Wikidata)
src/data/countries.csv   country names in each language
src/data/positions.csv   position names in each language
src/data/verification.csv  Wikipedia check of each player (see below)
src/data/excluded.csv    players to skip (wrong data in Wikidata)
src/data/overrides.csv   manual fixes that win over Wikidata
src/media/               player photos, named <WikidataID>.jpg
src/templates/           card templates and CSS
scripts/fetch_wikidata.py  refreshes the CSVs from Wikidata
scripts/verify_wikipedia.py checks every player against Wikipedia
scripts/build.py           builds build/Barcelona_Players_<lang>.apkg
```

## Building

```bash
pip install -r requirements.txt
python scripts/build.py          # all languages
python scripts/build.py pt       # one language
```

To refresh the player list from Wikidata (takes a few minutes, because the
public endpoint is rate limited):

```bash
python scripts/fetch_wikidata.py
python scripts/verify_wikipedia.py   # ~20 more minutes
```

## Data and corrections

Player data comes from [Wikidata](https://www.wikidata.org/) (CC0): everyone
with *member of sports team: FC Barcelona* and *occupation: association football
player*. A few filters are applied automatically:

- players of the women's team are skipped (FC Barcelona Femení is a separate club);
- Catalonia and the Basque Country are not used as nationalities (they are not FIFA members);
- full names in a non-Latin script are dropped (the Wikidata value is often wrong or vandalized);
- players who look like they belong to Barcelona S.C. (Ecuador), which Wikidata
  often mixes up with FC Barcelona, are skipped;
- nationality uses *country for sport* when available, otherwise citizenship;
- detailed positions are grouped into four;
- the player's name is the title of their English (or Spanish) Wikipedia
  article, which is watched more closely than the Wikidata label.

Wikidata also links many players to FC Barcelona who never played for the
first team (reserve and youth players, other sections of the club, players of
Barcelona S.C.). `verify_wikipedia.py` reads the senior career in each player's
English (or Spanish) Wikipedia article and keeps only those whose career lists
FC Barcelona. Note that Wikipedia infoboxes count league games, so a reserve
player whose only first-team games were in the cup is left out. Players without
an article are kept and tagged `BCN::Unverified`.

Found a mistake? Prefer fixing it on Wikidata, so everyone benefits. For a fix
that only this deck needs, add a row to `src/data/overrides.csv` (only the
columns you fill are replaced; `status` = `first` forces a player in, `reserve`
leaves them out) or `src/data/excluded.csv`, then run the fetch
script again.

---

**Português:** baralho do Anki com os jogadores que passaram pelo FC Barcelona
em todas as temporadas, em português, inglês e espanhol. Baixe o `.apkg` do seu
idioma na página de *releases*. Para adicionar fotos, veja `src/media/README.md`.
