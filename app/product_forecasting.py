"""
Forecasting par produit — Assistant IA Pharmacie.

Construit un dataset mensuel de ventes PAR PRODUIT directement depuis
PostgreSQL (lecture seule), qualifie chaque produit (données suffisantes
ou non) et génère des prévisions mensuelles indépendantes du forecast
global, avec la même configuration Prophet que le modèle officiel
(changepoint_prior_scale = 0.5).

Aucune valeur n'est codée en dur : tout est calculé depuis les données
réelles. Les prévisions sont persistées dans un cache JSON
(data/models/previsions_produits.json) et régénérées périodiquement
(une fois que le mois précédent est complet) pour que la page reste
rapide. La génération parallélise les entraînements Prophet.
"""

import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
from prophet import Prophet

try:
    from .forecasting_model import CONFIG_MODELE
    from .database import execute_select_complet
except ImportError:
    from forecasting_model import CONFIG_MODELE
    from database import execute_select_complet


# La console Windows (cp1252) ne sait pas afficher certains caractères
# (accents, ✓) ; on force la sortie en UTF-8 pour un affichage correct.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError, OSError):
    pass


CHANGEPOINT_PRIOR_SCALE = 0.5
HORIZON_DEFAUT = 3
NB_OBS_MIN = 12          # au moins 1 an d'historique pour prévoir
TAUX_TROUS_MAX = 0.25    # au maximum 25 % de mois manquants
WORKERS = 8              # entraînements Prophet en parallèle


def _chemin_cache(periods: int) -> str:
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(racine, "data", "models",
                        f"previsions_produits_{periods}.json")


def mois_courant_reference(mois_reference=None) -> pd.Period:
    """Mois de départ des prévisions (mois courant par défaut)."""
    if mois_reference is None:
        return pd.Timestamp.now().to_period("M")
    if isinstance(mois_reference, pd.Period):
        return mois_reference
    return pd.Timestamp(mois_reference).to_period("M")


# ----------------------------------------------------------------------
# 1. Dataset mensuel par produit (PostgreSQL, lecture seule)
# ----------------------------------------------------------------------

def charger_ventes_mensuelles_produits(mois_reference=None) -> dict:
    """Ventes mensuelles par produit (mois complets uniquement).

    Retourne {produit_id: {nom, categorie, serie: DataFrame[ds, y]}}.
    Le mois courant (référent) est exclu car incomplet.
    """

    mois_courant = mois_courant_reference(mois_reference)
    fin = mois_courant.to_timestamp()

    # Requête interne analytique : un groupe par produit × mois (~2000
    # lignes) — execute_select_complet, sans le plafond conversationnel
    # de 200 lignes qui tronquait les séries à 5 produits.
    lignes = execute_select_complet(
        "SELECT p.id, p.nom, p.categorie, "
        "       TO_CHAR(DATE_TRUNC('month', v.date_vente), 'YYYY-MM-01') AS ds, "
        "       SUM(v.quantite) AS y "
        "FROM ventes v "
        "JOIN produits p ON p.id = v.produit_id "
        "WHERE v.date_vente < %s "
        "GROUP BY p.id, p.nom, p.categorie, 4 "
        "ORDER BY p.id, ds",
        (fin,),
    )

    produits = {}
    for ligne in lignes:
        pid = int(ligne["id"])
        produits.setdefault(pid, {
            "id": pid,
            "nom": ligne["nom"],
            "categorie": ligne["categorie"],
            "serie": [],
        })
        produits[pid]["serie"].append({
            "ds": ligne["ds"],
            "y": int(ligne["y"]),
        })

    for pid in produits:
        df = pd.DataFrame(produits[pid]["serie"])
        df["ds"] = pd.to_datetime(df["ds"])
        df["y"] = df["y"].astype(float)
        produits[pid]["serie"] = df.sort_values("ds").reset_index(drop=True)

    return produits


# ----------------------------------------------------------------------
# 2. Qualification des séries
# ----------------------------------------------------------------------

def qualifier_serie(df: pd.DataFrame) -> dict:
    """Vérifie si un produit peut être prévu (historique suffisant).

    Règles (documentées) :
      - nb d'observations >= 12 (au moins 1 an) ;
      - couverture >= 12 mois ;
      - pas de valeur NULL ou négative ;
      - trous de mois <= 25 % de la couverture ;
      - somme des ventes > 0.
    """

    stats = {
        "debut": None,
        "fin": None,
        "mois_complets": 0,
        "couverture_mois": 0,
        "trous": 0,
        "total": 0.0,
        "moyenne": 0.0,
        "valeurs_invalides": 0,
    }

    if df is None or df.empty:
        return {**stats, "disponible": False, "motif": "aucune_donnee"}

    series_mois = df["ds"].dt.to_period("M")

    stats["debut"] = str(series_mois.min())
    stats["fin"] = str(series_mois.max())
    stats["mois_complets"] = int(len(df))
    stats["total"] = float(df["y"].sum())
    stats["moyenne"] = float(df["y"].mean()) if len(df) else 0.0

    couverture = int((series_mois.max() - series_mois.min()).n + 1)
    stats["couverture_mois"] = couverture
    stats["trous"] = couverture - int(len(df))

    invalides = int(df["y"].isna().sum()) + int((df["y"] < 0).sum())
    stats["valeurs_invalides"] = invalides

    motif = None
    if len(df) < NB_OBS_MIN:
        motif = "historique_insuffisant"
    elif couverture < NB_OBS_MIN:
        motif = "couverture_insuffisante"
    elif invalides > 0:
        motif = "valeurs_invalides"
    elif stats["trous"] > TAUX_TROUS_MAX * couverture:
        motif = "trous_importants"
    elif stats["total"] <= 0:
        motif = "aucune_vente"

    return {**stats, "disponible": motif is None, "motif": motif}


