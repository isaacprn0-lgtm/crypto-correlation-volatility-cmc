"""Récupère les derniers titres d'actualité crypto/marchés depuis plusieurs
flux RSS publics et écrit news.json pour que le dashboard les affiche.

Ce script n'utilise PAS l'API CoinMarketCap et ne nécessite aucune clé : ce
sont des flux RSS publics (CoinDesk, Cointelegraph, Decrypt, CryptoSlate).
Seuls le titre, le lien et la date de publication sont conservés -- jamais le
texte de l'article -- et chaque lien renvoie vers la source d'origine.

Usage : python fetch_news.py
Écrit news.json dans le dossier courant.
"""
import json
import sys
from datetime import timezone
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree

import requests

FEEDS = [
    ("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/"),
    ("Cointelegraph", "https://cointelegraph.com/rss"),
    ("Decrypt", "https://decrypt.co/feed"),
    ("CryptoSlate", "https://cryptoslate.com/feed/"),
]

MAX_ITEMS = 40
TIMEOUT_S = 15


def parse_rss(xml_text, source):
    items = []
    try:
        root = ElementTree.fromstring(xml_text)
    except ElementTree.ParseError:
        print(f"Avertissement : flux RSS illisible pour {source}", file=sys.stderr)
        return items

    for item in root.iter("item"):
        title_el = item.find("title")
        link_el = item.find("link")
        date_el = item.find("pubDate")
        if title_el is None or link_el is None:
            continue
        title = (title_el.text or "").strip()
        link = (link_el.text or "").strip()
        if not title or not link:
            continue

        published = None
        if date_el is not None and date_el.text:
            try:
                dt = parsedate_to_datetime(date_el.text.strip())
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                published = dt.astimezone(timezone.utc).isoformat()
            except (TypeError, ValueError):
                published = None

        items.append({
            "title": title,
            "link": link,
            "source": source,
            "published": published,
        })
    return items


def main():
    all_items = []
    for source, url in FEEDS:
        try:
            resp = requests.get(
                url,
                timeout=TIMEOUT_S,
                headers={"User-Agent": "Mozilla/5.0 (compatible; crypto-dashboard-news/1.0)"},
            )
            resp.raise_for_status()
        except requests.RequestException as e:
            print(f"Avertissement : impossible de récupérer {source} ({e})", file=sys.stderr)
            continue
        all_items.extend(parse_rss(resp.text, source))

    all_items.sort(key=lambda it: it["published"] or "", reverse=True)
    all_items = all_items[:MAX_ITEMS]

    with open("news.json", "w", encoding="utf-8") as f:
        json.dump(all_items, f, ensure_ascii=False, indent=2)

    print(f"{len(all_items)} articles écrits dans news.json ({len(FEEDS)} flux interrogés)")


if __name__ == "__main__":
    main()
