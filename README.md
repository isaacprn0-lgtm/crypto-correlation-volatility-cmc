# Crypto Correlation & Volatility — Build with CMC API Hackathon

Un bot en ligne de commande + un dashboard interactif pour explorer la **corrélation** et la **volatilité** des 10 plus grosses cryptomonnaies (BTC, ETH, XRP, BNB, SOL, DOGE, ADA, TRX, LINK, AVAX), à partir des cours historiques de l'[API CoinMarketCap](https://coinmarketcap.com/api) — et, désormais, de leur **instantané en direct** (prix, capitalisation, variation 24h/7j, logo) rafraîchi automatiquement.

**Track : Data and Visualisation**

🔗 **Dashboard interactif en ligne :** https://isaacprn0-lgtm.github.io/crypto-correlation-volatility-cmc/

---

## Ce que ça fait

- Récupère 90 jours de cours de clôture quotidiens pour 10 cryptos via l'API CMC, et calcule la matrice de corrélation des rendements quotidiens ainsi que la volatilité annualisée de chaque actif.
- Récupère aussi un **instantané en direct** (prix, capitalisation, variation 24h/7j, rang, logo, tags) pour les mêmes 10 actifs, rafraîchi automatiquement toutes les quelques heures par une Action GitHub (voir plus bas) — sans jamais exposer la clé API dans la page.
- `crypto_bot.py` : un assistant en ligne de commande, en français, qui répond à des questions du type
  *"quelle crypto est la moins corrélée ?"*, *"volatilité de BTC"*, *"propose-moi un panier diversifié de 3 cryptos"*.
- Le dashboard web reproduit les mêmes calculs de façon interactive et partageable :
  - heatmap de corrélation, classement de volatilité, courbe de prix normalisés ;
  - un **leaderboard** triable (prix, variation 24h, capitalisation, volatilité, performance, corrélation moyenne) ;
  - un **profil par actif** (vue dédiée : instantané en direct + performance/volatilité/corrélation sur 90 jours) ;
  - une **corrélation glissante sur 30 jours** entre deux actifs choisis (comment leur relation évolue dans le temps) ;
  - un explorateur de paires et une suggestion de panier diversifié (algorithme glouton qui minimise la corrélation moyenne entre les actifs choisis) ;
  - un assistant conversationnel bilingue (français/anglais) qui répond aussi aux questions de prix en direct.
- un assistant d'analyse en 5 modules dans l'onglet **Assistant** (Analyste IA, Analyseur technique, Gestionnaire de risque, Bot de backtesting, Journal de trading), complété par un **optimiseur de portefeuille** (mix à variance minimale sur vos positions), une **analyse de corrélation en régime** (version dédiée et journalisée de la corrélation glissante ci-dessus, avec lecture en langage clair) et un **gestionnaire d'alertes** (seuils de prix/volatilité, avec historique des franchissements) ;
- un onglet **News** avec l'actualité crypto en direct (flux RSS publics CoinDesk/Cointelegraph/Decrypt/CryptoSlate, rafraîchi automatiquement, aucune clé API requise).

## Endpoints CMC API utilisés

| Endpoint | Usage |
|---|---|
| `GET /v1/cryptocurrency/map` | Résout chaque symbole (`BTC`, `ETH`, ...) vers son identifiant interne CMC. |
| `GET /v5/cryptocurrency/ohlcv/historical` | Récupère l'historique OHLCV quotidien (90 jours) pour chaque actif, un identifiant à la fois. |
| `GET /v1/cryptocurrency/quotes/latest` | Instantané en direct : prix, variation 24h/7j, capitalisation, volume, rang — les 10 actifs en un seul appel. |
| `GET /v1/cryptocurrency/info` | Métadonnées : logo, tags, site officiel — les 10 actifs en un seul appel. |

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

Même logique côté instantané en direct, extrait de `fetch_live_snapshot.py` :

```python
def get_quotes(ids_by_symbol):
    ids = ",".join(str(i) for i in ids_by_symbol.values())
    url = f"{BASE_URL}/v1/cryptocurrency/quotes/latest"
    r = requests.get(url, headers=HEADERS, params={"id": ids, "convert": "USD"}, timeout=30)
    r.raise_for_status()
    return r.json()["data"]   # un seul appel pour les 10 actifs
```

