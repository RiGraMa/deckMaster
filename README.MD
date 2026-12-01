# DeckMaster — personal project notes

Passion project for managing my MTG collection and comparing it against Commander decks.
Not really written for an audience — this is my reference so I can pick the project back up
after months away without re-learning everything.

Repo: https://github.com/RiGraMa/deckMaster

---

## What this project does (high level)

Three loosely connected tools sharing one collection database:

| Tool | What it does | Status |
|------|----------------|--------|
| **Web app** | Browse scraped commander decks, see owned vs missing cards with Scryfall images, scrape EDHREC from browser, copy/download decklists | **Main tool — works** |
| **DeckMaster CLI** | Same EDHREC scraping + custom decklist processing from terminal | Works, but web is nicer now |
| **Meta Master** | Scrape Pauper/Modern/etc meta decks, compare vs collection, export lists | **Broken / abandoned for now** — kept in `meta/` |

The core idea everywhere: **take a decklist → compare card names against my ManaBox collection → show what I own and what I'm missing.**

---

## Project structure (after reorg, Jul 2026)

```
deckMaster/
├── app.py                      # Web entrypoint wrapper → imports web.app (for gunicorn/Docker)
├── deckmaster.py               # CLI entrypoint wrapper → cli/deckmaster.py
├── meta_master.py              # Meta entrypoint wrapper → meta/meta_master.py
├── migrate_csv_to_db.py        # Migration wrapper → collection_tools/
├── db_collection.py            # DB loader wrapper → collection_tools/
├── edhrec.py                   # Shared EDHREC scraper + JSON parsing (web + CLI)
│
├── web/                        # Flask web application (the thing I actually use)
│   ├── app.py                  # create_app(), config, blueprint registration
│   ├── routes/
│   │   ├── collection.py       # Home, deck view, card image API, export text
│   │   ├── commander.py        # /scrape route — saves CSVs, redirects to deck view
│   │   └── utils.py            # SQLite collection lookup + Scryfall API
│   ├── templates/              # Jinja2 HTML
│   └── static/style.css        # Dark/gold MTG-ish theme
│
├── cli/
│   └── deckmaster.py           # Original CLI — EDHREC scrape + custom decklists
│
├── meta/                       # Meta Master — all meta files kept together even if broken
│   ├── meta_master.py          # Interactive menu orchestrator
│   ├── meta_scraper.py         # MTGTop8 scraper (was MTGGoldfish, got blocked)
│   ├── meta_cache.py           # JSON cache in meta_cache/
│   └── meta_analyzer.py        # Deck completion % + CSV export to meta_decks/
│
├── collection_tools/
│   ├── migrate_csv_to_db.py    # ManaBox CSV → SQLite
│   └── db_collection.py        # load_collection_from_db() for CLI/meta
│
├── data/                       # Docker persistent volume (gitignored contents)
│   ├── collection.csv          # My ManaBox export goes here when using Docker
│   ├── collection.db           # Auto-generated on first docker up
│   └── commanders/             # Scraped decks when using Docker
│
├── commanders/                 # Scraped decks when running locally (gitignored)
├── costume DeckLists/          # Custom deck .txt files (gitignored, typo kept for legacy)
├── meta_cache/                 # Cached meta JSON (gitignored)
├── meta_decks/                 # Exported meta deck CSVs (gitignored)
│
├── collection.csv              # Legacy local path for ManaBox export (repo root)
├── collection.db               # Legacy local path for SQLite DB (repo root)
│
├── Dockerfile
├── docker-compose.yml
├── docker-entrypoint.sh
├── requirements.txt
└── README.MD                   # This file
```

**Why wrappers at root?** So old commands still work (`python deckmaster.py`, `gunicorn app:app`)
without remembering package paths. Real code lives in subfolders.

---

## Picking the project back up (Aug 2026)

If I haven't touched this in months, this is the mental model:

```mermaid
flowchart LR
    A[Browser or CLI] --> B[edhrec.py — scrape + parse]
    B --> C[CSV files in commanders/]
    C --> D[collection.py — deck view + owned vs missing]
    D --> E[utils.py — Scryfall images]
```

### What happens when I scrape a commander

1. I submit a name on `/scrape` (web) or run `deckmaster.py --commander "..."` (CLI)
2. `edhrec.py` fetches `https://json.edhrec.com/pages/average-decks/{slug}.json`
   (HTML page is `https://edhrec.com/commanders/{slug}/average-deck` but no longer embeds `__NEXT_DATA__`)
