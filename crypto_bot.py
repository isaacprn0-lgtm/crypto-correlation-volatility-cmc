#!/usr/bin/env python3
"""
Crypto Bot — assistant en ligne de commande pour explorer la matrice de
corrélation, de volatilité et les prix crypto générés par crypto_top10.py.

Usage :
  python crypto_bot.py

Au démarrage, le bot charge correlation_matrix.csv, volatility.csv et
prices.csv (déjà présents dans le même dossier). Tape "aide" pour voir les
commandes, ou pose directement une question en français ou en anglais —
tu peux utiliser le ticker (BTC) ou le nom complet (bitcoin). Le bot détecte
la langue de ta question et répond dans la même langue.

Exemples de questions (français) :
  - "quelle crypto est la moins corrélée ?"
  - "quelle est la paire la plus corrélée ?"
  - "volatilité de BTC"
  - "corrélation entre BTC et ETH"
  - "propose-moi un panier diversifié de 3 cryptos"
  - "performance de bitcoin sur la période"
  - "quelle crypto a le plus progressé ?"
  - "compare ETH et SOL"
  - "parle-moi de AVAX" (résumé complet si aucune autre question ne matche)
  - "prix actuel de BTC" / "cours en direct de ethereum" (appel API en temps réel)
  - "actualise les données"  (relance une récupération fraîche via l'API CMC)

Examples (English) :
  - "which crypto is least correlated?"
  - "volatility of BTC"
  - "compare ETH and SOL"
  - "which crypto gained the most?"
  - "current price of bitcoin" / "trading volume of ethereum"

Important : ce bot donne des informations factuelles (prix, volatilité,
corrélation, performance passée) pour t'aider à te faire ta propre idée.
Ce n'est PAS un conseil financier et il ne dira jamais "achète" ou "vends" —
aucune donnée historique sur 90 jours ne permet de prédire le marché de
façon fiable, et je ne veux pas donner une fausse impression de certitude.
"""

import os
import re
import sys
import time

import numpy as np
import pandas as pd
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
CORR_FILE = os.path.join(HERE, "correlation_matrix.csv")
VOL_FILE = os.path.join(HERE, "volatility.csv")
PRICES_FILE = os.path.join(HERE, "prices.csv")

BASE_URL = "https://pro-api.coinmarketcap.com"
DAYS = 90
INTERVAL = "1d"
SYMBOLS = ["BTC", "ETH", "XRP", "BNB", "SOL", "DOGE", "ADA", "TRX", "LINK", "AVAX"]

# Noms usuels -> ticker, pour accepter "bitcoin", "ethereum", etc. en plus
# des tickers bruts. Les clés sont toutes en minuscules.
ALIASES = {
    "bitcoin": "BTC",
    "ethereum": "ETH", "ether": "ETH",
    "ripple": "XRP",
    "binance coin": "BNB", "binancecoin": "BNB", "bnb chain": "BNB",
    "solana": "SOL",
    "dogecoin": "DOGE", "doge coin": "DOGE",
    "cardano": "ADA",
    "tron": "TRX",
    "chainlink": "LINK",
    "avalanche": "AVAX",
}


# --------------------------------------------------------------------
# Clé API (même logique que crypto_top10.py : env var, sinon fichier local)
# --------------------------------------------------------------------
def load_api_key():
    env_key = os.environ.get("CMC_API_KEY")
    if env_key:
        return env_key
    key_file = os.path.join(HERE, "cmc_api_key.txt")
    if os.path.exists(key_file):
        with open(key_file, "r", encoding="utf-8") as f:
            content = f.read().strip()
        if content and "COLLE_TA_CLE" not in content.upper():
            return content
    return None


