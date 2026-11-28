#!/usr/bin/env python3
"""
Snapshot "en direct" (prix, variation 24h/7j, capitalisation, logo) pour le
même panier de 10 cryptos que crypto_top10.py, à partir de l'API CoinMarketCap
- endpoints /v1/cryptocurrency/quotes/latest et /v1/cryptocurrency/info.

Contrairement à crypto_top10.py (historique 90 jours, lourd, une requête par
actif), ce script ne fait que 3 appels légers au total et est pensé pour
tourner souvent (ex: toutes les 3h via GitHub Actions) sans consommer le
quota API.

Avant de lancer :
  1. pip install requests
  2. Renseigne ta clé API comme pour crypto_top10.py (variable d'environnement
     CMC_API_KEY, ou fichier cmc_api_key.txt dans ce dossier).

Usage :
  python fetch_live_snapshot.py

Sortie produite dans le dossier courant :
  - live_snapshot.json : { "<SYMBOL>": {price, percent_change_24h,
    percent_change_7d, market_cap, volume_24h, cmc_rank, logo, tags}, ... }
    plus une clé "_updated" (horodatage ISO 8601 UTC de la récupération).
"""

import json
import os
import sys
from datetime import datetime, timezone

import requests

# ----------------------- CONFIGURATION -----------------------


def _load_api_key():
    """Même logique que crypto_top10.py : variable d'environnement d'abord,
    sinon cmc_api_key.txt dans le dossier du script."""
    env_key = os.environ.get("CMC_API_KEY")
    if env_key:
        return env_key

    key_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cmc_api_key.txt")
    if os.path.exists(key_file):
        with open(key_file, "r", encoding="utf-8") as f:
            content = f.read().strip()
        if content and "COLLE_TA_CLE" not in content.upper():
            return content

    return "COLLE_TA_CLE_ICI"


API_KEY = _load_api_key()

# Même panier que crypto_top10.py - garder les deux scripts synchronisés.
SYMBOLS = ["BTC", "ETH", "XRP", "BNB", "SOL", "DOGE", "ADA", "TRX", "LINK", "AVAX"]

BASE_URL = "https://pro-api.coinmarketcap.com"
HEADERS = {"X-CMC_PRO_API_KEY": API_KEY, "Accept": "application/json"}

# ---------------------------------------------------------------


def get_symbol_to_id(symbols):
    """Identique à crypto_top10.py : résout les symboles en IDs CMC via
    /v1/cryptocurrency/map. On interroge par ID plutôt que par symbole pour
    les deux appels suivants, car l'API peut renvoyer une liste (ambiguë)
    quand plusieurs actifs partagent un même symbole."""
    url = f"{BASE_URL}/v1/cryptocurrency/map"
    params = {"symbol": ",".join(symbols)}
    r = requests.get(url, headers=HEADERS, params=params, timeout=30)
    r.raise_for_status()
    data = r.json()["data"]

    best = {}
    for entry in data:
        sym = entry["symbol"].upper()
        rank = entry.get("rank") or 10**9
        if sym not in best or rank < best[sym]["rank"]:
            best[sym] = {"id": entry["id"], "rank": rank}

    missing = [s for s in symbols if s.upper() not in best]
    if missing:
        print(f"Attention : symboles introuvables -> {missing}")

    return {s: best[s.upper()]["id"] for s in symbols if s.upper() in best}


def get_quotes(ids_by_symbol):
    """/v1/cryptocurrency/quotes/latest par ID (un seul appel pour les 10
    actifs) -> prix, variations, capitalisation, volume, rang."""
    ids = ",".join(str(i) for i in ids_by_symbol.values())
    url = f"{BASE_URL}/v1/cryptocurrency/quotes/latest"
    params = {"id": ids, "convert": "USD"}
    r = requests.get(url, headers=HEADERS, params=params, timeout=30)
    r.raise_for_status()
    data = r.json()["data"]

    out = {}
    for sym, cid in ids_by_symbol.items():
        entry = data.get(str(cid))
        if not entry:
            continue
        quote = (entry.get("quote") or {}).get("USD") or {}
        out[sym] = {
            "price": quote.get("price"),
            "percent_change_24h": quote.get("percent_change_24h"),
            "percent_change_7d": quote.get("percent_change_7d"),
            "market_cap": quote.get("market_cap"),
            "volume_24h": quote.get("volume_24h"),
            "cmc_rank": entry.get("cmc_rank"),
        }
    return out


def get_info(ids_by_symbol):
    """/v1/cryptocurrency/info par ID (un seul appel pour les 10 actifs) ->
    logo, tags, site officiel. Métadonnées quasi-statiques mais ça reste le
    seul endpoint qui les fournit."""
    ids = ",".join(str(i) for i in ids_by_symbol.values())
    url = f"{BASE_URL}/v1/cryptocurrency/info"
    params = {"id": ids}
    r = requests.get(url, headers=HEADERS, params=params, timeout=30)
    r.raise_for_status()
    data = r.json()["data"]

    out = {}
    for sym, cid in ids_by_symbol.items():
        entry = data.get(str(cid))
        if not entry:
            continue
        urls = entry.get("urls") or {}
        website = (urls.get("website") or [None])[0]
        out[sym] = {
            "logo": entry.get("logo"),
            "tags": (entry.get("tags") or [])[:4],
            "website": website,
        }
    return out


def main():
    if API_KEY in ("", "COLLE_TA_CLE_ICI"):
        print(
            "Erreur : renseigne ta clé API CMC (variable d'environnement "
            "CMC_API_KEY, ou cmc_api_key.txt a cote de ce script)."
        )
        sys.exit(1)

    ids_by_symbol = get_symbol_to_id(SYMBOLS)
    if not ids_by_symbol:
        print("Aucun ID résolu. Vérifie ta clé API et ta connexion.")
        sys.exit(1)

    quotes = get_quotes(ids_by_symbol)
    info = get_info(ids_by_symbol)

    snapshot = {}
    for sym in SYMBOLS:
        if sym not in quotes:
            continue
        merged = dict(quotes[sym])
        merged.update(info.get(sym, {}))
        snapshot[sym] = merged

    snapshot["_updated"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    with open("live_snapshot.json", "w", encoding="utf-8") as f:
        json.dump(snapshot, f, indent=2, ensure_ascii=False)

    print(f"OK - {len(snapshot) - 1} actifs écrits dans live_snapshot.json à {snapshot['_updated']}")


if __name__ == "__main__":
    main()
