"""
Module Prediction — Étape 2 : Train / Test Split.

Sépare le dataset mensuel de forecasting en deux parties chronologiques :

    TRAIN : tout sauf les 6 derniers mois   (2023-01 → 2026-01, 37 mois)
    TEST  : les 6 derniers mois             (2026-02 → 2026-07, 6 mois)

Il s'agit d'une série temporelle : le split est donc CHRONOLOGIQUE,
jamais aléatoire (pas de shuffle). Les données TEST restent invisibles
pour l'entraînement futur du modèle.
"""

import os
import sys

import pandas as pd

try:
    from .prepare_dataset import _chemin_defaut
except ImportError:
    from prepare_dataset import _chemin_defaut


# La console Windows (cp1252) ne sait pas afficher certains caractères
# (accents, ✓, →) ; on force la sortie en UTF-8 pour un affichage correct.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError, OSError):
    pass


# ----------------------------------------------------------------------
# Chargement du dataset
# ----------------------------------------------------------------------

def charger_dataset(chemin_csv: str = None) -> pd.DataFrame:
    """Charge le dataset mensuel de forecasting (colonnes `ds`, `y`).

    Chemin par défaut : data/ventes_mensuelles.csv (racine du projet).
    Aucune donnée n'est modifiée, le fichier reste inchangé.
    """
    if chemin_csv is None:
        chemin_csv = _chemin_defaut()

    if not os.path.exists(chemin_csv):
        raise FileNotFoundError(
            f"Dataset introuvable : {chemin_csv} (exécute d'abord l'étape 1)."
        )

    df = pd.read_csv(chemin_csv)
    df["ds"] = pd.to_datetime(df["ds"])

    return df


# ----------------------------------------------------------------------
# Split chronologique
# ----------------------------------------------------------------------

def split_forecasting_dataset(df: pd.DataFrame, taille_test: int = 6):
    """Sépare une série temporelle mensuelle en TRAIN / TEST chronologiques.

    - Les `taille_test` dernières observations (les plus récentes) forment le TEST.
    - Toutes les observations précédentes forment le TRAIN.
    - L'ordre chronologique est conservé.
    - Aucune donnée originale n'est modifiée (copies renvoyées).

    Retourne : (train_df, test_df)
    """
    data = df.copy()
    data["ds"] = pd.to_datetime(data["ds"])
    data = data.sort_values("ds").reset_index(drop=True)

    taille_test = int(taille_test)
    if taille_test <= 0 or taille_test >= len(data):
        raise ValueError(
            f"taille_test doit être strictement compris entre 0 et "
            f"{len(data)} (reçu : {taille_test})."
        )

    limite = len(data) - taille_test

    train_df = data.iloc[:limite].copy().reset_index(drop=True)
    test_df = data.iloc[limite:].copy().reset_index(drop=True)

    return train_df, test_df


# ----------------------------------------------------------------------
# Validation du split
# ----------------------------------------------------------------------