# --------------------------------------------------------------------
# Rafraîchissement des données (réutilise la même API que crypto_top10.py)
# --------------------------------------------------------------------
def get_symbol_to_id(symbols, headers):
    url = f"{BASE_URL}/v1/cryptocurrency/map"
    params = {"symbol": ",".join(symbols)}
    r = requests.get(url, headers=headers, params=params, timeout=30)
    r.raise_for_status()
    data = r.json()["data"]
    best = {}
    for entry in data:
        sym = entry["symbol"].upper()
        rank = entry.get("rank") or 10**9
        if sym not in best or rank < best[sym]["rank"]:
            best[sym] = {"id": entry["id"], "rank": rank}
    return {s: best[s.upper()]["id"] for s in symbols if s.upper() in best}


def get_daily_closes(crypto_id, days, headers, interval="1d"):
    url = f"{BASE_URL}/v5/cryptocurrency/ohlcv/historical"
    params = {"id": crypto_id, "interval": interval, "count": days}
    r = requests.get(url, headers=headers, params=params, timeout=30)
    r.raise_for_status()
    candles = r.json()["data"]
    dates, closes = [], []
    for candle in candles:
        close_price = candle[3]
        close_time = candle[9]
        if close_price is None:
            continue
        dates.append(pd.to_datetime(close_time).date())
        closes.append(close_price)
    return pd.Series(closes, index=pd.to_datetime(dates))


def get_latest_quote(symbol_ids, headers):
    """Interroge /v1/cryptocurrency/quotes/latest pour un ou plusieurs IDs
    et renvoie {symbole: {"price": ..., "change_24h": ..., "change_7d": ...}}.
    Contrairement à get_daily_closes (historique), cet appel donne le cours
    du marché à l'instant présent — c'est la partie "en direct" du bot."""
    url = f"{BASE_URL}/v1/cryptocurrency/quotes/latest"
    params = {"id": ",".join(str(i) for i in symbol_ids.values())}
    r = requests.get(url, headers=headers, params=params, timeout=30)
    r.raise_for_status()
    data = r.json()["data"]
    out = {}
    for sym, cid in symbol_ids.items():
        entry = data.get(str(cid))
        if not entry:
            continue
        usd = entry["quote"]["USD"]
        out[sym] = {
            "price": usd["price"],
            "change_24h": usd.get("percent_change_24h"),
            "change_7d": usd.get("percent_change_7d"),
            # Volume échangé sur 24h (en $) : la mesure publique la plus
            # proche de "combien ça s'échange en ce moment". Aucune API
            # (CMC comprise) ne publie le nombre de personnes qui achètent
            # ou vendent -- cette donnée n'existe nulle part publiquement.
            "volume_24h": usd.get("volume_24h"),
            "volume_change_24h": usd.get("volume_change_24h"),
        }
    return out


def fetch_live_quote(symbols, lang="fr"):
    """Couche haut niveau utilisée par le bot : résout les symboles demandés
    vers leurs IDs CMC puis récupère leur cours en direct. Renvoie None si
    la clé API est absente ou si l'appel échoue (réseau, rate-limit, etc.).
    `lang` ("fr" ou "en") choisit la langue du message d'erreur renvoyé."""
    api_key = load_api_key()
    if not api_key:
        if lang == "en":
            return None, "No API key found (CMC_API_KEY or cmc_api_key.txt)."
        return None, "Pas de clé API trouvée (CMC_API_KEY ou cmc_api_key.txt)."
    headers = {"X-CMC_PRO_API_KEY": api_key, "Accept": "application/json"}
    try:
        ids = get_symbol_to_id(symbols, headers)
        if not ids:
            if lang == "en":
                return None, "Symbol not found via the CMC API."
            return None, "Symbole introuvable auprès de l'API CMC."
        quotes = get_latest_quote(ids, headers)
        return quotes, None
    except requests.HTTPError as e:
        if lang == "en":
            return None, f"API call failed: {e}"
        return None, f"Échec de l'appel API : {e}"
    except requests.RequestException as e:
        if lang == "en":
            return None, f"Couldn't connect to the CMC API: {e}"
        return None, f"Pas de connexion à l'API CMC : {e}"


