"""
Analyse saisonnière — Assistant IA Pharmacie.

Calcule, à partir des ventes mensuelles réelles (PostgreSQL, lecture
seule), la saisonnalité de l'activité et des produits :
  - répartition des ventes par saison (hiver, printemps, été, automne) ;
  - saison la plus active ;
  - produits en hausse marquée pendant chaque saison.

Les mois incomplets (mois courant) sont exclus pour ne pas biaiser les
moyennes. Aucun seuil n'est codé en dur : la saisonnalité est présentée
comme une moyenne mensuelle par saison, et la "hausse marquée" est un
ratio calculé par rapport à la moyenne générale du produit.
"""

import sys

import pandas as pd

try:
    from .database import execute_select_complet
except ImportError:
    from database import execute_select_complet


try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError, OSError):
    pass


SEAISONS = {
    "hiver": (12, 1, 2),
    "printemps": (3, 4, 5),
    "ete": (6, 7, 8),
    "automne": (9, 10, 11),
}

LIBELLES_SAISONS = {
    "hiver": "Hiver (déc-fév)",
    "printemps": "Printemps (mars-mai)",
    "ete": "Été (juin-août)",
    "automne": "Automne (sept-nov)",
}

EMOJIS_SAISONS = {
    "hiver": "❄️",
    "printemps": "🌸",
    "ete": "☀️",
    "automne": "🍂",
}

MOIS_PAR_SAISON = {
    "hiver": ["décembre", "janvier", "février"],
    "printemps": ["mars", "avril", "mai"],
    "ete": ["juin", "juillet", "août"],
    "automne": ["septembre", "octobre", "novembre"],
}


def saison_courante(date_ref=None) -> dict:
    """Saison du mois d'une date (le mois courant par défaut).

    Retourne {"cle", "libelle", "emoji", "mois": [noms des mois]}.
    """

    date = pd.Timestamp(date_ref) if date_ref is not None else pd.Timestamp.now()
    cle = _saison(date.to_period("M"))
    return {
        "cle": cle,
        "libelle": LIBELLES_SAISONS[cle],
        "nom": LIBELLES_SAISONS[cle].split(" (")[0],
        "emoji": EMOJIS_SAISONS[cle],
        "mois": MOIS_PAR_SAISON[cle],
    }


def mois_courant_reference(mois_reference=None) -> pd.Period:
    if mois_reference is None:
        return pd.Timestamp.now().to_period("M")
    if isinstance(mois_reference, pd.Period):
        return mois_reference
    return pd.Timestamp(mois_reference).to_period("M")


def charger_ventes_mensuelles(mois_reference=None) -> pd.DataFrame:
    """Série mensuelle globale (mois complets uniquement).

    Source identique à celle du forecast global (cohérence des
    valeurs affichées).
    """

    mois = mois_courant_reference(mois_reference)
    # Requête interne analytique : série mensuelle complète
    # (execute_select_complet, sans le plafond conversationnel de 200 lignes)
    lignes = execute_select_complet(
        "SELECT TO_CHAR(DATE_TRUNC('month', date_vente), 'YYYY-MM-01') AS ds, "
        "       SUM(quantite) AS y "
        "FROM ventes WHERE date_vente < %s "
        "GROUP BY 1 ORDER BY ds",
        (mois.to_timestamp(),),
    )
    df = pd.DataFrame(lignes)
    if df.empty:
        return df
    df["ds"] = pd.to_datetime(df["ds"])
    df["y"] = df["y"].astype(float)
    return df


def _saison(periode: pd.Period) -> str:
    mois = periode.month
    for nom, (a, b, c) in SEAISONS.items():
        if mois in (a, b, c):
            return nom
    return "hiver"


def analyser_saisons(df: pd.DataFrame) -> dict:
    """Statistiques par saison sur les mois complets disponibles."""

    if df is None or df.empty:
        return {"disponible": False, "saisons": {}, "saison_la_plus_active": None}

    resultat = {"disponible": True, "saisons": {}}

    for nom in SEAISONS:
        masque = df["ds"].dt.to_period("M").map(_saison) == nom
        sous = df[masque]
        total = float(sous["y"].sum())
        nb_mois = int(len(sous))
        resultat["saisons"][nom] = {
            "libelle": LIBELLES_SAISONS[nom],
            "total": total,
            "nb_mois_complets": nb_mois,
            "moyenne_mensuelle": round(total / nb_mois, 1) if nb_mois else 0.0,
            "part_pct": round(total / float(df["y"].sum()) * 100, 1),
        }

    plus_active = max(resultat["saisons"], key=lambda s: resultat["saisons"][s]["moyenne_mensuelle"])
    resultat["saison_la_plus_active"] = {
        "cle": plus_active,
        **resultat["saisons"][plus_active],
    }
    return resultat


