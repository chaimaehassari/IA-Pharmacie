"""
Gestion du stock et risque de rupture — Assistant IA Pharmacie.

Combine l'état réel du stock (PostgreSQL, lecture seule) avec la
demande prévue du mois courant (produit par produit) pour :
  - évaluer le risque de rupture (rouge / orange / vert) ;
  - estimer une quantité à réapprovisionner ;
  - afficher le délai de livraison réellement constaté des fournisseurs
    (dérivé des commandes : date_livraison_prevue - date_commande).

Règles de risque (documentées dans RAPPORT_CORRECTIONS_CHATBOT.md) :
  - stock <= seuil_alerte              -> "rupture" (urgent) ;
  - sinon stock < demande prévue mois  -> "faible" ;
  - sinon                              -> "suffisant".
La couverture du délai fournisseur n'est pas ajoutée tant que le délai
moyen reste inférieur à un mois (environ 6 jours en moyenne réelle) ;
au-delà de 30 jours, la demande de couverture est majorée.
"""

import math
import sys

from decimal import Decimal

try:
    from .database import execute_select_complet
except ImportError:
    from database import execute_select_complet


try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError, OSError):
    pass


SEUIL_DELAI_JOURS = 30  # au-delà, la demande de couverture est majorée
NIVEAUX = ("rupture", "faible", "suffisant", "indisponible")

LIBELLES_NIVEAU = {
    "rupture": "Risque de rupture",
    "faible": "Stock faible",
    "suffisant": "Stock suffisant",
    "indisponible": "Prévision indisponible",
}


def charger_stocks() -> dict:
    """État réel du stock et seuils, depuis la table produits."""

    lignes = execute_select_complet(
        "SELECT id, nom, categorie, prix_achat, quantite_stock, seuil_alerte, "
        "       fournisseur_id "
        "FROM produits ORDER BY id"
    )
    stocks = {}
    for r in lignes:
        stocks[int(r["id"])] = {
            "id": int(r["id"]),
            "nom": r["nom"],
            "categorie": r["categorie"],
            "stock": int(r["quantite_stock"] or 0),
            "seuil": int(r["seuil_alerte"] or 0),
            "prix_achat": float(r["prix_achat"] or 0.0),
            "fournisseur_id": r["fournisseur_id"],
        }
    return stocks


def charger_delais_fournisseurs() -> dict:
    """Délai moyen constaté par fournisseur (commandes non annulées).

    Fournisseurs sans commande terminée -> None (aucune donnée).
    """

    lignes = execute_select_complet(
        "SELECT fournisseur_id, AVG(date_livraison_prevue - date_commande) AS delai, "
        "       COUNT(*) AS n "
        "FROM commandes "
        "WHERE statut != 'annulee' AND date_livraison_prevue IS NOT NULL "
        "GROUP BY fournisseur_id"
    )
    delais = {}
    for r in lignes:
        valeur = float(r["delai"]) if r["delai"] is not None else None
        delais[r["fournisseur_id"]] = {
            "delai_moyen_jours": round(valeur, 1) if valeur is not None else None,
            "nb_commandes": int(r["n"]),
        }
    return delais


def _quantite(arrondie: float) -> int:
    return int(math.ceil(arrondie)) if arrondie > 0 else 0


def evaluer_produit(produit: dict, previsions: list, delai_fournisseur: dict) -> dict:
    """Évalue le risque et le besoin de réapprovisionnement d'un produit."""

    stock = produit["stock"]
    seuil = produit["seuil"]
    demande = previsions[0]["prediction"] if previsions else None

    niveau = None
    besoin = 0
    note = None

    if demande is None:
        if stock <= seuil:
            niveau, note = "rupture", "Stock sous le seuil d'alerte"
        else:
            niveau, note = "indisponible", "Prévision indisponible (données insuffisantes)"
    elif stock <= seuil:
        niveau = "rupture"
        note = f"Stock ({stock}) sous le seuil d'alerte ({seuil})"
    elif stock < demande:
        niveau = "faible"
        note = f"Demande prévue du mois ({demande:.0f} unités) supérieure au stock"
    else:
        niveau = "suffisant"
        note = f"Stock suffisant pour la demande prévue ({demande:.0f} unités)"

    besoin = _quantite(demande - stock) if demande is not None else 0

    delai = delai_fournisseur or {}
    if delai.get("delai_moyen_jours") and delai["delai_moyen_jours"] > SEUIL_DELAI_JOURS:
        if demande is not None:
            besoin = _quantite(demande * (1 + math.ceil(delai["delai_moyen_jours"] / SEUIL_DELAI_JOURS)) - stock)
            note = f"{note} (délai fournisseur {delai['delai_moyen_jours']:g} j pris en compte)"
    if demande is not None:
        note = f"{note} · demande max {previsions[-1]['prediction']:.0f}"

    return {
        "niveau": niveau,
        "libelle": LIBELLES_NIVEAU[niveau],
        "besoin_reappro": int(besoin),
        "note": note,
        "delai_fournisseur": delai,
    }


def analyser(previsions_produits: dict,
             mois_reference=None) -> dict:
    """Assemble l'état du stock complet (module principal).

    `previsions_produits` = sortie de product_forecasting
    (les prévisions par produit déjà calculées).
    """

    stocks = charger_stocks()
    delais = charger_delais_fournisseurs()
    by_id = {p["id"]: p for p in previsions_produits["produits"]}

    resultats = []
    for pid, produit in stocks.items():
        info = by_id.get(pid)
        previsions = info["forecast"] if info and info.get("forecast") else None
        fournisseur = produit["fournisseur_id"]
        delai = delais.get(fournisseur) if fournisseur else None
        evaluation = evaluer_produit(produit, previsions, delai)
        resultats.append({
            "id": pid,
            "nom": produit["nom"],
            "categorie": produit["categorie"],
            "stock": produit["stock"],
            "seuil": produit["seuil"],
            "prix_achat": produit["prix_achat"],
            "qualite": info["qualite"] if info else "insuffisante",
            "demande_prevue": round(previsions[0]["prediction"]) if previsions else None,
            **evaluation,
        })

    ordre = {"rupture": 0, "faible": 1, "indisponible": 2, "suffisant": 3}
    resultats.sort(key=lambda r: (ordre[r["niveau"]], r["nom"].lower()))

    compteurs = {niveau: sum(1 for r in resultats if r["niveau"] == niveau)
                 for niveau in NIVEAUX}
    budget = sum(r["besoin_reappro"] * r["prix_achat"] for r in resultats)

    return {
        "disponible": True,
        "produits": resultats,
        "resume": {
            "total": len(resultats),
            **compteurs,
            "budget_reappro_estime": round(budget, 2),
            "delai_moyen_global_jours": round(
                sum(d["delai_moyen_jours"] for d in delais.values()
                    if d["delai_moyen_jours"] is not None)
                / max(len([d for d in delais.values()
                           if d["delai_moyen_jours"] is not None]), 1),
                1,
            ) if delais else None,
        },
    }