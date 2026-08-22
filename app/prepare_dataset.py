"""
Module Prediction — Étape 1 : Data Preparation & Validation.

Transforme les données transactionnelles de la table PostgreSQL `ventes`
en un dataset mensuel de forecasting propre :

    PostgreSQL → Extraction → Transformation → Validation → Dataset Forecasting

Le dataset produit a exactement deux colonnes :
    - ds : premier jour du mois
    - y  : quantité totale vendue pendant le mois

Les périodes incomplètes (ex. août 2026, données arrêtées au 07/08/2026)
sont exclues automatiquement du dataset.
"""

import os
import sys
from datetime import date, timedelta

import pandas as pd

try:
    from .database import execute_select_complet
except ImportError:
    from database import execute_select_complet


# La console Windows (cp1252) ne sait pas afficher certains caractères
# (accents typographiques) ; on force la sortie en UTF-8.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError, OSError):
    pass


# ----------------------------------------------------------------------
# 1. Extraction
# ----------------------------------------------------------------------

def extraire_ventes() -> pd.DataFrame:
    """Extraction : lignes de ventes brutes depuis PostgreSQL.

    Ne récupère que les colonnes nécessaires au forecasting mensuel des
    quantités : `date_vente` et `quantite`.
    """
    # Requête interne analytique : TOUTES les lignes de ventes brutes
    # (execute_select_complet, sans le plafond conversationnel de 200
    # lignes — indispensable pour un entraînement sur l'historique complet)
    rows = execute_select_complet("SELECT date_vente, quantite FROM ventes;")
    return pd.DataFrame([dict(r) for r in rows])


# ----------------------------------------------------------------------
# 2. Transformation
# ----------------------------------------------------------------------

def agreger_mensuel(df: pd.DataFrame) -> pd.DataFrame:
    """Transformation : agrège les ventes par mois.

    Entrée : DataFrame avec les colonnes `date_vente` et `quantite`.
    Sortie : DataFrame avec exactement deux colonnes :
        - `ds` : premier jour du mois (datetime)
        - `y`  : quantité totale vendue pendant le mois
    """
    data = df.copy()
    data["date_vente"] = pd.to_datetime(data["date_vente"], errors="coerce")
    data["mois"] = data["date_vente"].dt.to_period("M")

    mensuel = (
        data.groupby("mois", as_index=False)["quantite"]
        .sum()
        .rename(columns={"quantite": "y"})
    )
    mensuel["ds"] = mensuel["mois"].dt.to_timestamp()
    mensuel["y"] = mensuel["y"].astype("int64")

    return mensuel[["ds", "y"]].sort_values("ds").reset_index(drop=True)


# ----------------------------------------------------------------------
# 3. Validation
# ----------------------------------------------------------------------

def _dernier_jour_du_mois(mois: pd.Period) -> date:
    """Dernier jour du mois d'une période (ex. 2026-08 → 31/08/2026)."""
    return mois.to_timestamp() + pd.offsets.MonthEnd(0)


def valider_dataset(df: pd.DataFrame, ventes: pd.DataFrame) -> dict:
    """Valide le dataset mensuel et détecte les anomalies.

    Contrôles effectués :
        - dates invalides (lignes de vente non convertibles en date) ;
        - valeurs NULL / négatives (quantités) ;
        - mois manquants dans la période couverte ;
        - doublons sur la période `ds` ;
        - période couverte (min / max) ;
        - mois incomplets (mois de la dernière vente quand la dernière
          vente est antérieure au dernier jour du mois).

    Retourne un rapport : liste de contrôles avec statut
    "ok" | "alerte" | "erreur", plus un drapeau global `valide`
    (vrai si aucun contrôle en erreur).
    """

    rapport = {"controles": [], "valide": True}

    def ajouter(nom: str, statut: str, detail):
        rapport["controles"].append({
            "controle": nom,
            "statut": statut,
            "detail": detail,
        })
        if statut == "erreur":
            rapport["valide"] = False

    # --- Dates invalides (au niveau des lignes de ventes) ---
    nb_dates_invalides = int(ventes["date_vente"].isna().sum())
    if nb_dates_invalides == 0:
        ajouter("dates_valides", "ok", "Toutes les dates de vente sont valides.")
    else:
        ajouter("dates_valides", "erreur",
                f"{nb_dates_invalides} ligne(s) avec une date invalide (exclues).")

    # --- Quantités NULL ou négatives (au niveau des lignes de ventes) ---
    nulles = int(ventes["quantite"].isna().sum())
    negatives = int((ventes["quantite"] < 0).sum())
    if nulles == 0 and negatives == 0:
        ajouter("quantites_valides", "ok",
                "Aucune quantité NULL ni négative.")
    else:
        ajouter("quantites_valides", "erreur",
                f"{nulles} quantité(s) NULL, {negatives} quantité(s) négative(s).")

    # --- Doublons sur la période ds ---
    doublons = int(df.duplicated(subset=["ds"]).sum())
    if doublons == 0:
        ajouter("doublons", "ok", "Aucun doublon sur la période `ds`.")
    else:
        ajouter("doublons", "erreur", f"{doublons} doublon(s) de période.")

    # --- Mois manquants dans la période couverte ---
    debut, fin = df["ds"].min(), df["ds"].max()
    toutes_les_periodes = pd.period_range(debut, fin, freq="M")
    manquants = [
        str(p) for p in toutes_les_periodes
        if p not in set(df["ds"].dt.to_period("M"))
    ]
    if not manquants:
        ajouter("mois_manquants", "ok",
                f"Aucun mois manquant entre {debut.date()} et {fin.date()}.")
    else:
        ajouter("mois_manquants", "alerte",
                f"{len(manquants)} mois manquant(s) : {', '.join(manquants)}.")

    # --- Période couverte ---
    ajouter("periode_couverte", "ok", {
        "debut": debut.date().isoformat(),
        "fin": fin.date().isoformat(),
        "nb_mois": int(len(df)),
    })

    # --- Mois incomplets (ex. août 2026) ---
    derniere_vente = pd.Timestamp(ventes["date_vente"].max())
    mois_derniere_vente = derniere_vente.to_period("M")
    incomplets = []
    if derniere_vente < _dernier_jour_du_mois(mois_derniere_vente):
        incomplets.append(str(mois_derniere_vente))

    if incomplets:
        ajouter("mois_incomplets", "alerte",
                f"Période(s) incomplète(s) exclue(s) : {', '.join(incomplets)} "
                f"(dernière vente le {derniere_vente.date()}, "
                f"mois se terminant le {_dernier_jour_du_mois(mois_derniere_vente).date()}).")
    else:
        ajouter("mois_incomplets", "ok", "Aucun mois incomplet.")

    rapport["mois_incomplets_exclus"] = incomplets
    return rapport


