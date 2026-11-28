# Crypto Correlation & Volatility — Build with CMC API Hackathon

Un bot en ligne de commande + un dashboard interactif pour explorer la **corrélation** et la **volatilité** des 10 plus grosses cryptomonnaies (BTC, ETH, XRP, BNB, SOL, DOGE, ADA, TRX, LINK, AVAX), à partir des cours historiques de l'[API CoinMarketCap](https://coinmarketcap.com/api).

**Track : Data and Visualisation**

🔗 **Dashboard interactif en ligne :** https://isaacprn0-lgtm.github.io/crypto-correlation-volatility-cmc/

---

## Ce que ça fait

- Récupère 90 jours de cours de clôture quotidiens pour 10 cryptos via l'API CMC.
- Calcule la matrice de corrélation des rendements quotidiens et la volatilité annualisée de chaque actif.
- `crypto_bot.py` : un assistant en ligne de commande, en français, qui répond à des questions du type
  *"quelle crypto est la moins corrélée ?"*, *"volatilité de BTC"*, *"propose-moi un panier diversifié de 3 cryptos"*.
- Le dashboard web reproduit les mêmes calculs de façon interactive et partageable : heatmap de corrélation,
  classement de volatilité, courbe de prix normalisés, explorateur de paires, et suggestion de panier diversifié
  (algorithme glouton qui minimise la corrélation moyenne entre les actifs choisis).

## Endpoints CMC API utilisés

| Endpoint | Usage |
|---|---|
| `GET /v1/cryptocurrency/map` | Résout chaque symbole (`BTC`, `ETH`, ...) vers son identifiant interne CMC. |
| `GET /v5/cryptocurrency/ohlcv/historical` | Récupère l'historique OHLCV quotidien (90 jours) pour chaque actif, un identifiant à la fois. |

## Preuve d'un appel API réel

Extrait de `crypto_bot.py` / `crypto_top10.py` (code réellement utilisé pour générer les données de ce dépôt) :

```python
BASE_URL = "https://pro-api.coinmarketcap.com"

def get_daily_closes(crypto_id, days, headers, interval="1d"):
    url = f"{BASE_URL}/v5/cryptocurrency/ohlcv/historical"
    params = {"id": crypto_id, "interval": interval, "count": days}
    r = requests.get(url, headers=headers, params=params, timeout=30)
    r.raise_for_status()
    candles = r.json()["data"]
    ...
```

Forme de la réponse renvoyée par cet endpoint (structure réelle, valeurs tronquées) :

```json
{
  "data": [
    [1795027200000, 60494.70, 61820.12, 59880.01, 60494.70, 1284011, null, null, null, "2026-11-26T00:00:00.000Z"],
    [1795113600000, 60494.70, 60601.33, 59012.44, 59866.37, 1392207, null, null, null, "2026-11-27T00:00:00.000Z"]
  ]
}
```

Chaque ligne est une bougie quotidienne `[timestamp_open, open, high, low, close, volume, ..., close_time]`.
Ces appels, répétés pour les 10 actifs sur 90 jours, ont produit les fichiers `prices.csv`, `correlation_matrix.csv`
et `volatility.csv` de ce dépôt — par exemple, la volatilité annualisée calculée à partir de ces données :

```
AVAX,87.27
ADA,73.05
LINK,71.89
DOGE,65.23
XRP,61.13
SOL,57.72
ETH,50.93
BNB,45.27
BTC,40.29
TRX,30.05
```

## Ce que l'API a permis / où ça a coincé

- **Permis** : le endpoint OHLCV historique (`/v5/.../ohlcv/historical`) donne directement les clôtures quotidiennes
  nécessaires au calcul de rendements log et de volatilité annualisée, sans retraitement lourd côté client.
- **Point de friction** : cet endpoint n'accepte qu'un seul `id` à la fois (pas de requête groupée pour plusieurs
  actifs), ce qui oblige à faire une requête séquentielle par actif — avec une pause (`time.sleep(1.2)`) entre
  chaque appel pour rester sous les limites de rate-limit du plan Startup. Pour 10 actifs, ça fait 10 appels
  séquentiels à chaque rafraîchissement plutôt qu'un seul appel groupé.

## Lancer le projet

```bash
pip install requests pandas numpy matplotlib seaborn
# Renseigner la clé API dans cmc_api_key.txt (une seule ligne) ou en variable d'env CMC_API_KEY
python crypto_top10.py     # génère/rafraîchit prices.csv, correlation_matrix.csv, volatility.csv, les PNG
python crypto_bot.py       # assistant en ligne de commande pour explorer les résultats
```

Le dashboard interactif (`index.html`) est une page autonome (données embarquées, aucune dépendance externe
hormis D3.js via CDN public) : elle peut être ouverte directement en local ou via le lien GitHub Pages ci-dessus.

---

*Soumission pour le "Build with CMC API Hackathon Round 2" (DoraHacks), track Data and Visualisation.*