## Ce que l'API a permis / où ça a coincé

- **Permis** : le endpoint OHLCV historique (`/v5/.../ohlcv/historical`) donne directement les clôtures quotidiennes
  nécessaires au calcul de rendements log et de volatilité annualisée, sans retraitement lourd côté client.
  `/v1/cryptocurrency/quotes/latest` et `/v1/cryptocurrency/info`, eux, acceptent une liste d'IDs en un seul appel —
  bien plus léger, ce qui permet de les rafraîchir souvent sans consommer le quota du plan Startup.
- **Point de friction** : l'endpoint historique n'accepte qu'un seul `id` à la fois (pas de requête groupée pour
  plusieurs actifs), ce qui oblige à faire une requête séquentielle par actif — avec une pause (`time.sleep(1.2)`)
  entre chaque appel pour rester sous les limites de rate-limit. Pour 10 actifs, ça fait 10 appels séquentiels à
  chaque rafraîchissement plutôt qu'un seul appel groupé ; c'est pour ça que l'historique se rafraîchit une fois
  par jour (`refresh-history.yml`) alors que l'instantané en direct, lui, peut se permettre toutes les 3h
  (`refresh-live.yml`).

## Rafraîchissement automatique (GitHub Actions)

Trois workflows tournent sur ce dépôt (`.github/workflows/`), chacun déclenchable aussi à la main (`workflow_dispatch`) :

| Workflow | Fréquence | Fait |
|---|---|---|
| `refresh-live.yml` | toutes les 3h | `fetch_live_snapshot.py` (2 appels API) puis réécrit la partie "instantané en direct" de `index.html`. |
| `refresh-history.yml` | une fois par jour | `crypto_top10.py` (10 appels API) + `fetch_live_snapshot.py`, puis réécrit toute la fenêtre de 90 jours dans `index.html`. |
| `refresh-news.yml` | toutes les 4h | `fetch_news.py` (flux RSS publics CoinDesk/Cointelegraph/Decrypt/CryptoSlate, sans appel à l'API CMC) réécrit `news.json`, lu directement par l'onglet News du dashboard. |

Les deux appellent ensuite `build_data.py`, qui repère un bloc marqué (`<!-- DATA:START -->` / `<!-- DATA:END -->`)
dans `index.html` et ne remplace que ce bloc — le reste de la page (mise en page, logique du dashboard, assistant)
n'est jamais touché par le build automatique.

La clé API ne quitte jamais GitHub : elle est stockée comme secret de dépôt (`CMC_API_KEY`, à ajouter soi-même dans
*Settings → Secrets and variables → Actions*) et n'est utilisée que côté serveur par ces deux workflows — jamais
embarquée dans la page, jamais appelée depuis le navigateur (la doc CMC déconseille explicitement les appels
client-side à l'API Pro). Le troisième workflow, `refresh-news.yml`, n'a besoin d'aucune clé : il ne lit que des flux RSS publics et ne touche jamais au bloc de données ci-dessus (il réécrit uniquement `news.json`).

## Lancer le projet

```bash
pip install requests pandas numpy matplotlib seaborn
# Renseigner la clé API dans cmc_api_key.txt (une seule ligne) ou en variable d'env CMC_API_KEY
python crypto_top10.py          # génère/rafraîchit prices.csv, correlation_matrix.csv, volatility.csv, les PNG
python fetch_live_snapshot.py   # génère/rafraîchit live_snapshot.json (prix, cap. marché, logos...)
python build_data.py            # réécrit le bloc de données de index.html à partir des fichiers ci-dessus
python crypto_bot.py            # assistant en ligne de commande pour explorer les résultats
python fetch_news.py           # génère/rafraîchit news.json (flux RSS publics, lu par l'onglet News du dashboard, aucune clé requise)
```

Le dashboard interactif (`index.html`) est une page autonome (données embarquées, aucune dépendance externe
hormis D3.js via CDN public) : elle peut être ouverte directement en local ou via le lien GitHub Pages ci-dessus.
En production, les deux Actions GitHub ci-dessus la tiennent à jour automatiquement — pas besoin de relancer ces
commandes à la main une fois `CMC_API_KEY` configurée.

---

*Soumission pour le "Build with CMC API Hackathon Round 2" (DoraHacks), track Data and Visualisation.*
