#!/usr/bin/env python3
"""
Régénère le bloc de données intégré dans index.html à partir des fichiers
produits par crypto_top10.py (prices.csv, correlation_matrix.csv,
volatility.csv) et, s'il existe, live_snapshot.json (fetch_live_snapshot.py).

Ne touche à rien d'autre dans le fichier : il repère le bloc entre les
marqueurs <!-- DATA:START --> et <!-- DATA:END --> et le remplace tel quel.
Tout le reste (CSS, structure HTML, logique du dashboard, assistant) est
laissé intact, qu'on tourne ce script à la main ou depuis GitHub Actions.

Usage :
  python build_data.py [--file index.html]

Appelé par les deux workflows GitHub Actions (refresh-live.yml,
refresh-history.yml) après avoir régénéré les CSV / live_snapshot.json.
"""

import argparse
import csv
import json
import os
import re
import sys

SYMBOLS = ["BTC", "ETH", "XRP", "BNB", "SOL", "DOGE", "ADA", "TRX", "LINK", "AVAX"]

START_MARKER = "<!-- DATA:START (généré par build_data.py -- ne pas éditer à la main) -->"
END_MARKER = "<!-- DATA:END -->"


def read_correlation(path):
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        cols = header[1:]
        row_by_sym = {}
        for row in reader:
            if not row or not row[0]:
                continue
            sym = row[0]
            row_by_sym[sym] = {cols[i]: float(row[i + 1]) for i in range(len(cols))}
    return [row_by_sym[s] for s in SYMBOLS if s in row_by_sym]


def read_volatility(path):
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        next(reader)
        rows = []
        for row in reader:
            if not row or not row[0]:
                continue
            rows.append({"": row[0], "annualized_volatility_pct": float(row[1])})
    return rows


def read_prices(path):
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        syms = header[1:]
        dates = []
        series = {s: [] for s in syms}
        for row in reader:
            if not row or not row[0]:
                continue
            dates.append(row[0])
            for i, s in enumerate(syms):
                series[s].append(float(row[i + 1]))
    return dates, series


def read_live_snapshot(path):
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def build_data_block(repo_dir, existing_live_snapshot_js):
    corr_rows = read_correlation(os.path.join(repo_dir, "correlation_matrix.csv"))
    vol_rows = read_volatility(os.path.join(repo_dir, "volatility.csv"))
    dates, series = read_prices(os.path.join(repo_dir, "prices.csv"))
    live = read_live_snapshot(os.path.join(repo_dir, "live_snapshot.json"))

    lines = [START_MARKER, "<script>"]
    lines.append("var CORR_ROWS = " + json.dumps(corr_rows) + ";")
    lines.append("var VOL_ROWS = " + json.dumps(vol_rows) + ";")
    lines.append("var DATES = " + json.dumps(dates) + ";")
    lines.append("var PRICE_SERIES = " + json.dumps(series) + ";")

    if live is not None:
        updated = live.pop("_updated", None)
        lines.append("var LIVE_SNAPSHOT = " + json.dumps(live) + ";")
        lines.append("var LIVE_SNAPSHOT_UPDATED = " + json.dumps(updated) + ";")
    elif existing_live_snapshot_js is not None:
        # Pas de live_snapshot.json dans ce run (ex: refresh-history.yml qui ne
        # touche qu'à l'historique) -> on garde les lignes LIVE_SNAPSHOT /
        # LIVE_SNAPSHOT_UPDATED déjà présentes dans le fichier, inchangées.
        lines.append(existing_live_snapshot_js)
    else:
        # Premier build, aucune des deux sources : variables vides plutôt
        # qu'absentes, pour que le JS qui les lit ne plante pas.
        lines.append("var LIVE_SNAPSHOT = {};")
        lines.append("var LIVE_SNAPSHOT_UPDATED = null;")

    lines.append("</script>")
    lines.append(END_MARKER)
    return "\n".join(lines)


def extract_existing_live_snapshot_js(html):
    """Récupère les lignes 'var LIVE_SNAPSHOT(_UPDATED)? = ...;' déjà
    présentes dans le bloc courant, pour les préserver quand ce run n'a pas
    de live_snapshot.json à embarquer (ex: refresh-history.yml seul)."""
    m = re.search(re.escape(START_MARKER) + r"(.*?)" + re.escape(END_MARKER), html, re.S)
    if not m:
        return None
    block = m.group(1)
    found = re.findall(r"^var LIVE_SNAPSHOT(?:_UPDATED)? = .*?;$", block, re.M)
    return "\n".join(found) if found else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", default="index.html")
    parser.add_argument("--dir", default=".", help="dossier contenant les CSV / live_snapshot.json")
    args = parser.parse_args()

    with open(args.file, encoding="utf-8") as f:
        html = f.read()

    if START_MARKER not in html or END_MARKER not in html:
        print(f"Erreur : marqueurs DATA introuvables dans {args.file}.")
        sys.exit(1)

    existing_live_js = extract_existing_live_snapshot_js(html)
    new_block = build_data_block(args.dir, existing_live_js)

    pattern = re.compile(re.escape(START_MARKER) + r".*?" + re.escape(END_MARKER), re.S)
    new_html = pattern.sub(lambda _m: new_block, html, count=1)

    if new_html == html:
        print("Aucun changement (données identiques).")
    else:
        with open(args.file, "w", encoding="utf-8") as f:
            f.write(new_html)
        print(f"{args.file} mis à jour.")


if __name__ == "__main__":
    main()