def refresh_data():
    api_key = load_api_key()
    if not api_key:
        print("Impossible de trouver ta clé API (variable CMC_API_KEY ou "
              "fichier cmc_api_key.txt). Actualisation annulée.")
        return False

    headers = {"X-CMC_PRO_API_KEY": api_key, "Accept": "application/json"}
    print("Récupération des données fraîches depuis l'API CoinMarketCap...")
    try:
        ids = get_symbol_to_id(SYMBOLS, headers)
    except requests.HTTPError as e:
        print(f"Échec de la résolution des symboles : {e}")
        return False

    series = {}
    for sym in SYMBOLS:
        if sym not in ids:
            print(f"  -> symbole introuvable : {sym}")
            continue
        print(f"  ... {sym}")
        try:
            series[sym] = get_daily_closes(ids[sym], DAYS, headers, INTERVAL)
        except requests.HTTPError as e:
            print(f"  -> échec pour {sym} : {e}")
        time.sleep(1.2)

    prices = pd.DataFrame(series).sort_index().dropna(how="all")
    if prices.empty:
        print("Aucune donnée récupérée.")
        return False

    returns = np.log(prices / prices.shift(1)).dropna(how="all")
    corr = returns.corr()
    vol = (returns.std() * np.sqrt(365) * 100).sort_values(ascending=False)

    prices.to_csv(PRICES_FILE)
    corr.to_csv(CORR_FILE)
    vol.to_csv(VOL_FILE, header=["annualized_volatility_pct"])
    print("Données actualisées.")
    return True


# --------------------------------------------------------------------
# Chargement des données existantes
# --------------------------------------------------------------------
class CryptoData:
    def __init__(self):
        self.corr = None
        self.vol = None
        self.prices = None
        self.returns = None
        self.load()

    def load(self):
        if os.path.exists(CORR_FILE) and os.path.exists(VOL_FILE):
            self.corr = pd.read_csv(CORR_FILE, index_col=0)
            vol_df = pd.read_csv(VOL_FILE, index_col=0)
            self.vol = vol_df.iloc[:, 0]
        else:
            self.corr = None
            self.vol = None

        if os.path.exists(PRICES_FILE):
            self.prices = pd.read_csv(PRICES_FILE, index_col=0, parse_dates=True)
            self.returns = np.log(self.prices / self.prices.shift(1)).dropna(how="all")
        else:
            self.prices = None
            self.returns = None

    def ready(self):
        return self.corr is not None and self.vol is not None

    def symbols(self):
        return list(self.corr.columns)

    def performance(self, sym):
        """Variation en % entre le premier et le dernier prix disponibles."""
        if self.prices is None or sym not in self.prices.columns:
            return None
        s = self.prices[sym].dropna()
        if len(s) < 2:
            return None
        return (s.iloc[-1] / s.iloc[0] - 1) * 100

    def performance_all(self):
        if self.prices is None:
            return pd.Series(dtype=float)
        out = {}
        for sym in self.prices.columns:
            p = self.performance(sym)
            if p is not None:
                out[sym] = p
        return pd.Series(out).sort_values(ascending=False)

    def period_days(self):
        if self.prices is None or self.prices.empty:
            return None
        return len(self.prices.index)


# --------------------------------------------------------------------
# Intentions (reconnaissance par mots-clés, FR/EN, tickers + noms complets)
# --------------------------------------------------------------------
def normalize_symbols_in_text(text):
    """Remplace les noms complets connus (bitcoin, ethereum...) par leur
    ticker dans le texte, pour que find_symbols_in_text les retrouve."""
    out = text
    # Trier par longueur décroissante pour matcher "binance coin" avant "binance".
    for name in sorted(ALIASES, key=len, reverse=True):
        out = re.sub(re.escape(name), ALIASES[name], out, flags=re.IGNORECASE)
    return out


