#!/usr/bin/env python3
"""
Matrice de corrélation et volatilité pour un panier de cryptomonnaies,
à partir de l'API CoinMarketCap (CMC) - endpoint OHLCV historique (v5).

Avant de lancer :
  1. pip install requests pandas numpy matplotlib seaborn
  2. Récupère ta clé API sur https://pro.coinmarketcap.com (le compte créé
     pour le hackathon "Build with CMC" te donne le plan Startup gratuit).
  3. Renseigne ta clé ci-dessous (API_KEY), ou exporte-la en variable
     d'environnement avant de lancer le script :
       export CMC_API_KEY="ta_cle_ici"

Usage :
  python crypto_correlation_volatility.py

Sorties produites dans le dossier courant :
  - prices.csv               : prix de clôture quotidiens par crypto
  - correlation_matrix.csv   : matrice de corrélation des rendements
  - volatility.csv           : volatilité annualisée par crypto
  - correlation_matrix.png   : heatmap de corrélation
  - volatility.png           : barres de volatilité
"""

import os
import sys
import time

import numpy as np
import pandas as pd
import requests
import matplotlib

matplotlib.use("Agg")  # pour pouvoir sauvegarder des PNG sans écran
import matplotlib.pyplot as plt
import seaborn as sns

# ----------------------- CONFIGURATION -----------------------

def _load_api_key():
    """Cherche la clé API dans cet ordre :
    1. Variable d'environnement CMC_API_KEY
    2. Fichier cmc_api_key.txt dans le même dossier que ce script
       (une seule ligne contenant juste la clé)
    """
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

# Les cryptos à comparer (symboles CoinMarketCap). Modifie cette liste
# comme tu veux - garde-en entre 5 et 15 pour que la heatmap reste lisible.
# Ici : top 10 par capitalisation boursière.
SYMBOLS = ["BTC", "ETH", "XRP", "BNB", "SOL", "DOGE", "ADA", "TRX", "LINK", "AVAX"]

# Nombre de jours d'historique à récupérer (bougies quotidiennes)
DAYS = 90

# Intervalle des bougies : "1d" = quotidien (voir doc CMC pour 1h, 4h, 1w, 1M)
INTERVAL = "1d"

BASE_URL = "https://pro-api.coinmarketcap.com"
HEADERS = {"X-CMC_PRO_API_KEY": API_KEY, "Accept": "application/json"}

# ---------------------------------------------------------------


def get_symbol_to_id(symbols):
    """Convertit une liste de symboles (ex: BTC, ETH) en IDs CoinMarketCap
    via /v1/cryptocurrency/map, qui accepte une liste de symboles séparés
    par des virgules."""
    url = f"{BASE_URL}/v1/cryptocurrency/map"
    params = {"symbol": ",".join(symbols)}
    r = requests.get(url, headers=HEADERS, params=params, timeout=30)
    r.raise_for_status()
    data = r.json()["data"]

    # Si plusieurs cryptos partagent le même symbole (rare mais ça arrive),
    # on garde celle avec le meilleur rang (= la plus connue / grosse market cap).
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


def get_daily_closes(crypto_id, days, interval="1d"):
    """Récupère les N dernières bougies pour UNE crypto via
    /v5/cryptocurrency/ohlcv/historical (cet endpoint ne prend qu'une
    seule crypto par appel, d'où une requête par symbole)."""
    url = f"{BASE_URL}/v5/cryptocurrency/ohlcv/historical"
    params = {"id": crypto_id, "interval": interval, "count": days}
    r = requests.get(url, headers=HEADERS, params=params, timeout=30)
    r.raise_for_status()
    candles = r.json()["data"]

    dates, closes = [], []
    for candle in candles:
        # Chaque bougie est un tableau de 10 valeurs :
        # [open, high, low, close, volume, marketcap,
        #  openTime, highTime, lowTime, closeTime]
        close_price = candle[3]
        close_time = candle[9]
        if close_price is None:
            continue
        dates.append(pd.to_datetime(close_time).date())
        closes.append(close_price)

    return pd.Series(closes, index=pd.to_datetime(dates))