def exclure_mois_incomplets(df: pd.DataFrame, rapport: dict) -> pd.DataFrame:
    """Retire du dataset les mois incomplets signalés dans le rapport."""
    exclus = rapport.get("mois_incomplets_exclus", [])
    if not exclus:
        return df.copy()
    return df[~df["ds"].dt.to_period("M").astype(str).isin(exclus)] \
        .reset_index(drop=True)


# ----------------------------------------------------------------------
# 4. Pipeline complet
# ----------------------------------------------------------------------

def preparer_dataset_mensuel(chemin_csv: str = None) -> dict:
    """Pipeline Étape 1 complet : extraction → transformation → validation.

    Retourne :
        {
            "etape": "1",
            "valide": bool,
            "rapport": { "controles": [...], ... },
            "mois_exclus": [...],
            "dataset": DataFrame(ds, y),
            "csv": chemin du fichier écrit (ou None)
        }

    Si `chemin_csv` est fourni, le dataset final est enregistré au format
    CSV (colonnes `ds`, `y`).
    """

    ventes = extraire_ventes()
    detail_extraction = {"lignes_brutes": int(len(ventes))}

    # Nettoyage défensif : lignes avec date invalide ou quantité invalide.
    ventes["date_vente"] = pd.to_datetime(ventes["date_vente"], errors="coerce")
    avant = len(ventes)
    ventes = ventes.dropna(subset=["date_vente"])
    ventes = ventes[ventes["quantite"] >= 0]
    lignes_exclues = avant - len(ventes)

    mensuel = agreger_mensuel(ventes)
    rapport = valider_dataset(mensuel, ventes)
    dataset = exclure_mois_incomplets(mensuel, rapport)

    detail_extraction["lignes_exclues_invalides"] = lignes_exclues
    detail_extraction["lignes_valides"] = int(len(ventes))
    rapport["extraction"] = detail_extraction
    rapport["transformation"] = {
        "mois_agreges": int(len(mensuel)),
        "dimension_dataset_final": list(dataset.shape),
    }

    csv_ecrit = None
    if chemin_csv:
        os.makedirs(os.path.dirname(chemin_csv) or ".", exist_ok=True)
        dataset.to_csv(chemin_csv, index=False)
        csv_ecrit = chemin_csv

    return {
        "etape": "1",
        "valide": rapport["valide"],
        "rapport": rapport,
        "mois_exclus": rapport["mois_incomplets_exclus"],
        "dataset": dataset,
        "csv": csv_ecrit,
    }


# ----------------------------------------------------------------------
# Démonstration en ligne de commande
# ----------------------------------------------------------------------

def _chemin_defaut() -> str:
    """Chemin par défaut du CSV : <racine du projet>/data/ventes_mensuelles.csv."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(racine, "data", "ventes_mensuelles.csv")


if __name__ == "__main__":
    resultat = preparer_dataset_mensuel(chemin_csv=_chemin_defaut())

    print("\n=== Étape 1 — Data Preparation & Validation ===")
    for controle in resultat["rapport"]["controles"]:
        statut = controle["statut"].upper().ljust(7)
        detail = controle["detail"]
        if isinstance(detail, (dict, list)):
            detail = str(detail)
        print(f"[{statut}] {controle['controle']} : {detail}")

    print(f"\nExtraction : {resultat['rapport']['extraction']}")
    print(f"Transformation : {resultat['rapport']['transformation']}")
    print(f"Mois exclus (incomplets) : {resultat['mois_exclus'] or 'aucun'}")
    print(f"Dataset valide : {resultat['valide']}")

    dataset = resultat["dataset"]
    print(f"\nDataset final ({len(dataset)} mois) :")
    print(dataset.to_string(index=False))

    if resultat["csv"]:
        print(f"\nCSV enregistré : {resultat['csv']}")