3. `web/routes/commander.py` (web) or `cli/deckmaster.py` (CLI) saves CSVs under `commanders/`
4. Web redirects to `/deck/<folder>` — `web/routes/collection.py` reads the CSVs and compares against `collection.db`

### Where to look when something breaks

| Symptom | Start here |
|---------|------------|
| EDHREC scrape fails / empty decklist | `edhrec.py` |
| `no such table: cards` after scrape | Put CSV in `data/collection.csv`, re-run migrate / `docker compose up --build` |
| Scrape form, save, redirect | `web/routes/commander.py` |
| Deck page, owned vs missing, export | `web/routes/collection.py` |
| Scryfall images / rate limiting | `web/routes/utils.py` |
| CLI scraping or custom decklists | `cli/deckmaster.py` |
| Collection import / DB schema | `collection_tools/migrate_csv_to_db.py` |
| Docker won't start | `docker-compose.yml`, `Dockerfile`, `docker-entrypoint.sh` |

### How to run it (quick)

```bash
docker compose up --build          # preferred — http://localhost:5000
# scrape: http://localhost:5000/scrape
# browse: http://localhost:5000
```

Local dev (from repo root — root `app.py` is a gunicorn wrapper, it does **not** start a server):

```bash
python -c "from web.app import app; app.run(debug=True, port=5000)"
```

---

## Collection — the shared data layer

### Source: ManaBox CSV export

Export from ManaBox → save as CSV. Columns the migration script actually reads:

| Index | Column | Used for |
|-------|--------|----------|
| 0 | Name | Card name |
| 1 | Set code | e.g. ZNR |
| 2 | Set name | e.g. Zendikar Rising |
| 4 | Foil | `normal` or `foil` → boolean |
| 5 | Rarity | common/uncommon/rare/mythic |
| 6 | Quantity | How many I own |
| 8 | Scryfall ID | Used by web app for card images |

Example header from my export:
```
Name,Set code,Set name,Collector number,Foil,Rarity,Quantity,ManaBox ID,Scryfall ID,...
```

### Target: SQLite `collection.db`

Schema (`collection_tools/migrate_csv_to_db.py`):
```sql
CREATE TABLE cards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    set_code TEXT,
    set_name TEXT,
    quantity INTEGER DEFAULT 1,
    foil BOOLEAN DEFAULT 0,
    rarity TEXT,
    scryfall_id TEXT
);
```

Indexes on `name`, `set_code`, `scryfall_id`.

**Important:** Migration **deletes and recreates** the DB every run. It's not incremental.

### How each tool reads the collection

| Tool | How it checks ownership | Notes |
|------|-------------------------|-------|
| Web app | `get_collection()` → `{name_lower: scryfall_id}` | Only checks if card **exists** in DB, not quantity |
| CLI (custom deck) | `db_collection.load_collection_from_db()` → `{name_lower: total_qty}` | Sums quantities across printings |
| CLI (EDHREC scrape) | Still reads **`collection.csv` directly** (old code path) | Inconsistent with web — should migrate to DB |
| Meta analyzer | `db_collection.load_collection_from_db()` | Proper quantity-aware comparison |

### Migration commands

**Local (repo root):**
```bash
# interactive — asks for confirmation
python migrate_csv_to_db.py

# non-interactive (Docker / scripts)
python migrate_csv_to_db.py --yes
```

**Docker:**
```bash
# auto-runs on first `docker compose up` if data/collection.csv exists but no .db
docker compose up --build

# manual re-import after updating CSV
docker compose run --rm web python migrate_csv_to_db.py --yes
```

### Path config (env vars)

| Variable | Default (local) | Docker default |
|----------|-----------------|----------------|
| `COLLECTION_DB` | `./collection.db` | `/app/data/collection.db` |
| `COLLECTION_CSV` | `./collection.csv` | `/app/data/collection.csv` |
| `COMMANDERS_DIR` | `./commanders` | `/app/data/commanders` |

---

## Commander decks — folder layout & file formats

When I scrape a commander (web or CLI), a folder is created:

```
commanders/
└── tom-bombadil (EDHREC)/
    ├── tom-bombadil.csv          # Full decklist
    ├── owned_cards.csv           # Cards I own (Quantity, Name)
    └── not_owned_cards.csv       # Cards I'm missing (Quantity, Name)
```

