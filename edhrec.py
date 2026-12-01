"""EDHREC average deck scraping helpers."""

import json
import re
import urllib.parse

import requests


def slugify_commander_name(name: str) -> str:
    name = (name or "").strip()
    name = name.replace(",", "").replace("'", "")
    name = re.sub(r"\s+", "-", name)
    return name.lower()


def parse_edhrec_deck(deck_data):
    """
    Parse EDHREC deck field into rows: [{quantity: int, name: str}, ...]

    Supports the legacy list format ("1 Card Name") and the current dict format
    ({commander: [...], cards: {Type: [[name, qty], ...]}}).
    """
    rows = []

    if isinstance(deck_data, list):
        for line in deck_data:
            parts = str(line).split(" ", 1)
            if len(parts) != 2:
                continue
            qty_str, card_name = parts[0].strip(), parts[1].strip()
            try:
                qty = int(qty_str)
            except ValueError:
                qty = 1
            if card_name:
                rows.append({"quantity": qty, "name": card_name})
    elif isinstance(deck_data, dict):
        # Prefer commander_v2 when present: [["Name", qty], ...]
        commander_v2 = deck_data.get("commander_v2")
        if isinstance(commander_v2, list) and commander_v2:
            for entry in commander_v2:
                if isinstance(entry, (list, tuple)) and len(entry) >= 1:
                    name = str(entry[0]).strip()
                    try:
                        qty = int(entry[1]) if len(entry) > 1 else 1
                    except (TypeError, ValueError):
                        qty = 1
                    if name:
                        rows.append({"quantity": qty, "name": name})
        else:
            for cmd in deck_data.get("commander") or []:
                name = str(cmd).strip()
                if name:
                    rows.append({"quantity": 1, "name": name})

        cards = deck_data.get("cards") or {}
        if isinstance(cards, dict):
            for entries in cards.values():
                if not isinstance(entries, list):
                    continue
                for entry in entries:
                    if not isinstance(entry, (list, tuple)) or len(entry) < 2:
                        continue
                    name = str(entry[0]).strip()
                    try:
                        qty = int(entry[1])
                    except (TypeError, ValueError):
                        qty = 1
                    if name:
                        rows.append({"quantity": qty, "name": name})

    return rows


def scrape_edhrec_average_deck(commander_name: str, *, timeout=20, user_agent="DeckMaster/1.0"):
    """
    Return (rows, url) where rows is list of dicts: [{quantity:int, name:str}, ...]
    Raises ValueError on expected scrape failures.

    EDHREC's HTML pages no longer embed __NEXT_DATA__ (App Router / RSC).
    The stable machine-readable source is still:
      https://json.edhrec.com/pages/average-decks/{slug}.json

    Human page (for reference) is now:
      https://edhrec.com/commanders/{slug}/average-deck
    """
    slug = slugify_commander_name(commander_name)
    if not slug:
        raise ValueError("Commander name cannot be empty.")

    encoded = urllib.parse.quote(slug)
    # Human-facing page (HTML no longer has __NEXT_DATA__)
    page_url = f"https://edhrec.com/commanders/{encoded}/average-deck"
    # Machine-readable JSON still uses the old average-decks path
    json_url = f"https://json.edhrec.com/pages/average-decks/{encoded}.json"

    headers = {
        "User-Agent": user_agent,
        "Accept": "application/json",
    }

    try:
        resp = requests.get(json_url, timeout=timeout, headers=headers)
    except requests.RequestException as e:
        raise ValueError(f"Could not reach EDHREC JSON API ({e}).") from e

    if resp.status_code == 404:
        raise ValueError("Commander not found on EDHREC (check the name/spelling).")
    if resp.status_code != 200:
        raise ValueError(f"EDHREC JSON API returned HTTP {resp.status_code}.")

    try:
        data = resp.json()
    except json.JSONDecodeError as e:
        raise ValueError(f"Could not parse EDHREC JSON ({e}).") from e

    deck_data = data.get("deck")
    if not deck_data:
        raise ValueError("Decklist not found in EDHREC data (commander may be invalid).")

    rows = parse_edhrec_deck(deck_data)
    if not rows:
        raise ValueError("EDHREC returned an empty decklist.")

    return rows, page_url