# ----------------------------------------------------------------------
# 3. Prévision d'un produit
# ----------------------------------------------------------------------

def prevoir_serie(df: pd.DataFrame, dates: pd.Series) -> dict:
    """Prévision Prophet (config officielle) sur les dates demandées."""

    modele = Prophet(**CONFIG_MODELE)
    modele.changepoint_prior_scale = CHANGEPOINT_PRIOR_SCALE
    modele.fit(df[["ds", "y"]].sort_values("ds"))

    tableau = modele.predict(pd.DataFrame({"ds": pd.to_datetime(dates)}))

    return [
        {
            "date": pd.to_datetime(r["ds"]).strftime("%Y-%m-%d"),
            "prediction": float(r["yhat"]),
            "lower": float(r["yhat_lower"]),
            "upper": float(r["yhat_upper"]),
        }
        for _, r in tableau.iterrows()
    ]


# ----------------------------------------------------------------------
# 4. Cache persistant
# ----------------------------------------------------------------------

def _lire_cache(periods: int) -> dict:
    chemin = _chemin_cache(periods)
    if not os.path.exists(chemin):
        return None
    try:
        with open(chemin, encoding="utf-8") as fichier:
            return json.load(fichier)
    except (json.JSONDecodeError, OSError):
        return None


def _ecrire_cache(donnees: dict, periods: int) -> str:
    chemin = _chemin_cache(periods)
    with open(chemin, "w", encoding="utf-8") as fichier:
        json.dump(donnees, fichier, ensure_ascii=False, indent=2)
    return chemin


def obtenir_previsions_produits(periods: int = HORIZON_DEFAUT,
                                mois_reference=None) -> dict:
    """Prévisions par produit, avec cache persistant (un fichier par horizon).

    Recalcul automatique (régénération périodique) quand :
      - le mois de référence a changé (le mois précédent est devenu
        complet, l'historique d'entraînement a changé) ;
      - ou le cache de cet horizon n'existe pas.
    Sinon le cache est servi (page rapide).

    Retourne {
        "generated_at", "mois_reference", "dernier_mois_complet",
        "horizon", "moyenne_temps_generation", "produits": [...]
    }
    """

    mois = mois_courant_reference(mois_reference)
    cle_mois = str(mois)

    cache = _lire_cache(periods)
    if cache and cache.get("mois_reference") == cle_mois and not cache.get("recalcul"):
        return cache

    return generer_previsions_produits(periods=periods, mois_reference=mois)


def generer_previsions_produits(periods: int = HORIZON_DEFAUT,
                                mois_reference=None) -> dict:
    """Régénère toutes les prévisions produit (parallélisé) et persiste."""

    mois = mois_courant_reference(mois_reference)
    produits = charger_ventes_mensuelles_produits(mois)

    dates = pd.date_range(mois.to_timestamp(), periods=periods, freq="MS")

    debut = time.time()

    def traiter(pid, info):
        stats = qualifier_serie(info["serie"])
        if not stats["disponible"]:
            return {
                "id": pid,
                "nom": info["nom"],
                "categorie": info["categorie"],
                "qualite": "insuffisante",
                "motif": stats["motif"],
                "historique": stats,
                "forecast": None,
            }
        try:
            previsions = prevoir_serie(info["serie"], dates)
            prem = previsions[0]["prediction"]
            dern = previsions[-1]["prediction"]
            tendance = (dern - prem) / prem * 100 if prem else 0.0
            return {
                "id": pid,
                "nom": info["nom"],
                "categorie": info["categorie"],
                "qualite": "disponible",
                "historique": stats,
                "forecast": previsions,
                "tendance_pct": round(tendance, 1),
            }
        except Exception as e:
            return {
                "id": pid,
                "nom": info["nom"],
                "categorie": info["categorie"],
                "qualite": "insuffisante",
                "motif": f"entrainement_echoue: {type(e).__name__}",
                "historique": stats,
                "forecast": None,
            }

    with ThreadPoolExecutor(max_workers=WORKERS) as executor:
        resultats = list(executor.map(
            lambda item: traiter(item[0], item[1]), produits.items()
        ))

    resultats.sort(key=lambda p: (p["qualite"] != "disponible", -(
        p["forecast"][0]["prediction"] if p.get("forecast") else 0
    )))

    duree = round(time.time() - debut, 1)

    donnees = {
        "generated_at": pd.Timestamp.now().isoformat(timespec="seconds"),
        "mois_reference": str(mois),
        "dernier_mois_complet": None,
        "horizon": periods,
        "moyenne_temps_generation_s": duree,
        "produits": resultats,
    }

    # Dernier mois complet présent dans les données (base d'entraînement)
    mois_hist = set()
    for info in produits.values():
        serie = info["serie"]
        if not serie.empty:
            mois_hist.add(str(serie["ds"].dt.to_period("M").max()))
    if mois_hist:
        donnees["dernier_mois_complet"] = max(mois_hist)

    _ecrire_cache(donnees, periods)
    return donnees