def valider_split(train_df: pd.DataFrame,
                  test_df: pd.DataFrame,
                  taille_test_attendu: int = 6,
                  fin_train_attendue: str = "2026-01-01",
                  debut_test_attendu: str = "2026-02-01",
                  fin_test_attendue: str = "2026-07-01") -> dict:
    """Valide automatiquement le split chronologique.

    Contrôles effectués :
        - ordre chronologique strict dans TRAIN et TEST ;
        - aucun chevauchement entre TRAIN et TEST ;
        - contiguïté : le TEST commence juste après la fin du TRAIN ;
        - dimensions : nombre d'observations TRAIN et TEST ;
        - bornes attendues des périodes (dernier mois TRAIN, premier et
          dernier mois TEST).

    Retourne un rapport avec le statut de chaque contrôle et un drapeau
    global `valide`.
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

    train_ds = train_df["ds"].dt.to_period("M")
    test_ds = test_df["ds"].dt.to_period("M")

    # --- Ordre chronologique strict ---
    train_ordre = train_df["ds"].is_monotonic_increasing and \
        train_df["ds"].duplicated().sum() == 0
    test_ordre = test_df["ds"].is_monotonic_increasing and \
        test_df["ds"].duplicated().sum() == 0

    if train_ordre and test_ordre:
        ajouter("ordre_chronologique", "ok",
                "TRAIN et TEST sont triés par date croissante, sans doublon.")
    else:
        ajouter("ordre_chronologique", "erreur",
                "Dates non chronologiques ou doublons dans TRAIN/TEST.")

    # --- Chevauchement ---
    communs = set(train_ds.astype(str)) & set(test_ds.astype(str))
    if communs:
        ajouter("aucun_chevauchement", "erreur",
                f"Dates communes TRAIN/TEST : {sorted(communs)}.")
    elif len(train_df) > 0 and len(test_df) > 0 and train_df["ds"].max() < test_df["ds"].min():
        ajouter("aucun_chevauchement", "ok",
                "Aucune période commune entre TRAIN et TEST.")
    else:
        ajouter("aucun_chevauchement", "erreur",
                "TRAIN et TEST se chevauchent ou sont mal ordonnés.")

    # --- Contiguïté : le TEST commence au mois suivant la fin du TRAIN ---
    if len(train_df) > 0 and len(test_df) > 0:
        mois_suivant_train = (train_ds.iloc[-1] + 1).to_timestamp()
        if test_df["ds"].iloc[0] == mois_suivant_train:
            ajouter("contiguite", "ok",
                    "Le TEST commence au mois suivant la fin du TRAIN.")
        else:
            ajouter("contiguite", "erreur",
                    f"Écart entre TRAIN et TEST : le TEST commence le "
                    f"{test_df['ds'].iloc[0].date()} au lieu du "
                    f"{mois_suivant_train.date()}.")

    # --- Dimensions ---
    nb_train = int(len(train_df))
    nb_test = int(len(test_df))
    total = nb_train + nb_test
    if len(train_df) > 0:
        fin_train = train_df["ds"].iloc[-1].date().isoformat()
        if fin_train == fin_train_attendue:
            ajouter("borne_fin_train", "ok",
                    f"Dernier mois TRAIN : {fin_train} (attendu : {fin_train_attendue}).")
        else:
            ajouter("borne_fin_train", "erreur",
                    f"Dernier mois TRAIN : {fin_train} (attendu : {fin_train_attendue}).")
    else:
        ajouter("borne_fin_train", "erreur", "TRAIN est vide.")

    if len(test_df) > 0:
        debut_test = test_df["ds"].iloc[0].date().isoformat()
        fin_test = test_df["ds"].iloc[-1].date().isoformat()

        if debut_test == debut_test_attendu:
            ajouter("borne_debut_test", "ok",
                    f"Premier mois TEST : {debut_test} (attendu : {debut_test_attendu}).")
        else:
            ajouter("borne_debut_test", "erreur",
                    f"Premier mois TEST : {debut_test} (attendu : {debut_test_attendu}).")

        if fin_test == fin_test_attendue:
            ajouter("borne_fin_test", "ok",
                    f"Dernier mois TEST : {fin_test} (attendu : {fin_test_attendue}).")
        else:
            ajouter("borne_fin_test", "erreur",
                    f"Dernier mois TEST : {fin_test} (attendu : {fin_test_attendue}).")
    else:
        ajouter("borne_debut_test", "erreur", "TEST est vide.")

    # --- Nombre d'observations (total) ---
    if nb_test == taille_test_attendu:
        ajouter("taille_test", "ok",
                f"TEST contient exactement {taille_test_attendu} mois.")
    else:
        ajouter("taille_test", "erreur",
                f"TEST contient {nb_test} mois au lieu de {taille_test_attendu}.")

    expected_train = total - taille_test_attendu
    if nb_train == expected_train:
        ajouter("taille_train", "ok",
                f"TRAIN contient exactement {expected_train} mois.")
    else:
        ajouter("taille_train", "erreur",
                f"TRAIN contient {nb_train} mois au lieu de {expected_train}.")

    ajouter("total_observations", "ok", f"Dataset total : {total} mois.")

    rapport["total_mois"] = total
    rapport["train"] = {
        "periode": f"{train_df['ds'].iloc[0].strftime('%Y-%m')} → "
                   f"{train_df['ds'].iloc[-1].strftime('%Y-%m')}",
        "observations": nb_train,
    }
    rapport["test"] = {
        "periode": f"{test_df['ds'].iloc[0].strftime('%Y-%m')} → "
                   f"{test_df['ds'].iloc[-1].strftime('%Y-%m')}",
        "observations": nb_test,
    }

    return rapport


# ----------------------------------------------------------------------
# Affichage du rapport
# ----------------------------------------------------------------------

def afficher_rapport(rapport: dict, train_df: pd.DataFrame, test_df: pd.DataFrame) -> None:
    """Affiche le rapport de validation du split (format dédié à l'étape 2)."""

    print("\n" + "=" * 40)
    print("       FORECASTING TRAIN / TEST")
    print("=" * 40)

    print(f"\nDataset total : {rapport['total_mois']} mois\n")

    print("TRAIN")
    print("------")
    print(f"Période : {rapport['train']['periode']}")
    print(f"Observations : {rapport['train']['observations']}")

    print("\nTEST")
    print("----")
    print(f"Période : {rapport['test']['periode']}")
    print(f"Observations : {rapport['test']['observations']}")

    print("\nValidation :")
    for controle in rapport["controles"]:
        ok = "✓" if controle["statut"] == "ok" else "✗"
        print(f"{ok} {controle['controle']}")

    if rapport["valide"]:
        print("\nStatus : SPLIT VALIDÉ ✓")
    else:
        print("\nStatus : SPLIT INVALIDE ✗")

    print("\nPremières lignes TRAIN :")
    print(train_df.head(3).to_string(index=False))
    print("\nDernières lignes TRAIN :")
    print(train_df.tail(3).to_string(index=False))
    print("\nLignes TEST :")
    print(test_df.to_string(index=False))


# ----------------------------------------------------------------------
# Exécution
# ----------------------------------------------------------------------

if __name__ == "__main__":
    dataset = charger_dataset()
    train, test = split_forecasting_dataset(dataset)
    rapport_split = valider_split(train, test)
    afficher_rapport(rapport_split, train, test)