Custom decks from CLI use `(Custom)` suffix instead of `(EDHREC)`.

### EDHREC scraping — how it works

Shared implementation in **`edhrec.py`** (web + CLI).

EDHREC history of breakage:
1. Old CSS scraping broke when they redesigned
2. Then `__NEXT_DATA__` JSON in HTML worked
3. Then they moved to App Router / RSC — HTML pages no longer include `__NEXT_DATA__`
4. Current fix (Dec 2026): hit their JSON CDN directly

Current flow:
1. Slugify commander name: remove `,` and `'`, spaces → `-`, lowercase
   - `"K'rrik, Son of Yawgmoth"` → `krrik-son-of-yawgmoth`
2. Fetch JSON: `https://json.edhrec.com/pages/average-decks/{slug}.json`
3. Read `data["deck"]` and parse into `[{quantity, name}, ...]`
4. Return rows + human page URL: `https://edhrec.com/commanders/{slug}/average-deck`

Notes / gotchas:
- Human page URL is now `/commanders/{slug}/average-deck` (your guess was right)
- That HTML page no longer has scrapeable `__NEXT_DATA__`
- `json.edhrec.com/pages/commanders/{slug}/average-deck.json` returns **403**
- `json.edhrec.com/pages/average-decks/{slug}.json` still works and has the deck

**Deck JSON formats supported by `parse_edhrec_deck()`:**

Legacy format (list of strings):
```json
["1 Arcane Signet", "1 Counterspell"]
```

Current format (dict):
```json
{
  "commander": ["Alexios, Deimos of Kosmos"],
  "commander_v2": [["Alexios, Deimos of Kosmos", 1]],
  "cards": {
    "Artifact": [["Arcane Signet", 1], ["Sol Ring", 1]],
    "Creature": [["Brash Taunter", 1]]
  }
}
```

If scraping suddenly fails for a valid commander, start in **`edhrec.py`** —
EDHREC probably changed path or JSON shape again.

Web glue: `web/routes/commander.py` (save CSVs + redirect)
CLI glue: `cli/deckmaster.py` (save CSVs + log paths)

### Custom decklists (CLI only for now)

Put `.txt` files in `costume DeckLists/` (yes, typo — kept for backwards compat).

Format: first line is commander name, rest is `quantity name` per line.

Override folder:
```bash
export DECKMASTER_CUSTOM_DECKLISTS="custom_decklists"
```

---

## Web app — routes & features

**Stack:** Flask 3 + Jinja2 + vanilla JS. Served via Gunicorn in Docker, Flask dev server locally.

### Routes

| URL | What it does |
|-----|----------------|
| `/` | Lists all folders in `commanders/` |
| `/deck/<folder>` | Deck page — owned/missing cards with Scryfall images |
| `/scrape` | Form to scrape a commander from EDHREC |
| `/api/card-image?id=...` or `?name=...` | Proxy to Scryfall for card images (110ms delay between loads) |

### Deck page features (added Jul 2026)

- Progress bar (owned %)
- Card grid with lazy-loaded Scryfall images
- **Copy / Download .txt** for full decklist and missing cards only
- Plain text format: `1 Sol Ring` per line — works in Moxfield, Manabox, Cardmarket

### Running locally

```bash
pip install -r requirements.txt
python migrate_csv_to_db.py --yes    # if collection.csv at repo root
python -c "from web.app import app; app.run(debug=True, port=5000)"   # debug server on :5000
# or
gunicorn --bind 0.0.0.0:5000 app:app
```

### Running with Docker (preferred for fresh clones)

```bash
# 1. Put ManaBox export at data/collection.csv
# 2. Start
docker compose up --build
# 3. Open http://localhost:5000
```

`docker-entrypoint.sh` auto-migrates CSV → DB when:
- `data/collection.csv` exists, AND
- `data/collection.db` is missing, empty (0 bytes), or has no `cards` table

**Important:** put the ManaBox export at `data/collection.csv` for Docker.
A CSV only at the repo root is ignored by the container.

Optional CLI inside Docker:
```bash
docker compose run --rm web python deckmaster.py --commander "Tom Bombadil"
```

---

## DeckMaster CLI