def find_symbols_in_text(text, known_symbols):
    text_norm = normalize_symbols_in_text(text)
    text_upper = text_norm.upper()
    found = []
    for sym in known_symbols:
        if re.search(rf"\b{re.escape(sym)}\b", text_upper):
            found.append(sym)
    return found


# --------------------------------------------------------------------
# Détection de langue (heuristique légère par mots-outils) : pas une vraie
# détection de langue, juste de quoi savoir dans quelle langue répondre.
# Par défaut (égalité ou aucun indice) : français.
# --------------------------------------------------------------------
_EN_HINTS = {
    "the", "is", "are", "what", "which", "how", "who", "please", "now",
    "and", "for", "with", "you", "your", "can", "could", "would", "do",
    "does", "did", "there", "here", "price", "live", "current", "trend",
    "basket", "portfolio", "between", "most", "least", "best", "worst",
    "gained", "lost", "rose", "fell", "fallen", "risen", "increase",
    "decrease", "growth", "drop", "dropped", "buy", "sell", "buying",
    "selling", "buyers", "sellers", "today", "right", "much", "coins",
    "coin", "asset", "assets", "about", "tell", "show", "of", "in", "at",
    "this", "that", "its",
}
_FR_HINTS = {
    "quelle", "quel", "est", "sont", "le", "la", "les", "de", "du", "des",
    "un", "une", "et", "avec", "pour", "sur", "entre", "plus", "moins",
    "combien", "quoi", "comment", "pourquoi", "fais", "propose", "parle",
    "moi", "ça", "cette", "ce", "actif", "actifs", "monnaie",
    "achètent", "vendent",
}


def detect_lang(text):
    words = re.findall(r"[a-zà-ÿ']+", text.lower())
    word_set = set(words)
    en_score = sum(1 for w in word_set if w in _EN_HINTS)
    fr_score = sum(1 for w in word_set if w in _FR_HINTS)
    return "en" if en_score > fr_score else "fr"


def period_label(n_days, lang):
    if lang == "en":
        return f"over the last {n_days} days" if n_days else "over the available period"
    return f"sur les {n_days} derniers jours" if n_days else "sur la période disponible"