def charger_moyennes_produit_par_saison(mois_reference=None) -> dict:
    """Moyenne mensuelle de chaque produit par saison (mois complets).

    Retourne {produit_id: {"nom": ..., "categorie": ...,
                           "saisons": {saison: {"moyenne": x, "nb_mois": n}},
                           "moyenne_globale": x}}
    """

    mois = mois_courant_reference(mois_reference)
    # Requête interne analytique : un groupe par produit × mois (~2000
    # lignes) — execute_select_complet, sans le plafond conversationnel
    # de 200 lignes qui tronquait l'analyse à 5 produits.
    lignes = execute_select_complet(
        "SELECT p.id, p.nom, p.categorie, "
        "       TO_CHAR(DATE_TRUNC('month', v.date_vente), 'YYYY-MM-01') AS ds, "
        "       SUM(v.quantite) AS y "
        "FROM ventes v JOIN produits p ON p.id = v.produit_id "
        "WHERE v.date_vente < %s "
        "GROUP BY p.id, p.nom, p.categorie, 4 "
        "ORDER BY p.id",
        (mois.to_timestamp(),),
    )

    produits = {}
    for ligne in lignes:
        pid = int(ligne["id"])
        if pid not in produits:
            produits[pid] = {
                "id": pid,
                "nom": ligne["nom"],
                "categorie": ligne["categorie"],
                "saisons": {s: {"total": 0.0, "nb_mois": 0} for s in SEAISONS},
                "total": 0.0,
                "nb_mois": 0,
            }
        periode = pd.Timestamp(ligne["ds"]).to_period("M")
        saison = _saison(periode)
        valeur = float(ligne["y"])
        produits[pid]["saisons"][saison]["total"] += valeur
        produits[pid]["saisons"][saison]["nb_mois"] += 1
        produits[pid]["total"] += valeur
        produits[pid]["nb_mois"] += 1

    for pid in produits:
        p = produits[pid]
        p["moyenne_globale"] = round(p["total"] / p["nb_mois"], 1) if p["nb_mois"] else 0.0
        for saison in SEAISONS:
            d = p["saisons"][saison]
            d["moyenne"] = round(d["total"] / d["nb_mois"], 1) if d["nb_mois"] else 0.0

    return produits


def produits_hausse_saisonniere(produits: dict, seuil_ratio: float = 1.15) -> dict:
    """Produits dont la demande est nettement supérieure à la moyenne.

    Pour chaque saison, on retient les produits avec un ratio
    (moyenne de la saison / moyenne générale) >= `seuil_ratio`,
    triés par ratio décroissant. Le seuil (15 %) est un paramètre
    documenté, modifiable sans toucher au code de la page.
    """

    resultat = {}
    for saison in SEAISONS:
        candidats = []
        for pid, p in produits.items():
            d = p["saisons"][saison]
            if d["nb_mois"] == 0 or p["moyenne_globale"] <= 0:
                continue
            ratio = d["moyenne"] / p["moyenne_globale"]
            if ratio >= seuil_ratio:
                candidats.append({
                    "id": pid,
                    "nom": p["nom"],
                    "categorie": p["categorie"],
                    "moyenne_saison": d["moyenne"],
                    "moyenne_globale": p["moyenne_globale"],
                    "ratio": round(ratio, 2),
                })
        candidats.sort(key=lambda c: c["ratio"], reverse=True)
        resultat[saison] = candidats
    return resultat


def categories_en_hausse_saison(saison: str, produits: dict,
                                seuil_ratio: float = 1.15) -> list:
    """Catégories réellement plus demandées pendant une saison donnée.

    Pour chaque catégorie présente dans les données : ratio = moyenne
    des ratios (moyenne saison / moyenne globale) de ses produits avec
    une moyenne globale > 0. Seules les catégories avec un ratio moyen
    >= `seuil_ratio` sont retenues, triées par ratio décroissant.
    Si une catégorie n'existe pas dans la base, elle n'apparaît pas.
    """

    par_categorie = {}
    for pid, p in produits.items():
        d = p["saisons"].get(saison)
        if not d or d["nb_mois"] == 0 or p["moyenne_globale"] <= 0:
            continue
        ratio = d["moyenne"] / p["moyenne_globale"]
        par_categorie.setdefault(p["categorie"], []).append({
            "nom": p["nom"],
            "ratio": ratio,
        })

    resultat = []
    for categorie, declinaisons in par_categorie.items():
        ratio_moyen = sum(x["ratio"] for x in declinaisons) / len(declinaisons)
        if ratio_moyen >= seuil_ratio:
            declinaisons.sort(key=lambda x: x["ratio"], reverse=True)
            resultat.append({
                "categorie": categorie,
                "ratio": round(ratio_moyen, 2),
                "nb_produits": len(declinaisons),
                "produits": [d["nom"] for d in declinaisons[:3]],
            })

    resultat.sort(key=lambda c: c["ratio"], reverse=True)
    return resultat


def analyser(mois_reference=None) -> dict:
    """Assemble l'analyse saisonnière complète (module principal)."""

    df = charger_ventes_mensuelles(mois_reference)
    saisons = analyser_saisons(df)
    produits = charger_moyennes_produit_par_saison(mois_reference)
    hausses = produits_hausse_saisonniere(produits)

    return {
        "disponible": saisons["disponible"],
        "saisons": saisons["saisons"],
        "saison_la_plus_active": saisons["saison_la_plus_active"],
        "produits": produits,
        "produits_en_hausse": hausses,
        "nb_mois_complets": int(len(df)),
        "seuil_ratio_hausse": 1.15,
    }