```bash
# Interactive menu
python deckmaster.py

# Scrape EDHREC
python deckmaster.py --commander "Ink-Eyes, Servant of Oni"

# Custom decklist
python deckmaster.py --custom "costume DeckLists/my-deck.txt"
```

### CLI env vars

| Variable | Default |
|----------|---------|
| `DECKMASTER_CUSTOM_DECKLISTS` | `costume DeckLists` |
| `DECKMASTER_COMMANDERS_DIR` | `commanders` |
| `DECKMASTER_COLLECTION_CSV` | `collection.csv` |

Menu options:
1. Scrape from EDHREC
2. Pick a custom decklist from folder
3. Exit

---

## Meta Master — kept but broken

All code lives in `meta/`. Entry point: `python meta_master.py`

### History / why it doesn't work

- Originally scraped **MTGGoldfish** for meta decklists
- MTGGoldfish started blocking automated requests
- Rewrote scraper for **MTGTop8** (`meta/meta_scraper.py`)
- Still flaky / not maintained — I'm OK leaving it broken
- UI text in `meta_master.py` still says "MTGGoldfish" in places (outdated)

### What it was supposed to do

1. Pick format: Pauper, Modern, Vintage, Legacy, Standard
2. Load cached meta data from `meta_cache/{format}_{date}.json` or scrape fresh
3. For each meta deck, calculate collection completion % (quantity-aware)
4. Show top decks ranked by how close I am to building them
5. Optionally export to `meta_decks/{format}/{deck-name}/` with 3 CSVs:
   - `{deck-name}.csv` — full list
   - `owned_cards.csv` — with quantity needed vs owned
   - `not_owned_cards.csv` — missing cards

### Meta file reference

| File | Role |
|------|------|
| `meta/meta_master.py` | Menu loop, orchestrates cache/scrape/analyze |
| `meta/meta_scraper.py` | MTGTop8 HTML scraping, 2s delay between requests |
| `meta/meta_cache.py` | JSON cache in `meta_cache/`, dated filenames |
| `meta/meta_analyzer.py` | Completion math, display, CSV export |

### If I ever fix it

- Update UI strings (MTGGoldfish → MTGTop8)
- Test MTGTop8 HTML structure hasn't changed
- Wire `COLLECTION_DB` env var through meta analyzer (currently hardcoded `collection.db`)
- Consider deleting or archiving if I don't care about constructed formats

---

## Docker reference

### Files

| File | Purpose |
|------|---------|
| `Dockerfile` | Python 3.12-slim, installs deps, Gunicorn CMD |
| `docker-compose.yml` | Single `web` service, port 5000, `./data` volume |
| `docker-entrypoint.sh` | Auto-migrate if DB missing/empty/invalid, then exec Gunicorn |
| `.dockerignore` | Excludes `data/`, `commanders/`, caches, `__pycache__` |
| `.gitattributes` | Forces LF line endings on entrypoint (Windows fix) |

### Gunicorn settings

```
--bind 0.0.0.0:5000
--workers 2
--timeout 120    # headroom for Scryfall image fetches
```

### Common Docker commands

```bash
docker compose up --build          # build + start
docker compose up -d               # detached
docker compose down                # stop
docker compose logs -f             # tail logs
docker compose run --rm web python migrate_csv_to_db.py --yes
docker compose run --rm web python deckmaster.py --commander "Sol Ring"
```

---

## Dependencies

```
beautifulsoup4==4.12.3   # HTML parsing (EDHREC, MTGTop8)
requests==2.32.3         # HTTP
Flask==3.0.3             # Web framework
gunicorn==22.0.0         # Production WSGI (Docker only)
```

Built-in: `sqlite3`, `csv`, `json`, `argparse`, `logging`

EDHREC scraping uses `html.parser` (via `edhrec.py`) — no `lxml` dependency needed.

---

## Gitignored / generated data

| Path | What lives here |
|------|-----------------|
| `commanders/` | Scraped commander deck folders (local dev) |
| `data/*` | Docker persistent data (csv, db, commanders) — `.gitkeep` kept |
| `costume DeckLists/` | Custom deck .txt files |
| `meta_cache/` | Meta JSON caches |
| `meta_decks/` | Exported meta deck CSVs |
| `__pycache__/` | Python bytecode |

`collection.csv` and `collection.db` at repo root are NOT gitignored (my personal data may be tracked).

---

## Known quirks & tech debt

Things I know about but haven't fixed:

1. **CLI EDHREC scrape still reads `collection.csv`** for owned/missing split, while web uses `collection.db`. Should unify on DB.
2. **Web ownership check is binary** (own it or not) — doesn't account for needing 2 copies but only owning 1. Meta analyzer does this correctly.
3. **`costume DeckLists` typo** — folder name has a typo ("costume" not "custom"). Env var `DECKMASTER_CUSTOM_DECKLISTS` lets me override.
4. **`app.py` was duplicated** during reorg — fixed to be wrapper-only.
5. **Meta Master UI mentions MTGGoldfish** but scraper targets MTGTop8.
6. **`db_collection.py` wrapper at root** — `meta_analyzer.py` imports `db_collection` which resolves to root wrapper. Works but slightly confusing.
7. **Scryfall rate limiting** — deck page loads images one-by-one (~200ms client delay) plus a shared server-side throttle (~150ms). Slow for 100-card decks but avoids 429s. Retries on 429 using `Retry-After`.
8. **No tests** — `test.py` exists but isn't a real test suite.
9. **Two parallel data locations** — `data/` for Docker, repo root for local. Pick one workflow and stick to it.
10. **`Scrape failed: no such table: cards`** — usually means Docker has an empty/missing `data/collection.db`. Fix: copy ManaBox export to `data/collection.csv`, then `docker compose up --build` (entrypoint migrates) or run `docker compose run --rm web python migrate_csv_to_db.py --yes`.
11. **Root wrappers can get duplicated** during edits — keep `app.py` / `migrate_csv_to_db.py` as thin wrappers only, or `--yes` / gunicorn imports break.

---

## Command cheat sheet

```bash
# ── Setup ──
pip install -r requirements.txt
cp my-export.csv data/collection.csv      # or collection.csv at root for local
python migrate_csv_to_db.py --yes

# ── Web (local) ──
python -c "from web.app import app; app.run(debug=True, port=5000)"
gunicorn --bind 0.0.0.0:5000 app:app

# ── Web (Docker) ──
docker compose up --build

# ── CLI ──
python deckmaster.py
python deckmaster.py --commander "Tom Bombadil"
python deckmaster.py --custom "costume DeckLists/deck.txt"

# ── Meta (broken) ──
python meta_master.py

# ── Re-import collection ──
python migrate_csv_to_db.py --yes
docker compose run --rm web python migrate_csv_to_db.py --yes
```

---

## Timeline / evolution notes

- Started as CLI-only EDHREC scraper comparing against CSV collection
- Added SQLite migration from ManaBox CSV (Scryfall IDs for future web use)
- Built Flask web app with card images via Scryfall API
- EDHREC broke (CSS scraping) → switched to `__NEXT_DATA__` JSON parsing
- EDHREC changed deck JSON from list-of-strings to dict format → extracted shared parser into `edhrec.py`
- EDHREC dropped `__NEXT_DATA__` from HTML (App Router) → switched scrape source to `json.edhrec.com/pages/average-decks/{slug}.json`
- Added Meta Master for constructed formats (Pauper etc.) — MTGGoldfish blocked us
- Rewrote meta scraper for MTGTop8 — still not really working, parked it
- Added Docker setup so fresh clones are easy to run
- Reorganized repo into `web/`, `cli/`, `meta/`, `collection_tools/` with root wrappers
- Fixed web scrape to output 3 CSV files again (full, owned, not owned)
- Added copy/download decklist buttons on deck page (Moxfield/Manabox/Cardmarket format)
- Hardened Scryfall image loading against 429s (shared rate file + retries)
- Fixed Docker collection bootstrap: empty `collection.db`, CSV must live in `data/`, migration `--yes` wrapper, graceful `get_collection()` when DB is missing

---

## Ideas for later (if I come back to this)

- [ ] Unify CLI on `collection.db` instead of CSV for comparisons
- [ ] Quantity-aware ownership in web app (like meta analyzer)
- [ ] Web UI for custom decklist upload (not just CLI)
- [ ] Fix or delete Meta Master
- [ ] Rename `costume DeckLists` → `custom_decklists` with migration helper
- [ ] Consolidate data paths (always use `data/` even locally)
- [ ] Basic tests for `edhrec.parse_edhrec_deck()` (both JSON formats) and decklist text formatting
- [ ] `Makefile` with `make run`, `make migrate`, `make docker`