def answer(question, data: CryptoData):
    q = question.strip()
    q_lower = q.lower()
    lang = detect_lang(q)
    if q_lower == "aide":
        lang = "fr"
    elif q_lower == "help":
        lang = "en"

    if q_lower in ("aide", "help", "?"):
        if lang == "en":
            return (
                "Available commands:\n"
                "  - list\n"
                "  - which crypto is least correlated?\n"
                "  - which pair is most correlated?\n"
                "  - volatility of <SYMBOL or name>\n"
                "  - correlation between <SYMBOL1> and <SYMBOL2>\n"
                "  - performance / trend of <SYMBOL or name>\n"
                "  - which crypto gained / lost the most?\n"
                "  - compare <SYMBOL1> and <SYMBOL2>\n"
                "  - suggest a diversified basket of <N> cryptos\n"
                "  - tell me about <SYMBOL or name>  (full summary)\n"
                "  - current price / live price / trading volume of <SYMBOL or name>  (real-time API call)\n"
                "  - refresh the data / update\n"
                "  - quit / exit\n"
                "\n"
                "This bot gives factual info, not buy/sell advice. You can ask in French or English."
            )
        return (
            "Commandes disponibles :\n"
            "  - liste / list\n"
            "  - quelle crypto est la moins corrélée ?\n"
            "  - quelle est la paire la plus corrélée ?\n"
            "  - volatilité de <SYMBOLE ou nom>\n"
            "  - corrélation entre <SYMBOLE1> et <SYMBOLE2>\n"
            "  - performance / évolution de <SYMBOLE ou nom>\n"
            "  - quelle crypto a le plus / le moins progressé ?\n"
            "  - compare <SYMBOLE1> et <SYMBOLE2>\n"
            "  - propose un panier diversifié de <N> cryptos\n"
            "  - parle-moi de <SYMBOLE ou nom>  (résumé complet)\n"
            "  - prix actuel / cours en direct / volume d'échange de <SYMBOLE ou nom>  (appel API en temps réel)\n"
            "  - actualise les données / refresh\n"
            "  - quitter / exit\n"
            "\n"
            "Ce bot donne des infos factuelles, pas des conseils d'achat/vente. "
            "Tu peux aussi poser tes questions en anglais."
        )

    if any(w in q_lower for w in ["actualise", "rafraîchi", "rafraichi", "refresh", "update"]):
        ok = refresh_data()
        if ok:
            data.load()
            return "Done, the data is up to date." if lang == "en" else "C'est fait, les données sont à jour."
        return ("The refresh failed (see message above)." if lang == "en"
                else "L'actualisation a échoué (voir message ci-dessus).")

    # Cours en direct : indépendant des CSV historiques, un appel API à
    # l'instant présent. On cherche le symbole avec la liste globale pour
    # que ça marche même si les CSV n'ont pas encore été générés.
    if any(w in q_lower for w in [
        "prix actuel", "cours actuel", "en direct", "prix en direct",
        "cours en direct", "combien vaut", "vaut combien",
        "prix maintenant", "cours maintenant", "live price",
        "current price", "price now", "right now", "how much is",
        "what is the price", "what's the price", "trading volume",
        "buy volume", "sell volume", "buyers", "sellers", "buying", "selling",
        "volume", "achètent", "achete", "vendent", "vende", "achats", "ventes",
        "activité", "activite", "s'échange", "s'echange",
    ]):
        live_found = find_symbols_in_text(q, SYMBOLS)
        if not live_found:
            if lang == "en":
                return "Specify which crypto (e.g. \"current price of bitcoin\")."
            return ("Précise quelle crypto (ex: \"prix actuel de BTC\" ou "
                    "\"volume d'échange de bitcoin\").")
        quotes, err = fetch_live_quote(live_found, lang)
        if err:
            return (f"Couldn't fetch the live price: {err}" if lang == "en"
                    else f"Impossible de récupérer le cours en direct : {err}")
        lines = []
        for sym in live_found:
            q_data = quotes.get(sym)
            if not q_data:
                lines.append(f"{sym}: no quote received." if lang == "en" else f"{sym} : pas de cotation reçue.")
                continue
            c24 = q_data["change_24h"]
            c7 = q_data["change_7d"]
            vol24 = q_data.get("volume_24h")
            volchg = q_data.get("volume_change_24h")
            na = "n/a" if lang == "en" else "n/d"
            c24_txt = f"{c24:+.2f}%" if c24 is not None else na
            c7_txt = f"{c7:+.2f}%" if c7 is not None else na
            if lang == "en":
                line = f"{sym}: ${q_data['price']:,.2f}  (24h: {c24_txt}, 7d: {c7_txt})"
            else:
                line = f"{sym} : ${q_data['price']:,.2f}  (24h : {c24_txt}, 7j : {c7_txt})"
            if vol24 is not None:
                if lang == "en":
                    volchg_txt = f", {volchg:+.1f}% vs yesterday" if volchg is not None else ""
                    line += f"\n     24h trading volume: ${vol24:,.0f}{volchg_txt}"
                else:
                    volchg_txt = f", {volchg:+.1f}% vs la veille" if volchg is not None else ""
                    line += f"\n     Volume échangé sur 24h : ${vol24:,.0f}{volchg_txt}"
            lines.append(line)
        if lang == "en":
            return "\n".join(lines) + (
                "\n\n(Volume measures market activity, not a number of people -- "
                "no public API gives that figure.)"
            )
        return "\n".join(lines) + (
            "\n\n(Le volume mesure l'activité du marché, pas le nombre de "
            "personnes -- aucune API publique ne donne ce chiffre-là.)"
        )

    if not data.ready():
        if lang == "en":
            return ("I don't have any data yet. Run lancer_top10.bat first, "
                    "or type \"refresh the data\".")
        return ("Je n'ai pas encore de données. Lance d'abord lancer_top10.bat, "
                "ou tape \"actualise les données\".")

    symbols = data.symbols()
    found = find_symbols_in_text(q, symbols)
    n_days = data.period_days()
    period_txt = period_label(n_days, lang)

    if re.search(r"\bliste\b|\blist\b", q_lower):
        return ("Tracked cryptos: " if lang == "en" else "Cryptos suivies : ") + ", ".join(symbols)

    # Comparaison explicite de deux actifs
    if "compar" in q_lower and len(found) >= 2:
        a, b = found[0], found[1]
        pa, pb = data.performance(a), data.performance(b)
        if lang == "en":
            lines = [f"Comparison {a} vs {b}:"]
            lines.append(f"  - Annualized volatility: {a} {data.vol[a]:.1f}%  |  {b} {data.vol[b]:.1f}%")
            lines.append(f"  - Correlation between the two: {data.corr.loc[a, b]:.2f}")
            if pa is not None and pb is not None:
                lines.append(f"  - Performance {period_txt}: {a} {pa:+.1f}%  |  {b} {pb:+.1f}%")
        else:
            lines = [f"Comparaison {a} vs {b} :"]
            lines.append(f"  - Volatilité annualisée : {a} {data.vol[a]:.1f}%  |  {b} {data.vol[b]:.1f}%")
            lines.append(f"  - Corrélation entre les deux : {data.corr.loc[a, b]:.2f}")
            if pa is not None and pb is not None:
                lines.append(f"  - Performance {period_txt} : {a} {pa:+.1f}%  |  {b} {pb:+.1f}%")
        return "\n".join(lines)

    # Panier diversifié
    if any(w in q_lower for w in ["diversif", "panier", "portefeuille", "basket", "portfolio"]):
        n_match = re.search(r"\b(\d+)\b", q_lower)
        n = int(n_match.group(1)) if n_match else 3
        n = max(2, min(n, len(symbols)))
        return suggest_diversified_basket(data.corr, n, lang)

    # Performance / évolution / tendance
    if any(w in q_lower for w in [
        "performance", "évolution", "evolution", "tendance", "trend",
        "progressé", "progresse", "monté", "monte", "baissé", "baisse",
        "chute", "gagné", "perdu", "gained", "lost", "rose", "fell",
        "fallen", "risen", "increase", "decrease", "growth", "dropped",
    ]):
        if any(w in q_lower for w in [
            "plus progressé", "le plus monté", "meilleure performance", "a le plus",
            "best performance", "gained the most", "risen the most", "increased the most",
        ]):
            perf = data.performance_all()
            if perf.empty:
                return ("No price data available to compute performance." if lang == "en"
                        else "Pas de données de prix disponibles pour calculer la performance.")
            top = perf.index[0]
            if lang == "en":
                return (f"Best performance {period_txt}: {top} ({perf.iloc[0]:+.1f}%)\n"
                        + "Full ranking:\n" + perf.round(1).to_string())
            return (f"Meilleure performance {period_txt} : {top} ({perf.iloc[0]:+.1f}%)\n"
                    + "Classement complet :\n" + perf.round(1).to_string())
        if any(w in q_lower for w in [
            "moins progressé", "le moins monté", "pire performance", "a le moins",
            "le plus baissé", "worst performance", "lost the most", "fallen the most",
            "dropped the most",
        ]):
            perf = data.performance_all()
            if perf.empty:
                return ("No price data available to compute performance." if lang == "en"
                        else "Pas de données de prix disponibles pour calculer la performance.")
            worst = perf.index[-1]
            if lang == "en":
                return (f"Worst performance {period_txt}: {worst} ({perf.iloc[-1]:+.1f}%)\n"
                        + "Full ranking:\n" + perf.round(1).to_string())
            return (f"Pire performance {period_txt} : {worst} ({perf.iloc[-1]:+.1f}%)\n"
                    + "Classement complet :\n" + perf.round(1).to_string())
        if found:
            sym = found[0]
            p = data.performance(sym)
            if p is None:
                return (f"No price data available for {sym}." if lang == "en"
                        else f"Pas de données de prix disponibles pour {sym}.")
            if lang == "en":
                direction = "up" if p > 0 else ("down" if p < 0 else "flat")
                return f"Performance of {sym} {period_txt}: {p:+.1f}% ({direction})."
            direction = "en hausse" if p > 0 else ("en baisse" if p < 0 else "stable")
            return f"Performance de {sym} {period_txt} : {p:+.1f}% ({direction})."
        perf = data.performance_all()
        if not perf.empty:
            if lang == "en":
                return f"Performance {period_txt}, full ranking:\n" + perf.round(1).to_string()
            return f"Performance {period_txt}, classement complet :\n" + perf.round(1).to_string()

    # Corrélation entre deux actifs nommés explicitement
    if "corr" in q_lower:
        if len(found) >= 2:
            a, b = found[0], found[1]
            val = data.corr.loc[a, b]
            return (f"Correlation {a}/{b}: {val:.2f}" if lang == "en" else f"Corrélation {a}/{b} : {val:.2f}")
        if "moins" in q_lower or "least" in q_lower or "decorrel" in q_lower or "décorrél" in q_lower:
            return least_correlated(data.corr, lang)
        if "plus" in q_lower or "most" in q_lower:
            return most_correlated_pair(data.corr, lang)
        if len(found) == 1:
            sym = found[0]
            avg = data.corr[sym].drop(index=sym).mean()
            return (f"Average correlation of {sym} with the others: {avg:.2f}" if lang == "en"
                    else f"Corrélation moyenne de {sym} avec les autres : {avg:.2f}")

    # Volatilité
    if "volatil" in q_lower or "risqu" in q_lower or "risk" in q_lower:
        if found:
            sym = found[0]
            return (f"Annualized volatility of {sym}: {data.vol[sym]:.1f}%" if lang == "en"
                    else f"Volatilité annualisée de {sym} : {data.vol[sym]:.1f}%")
        if "moins" in q_lower or "least" in q_lower or "stable" in q_lower:
            sym = data.vol.idxmin()
            return (f"Least volatile: {sym} ({data.vol[sym]:.1f}%/year)" if lang == "en"
                    else f"La moins volatile : {sym} ({data.vol[sym]:.1f}%/an)")
        if "plus" in q_lower or "most" in q_lower:
            sym = data.vol.idxmax()
            return (f"Most volatile: {sym} ({data.vol[sym]:.1f}%/year)" if lang == "en"
                    else f"La plus volatile : {sym} ({data.vol[sym]:.1f}%/an)")
        if lang == "en":
            return "Volatility ranking:\n" + data.vol.sort_values(ascending=False).round(1).to_string()
        return "Classement volatilité :\n" + data.vol.sort_values(ascending=False).round(1).to_string()

    # Résumé complet : dès qu'un symbole est identifié et qu'aucune autre
    # intention n'a matché au-dessus, on donne un aperçu complet plutôt que
    # de répondre "je n'ai pas compris" — c'est ce qui rend le bot utile
    # même quand la question est formulée librement.
    if found:
        sym = found[0]
        avg_corr = data.corr[sym].drop(index=sym).mean()
        closest = data.corr[sym].drop(index=sym).idxmax()
        furthest = data.corr[sym].drop(index=sym).idxmin()
        p = data.performance(sym)
        if lang == "en":
            lines = [f"Summary for {sym}:"]
            lines.append(f"  - Annualized volatility: {data.vol[sym]:.1f}%")
            if p is not None:
                lines.append(f"  - Performance {period_txt}: {p:+.1f}%")
            lines.append(f"  - Average correlation with other assets: {avg_corr:.2f}")
            lines.append(f"  - Most correlated with {sym}: {closest} ({data.corr.loc[sym, closest]:.2f})")
            lines.append(f"  - Least correlated with {sym}: {furthest} ({data.corr.loc[sym, furthest]:.2f})")
        else:
            lines = [f"Résumé pour {sym} :"]
            lines.append(f"  - Volatilité annualisée : {data.vol[sym]:.1f}%")
            if p is not None:
                lines.append(f"  - Performance {period_txt} : {p:+.1f}%")
            lines.append(f"  - Corrélation moyenne avec les autres actifs : {avg_corr:.2f}")
            lines.append(f"  - Le plus corrélé à {sym} : {closest} ({data.corr.loc[sym, closest]:.2f})")
            lines.append(f"  - Le moins corrélé à {sym} : {furthest} ({data.corr.loc[sym, furthest]:.2f})")
        return "\n".join(lines)

    return ("I didn't understand that. Type \"help\" to see what I can do." if lang == "en"
            else "Je n'ai pas compris. Tape \"aide\" pour voir ce que je sais faire.")