def build_price_table(symbols, days, interval="1d"):
    """Construit un DataFrame (dates x cryptos) des prix de clôture."""
    ids = get_symbol_to_id(symbols)
    series = {}
    for sym in symbols:
        if sym not in ids:
            continue
        print(f"Récupération de l'historique pour {sym}...")
        try:
            series[sym] = get_daily_closes(ids[sym], days, interval)
        except requests.HTTPError as e:
            print(f"  -> échec pour {sym} : {e}")
        time.sleep(1.2)  # pour rester tranquille sur les limites de requêtes

    df = pd.DataFrame(series).sort_index()
    return df.dropna(how="all")


def compute_returns(price_df):
    """Rendements logarithmiques quotidiens."""
    return np.log(price_df / price_df.shift(1)).dropna(how="all")


def compute_correlation(returns_df):
    return returns_df.corr()


def compute_annualized_volatility(returns_df, periods_per_year=365):
    """Écart-type annualisé des rendements quotidiens, en %.
    Le crypto tradant 7j/7, on annualise sur 365 jours (contre 252
    pour des marchés actions classiques)."""
    daily_vol = returns_df.std()
    return (daily_vol * np.sqrt(periods_per_year) * 100).sort_values(ascending=False)


def plot_correlation_heatmap(corr_df, outfile="correlation_matrix.png"):
    plt.figure(figsize=(8, 6))
    sns.heatmap(
        corr_df,
        annot=True,
        fmt=".2f",
        cmap="coolwarm",
        vmin=-1,
        vmax=1,
        square=True,
        cbar_kws={"label": "Corrélation"},
    )
    plt.title("Corrélation des rendements quotidiens")
    plt.tight_layout()
    plt.savefig(outfile, dpi=150)
    plt.close()
    print(f"Heatmap sauvegardée : {outfile}")


def plot_volatility_bar(vol_series, outfile="volatility.png"):
    plt.figure(figsize=(8, 5))
    vol_series.plot(kind="bar", color="#4C72B0")
    plt.ylabel("Volatilité annualisée (%)")
    plt.title("Volatilité annualisée par crypto")
    plt.tight_layout()
    plt.savefig(outfile, dpi=150)
    plt.close()
    print(f"Graphique de volatilité sauvegardé : {outfile}")


def main():
    if API_KEY in ("", "COLLE_TA_CLE_ICI"):
        print(
            "Erreur : renseigne ta clé API CMC (variable d'environnement "
            "CMC_API_KEY, ou directement dans API_KEY en haut du script)."
        )
        sys.exit(1)

    prices = build_price_table(SYMBOLS, DAYS, INTERVAL)
    if prices.empty:
        print("Aucune donnée récupérée. Vérifie ta clé API et ta connexion.")
        sys.exit(1)

    prices.to_csv("prices.csv")

    returns = compute_returns(prices)
    corr = compute_correlation(returns)
    vol = compute_annualized_volatility(returns)

    corr.to_csv("correlation_matrix.csv")
    vol.to_csv("volatility.csv", header=["annualized_volatility_pct"])

    print("\n=== Volatilité annualisée (%) ===")
    print(vol.round(1).to_string())

    corr_pairs = corr.where(np.triu(np.ones(corr.shape), k=1).astype(bool)).stack().dropna()
    print("\n=== Paires les plus corrélées ===")
    print(corr_pairs.sort_values(ascending=False).head(3).round(2).to_string())
    print("\n=== Paires les moins corrélées (ou négativement) ===")
    print(corr_pairs.sort_values().head(3).round(2).to_string())

    plot_correlation_heatmap(corr)
    plot_volatility_bar(vol)

    print("\nTerminé. Fichiers générés : prices.csv, correlation_matrix.csv, "
          "volatility.csv, correlation_matrix.png, volatility.png")


if __name__ == "__main__":
    main()