def least_correlated(corr, lang="fr"):
    avg_abs_corr = corr.abs().apply(lambda col: col.drop(labels=[col.name]).mean())
    sym = avg_abs_corr.idxmin()
    if lang == "en":
        return (f"Least correlated with the rest of the market: {sym} "
                f"(average absolute correlation with the others: {avg_abs_corr[sym]:.2f})")
    return (f"La moins corrélée au reste du marché : {sym} "
            f"(corrélation moyenne absolue avec les autres : {avg_abs_corr[sym]:.2f})")


def most_correlated_pair(corr, lang="fr"):
    pairs = corr.where(np.triu(np.ones(corr.shape), k=1).astype(bool)).stack().dropna()
    (a, b), val = pairs.idxmax(), pairs.max()
    if lang == "en":
        return f"Most correlated pair: {a}/{b} ({val:.2f})"
    return f"La paire la plus corrélée : {a}/{b} ({val:.2f})"


def suggest_diversified_basket(corr, n, lang="fr"):
    """Sélection gloutonne : part de l'actif le moins corrélé au marché,
    puis ajoute à chaque étape celui qui minimise la corrélation moyenne
    avec les actifs déjà choisis."""
    symbols = list(corr.columns)
    avg_abs_corr = corr.abs().apply(lambda col: col.drop(labels=[col.name]).mean())
    selected = [avg_abs_corr.idxmin()]

    while len(selected) < n:
        remaining = [s for s in symbols if s not in selected]
        scores = {}
        for s in remaining:
            scores[s] = np.mean([abs(corr.loc[s, sel]) for sel in selected])
        best = min(scores, key=scores.get)
        selected.append(best)

    if lang == "en":
        return (f"Suggested diversified basket ({n} assets): {', '.join(selected)}\n"
                f"(greedy selection minimizing the average correlation between chosen assets)")
    return (f"Panier diversifié suggéré ({n} actifs) : {', '.join(selected)}\n"
            f"(sélection gloutonne minimisant la corrélation moyenne entre les actifs choisis)")


# --------------------------------------------------------------------
# Boucle principale
# --------------------------------------------------------------------
def main():
    print("=" * 50)
    print(" Crypto Bot — pose ta question (\"aide\" pour la liste)")
    print("=" * 50)
    data = CryptoData()
    if not data.ready():
        print("Aucune donnée trouvée pour l'instant. Tape \"actualise les "
              "données\" pour les récupérer via l'API CMC, ou lance "
              "lancer_top10.bat d'abord.")

    while True:
        try:
            question = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nÀ bientôt !")
            break
        if not question:
            continue
        if question.lower() in ("quitter", "quit", "exit", "q"):
            print("À bientôt !")
            break
        print(answer(question, data))


if __name__ == "__main__":
    main()
