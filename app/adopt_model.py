"""
Module Prediction — Adoption et validation du modèle officiel.

Adopte la configuration validée expérimentalement :

    changepoint_prior_scale = 0.5
    (yearly_seasonality=True, weekly_seasonality=False, daily_seasonality=False,
     changepoint_range=0.8, toutes les autres valeurs par défaut)

Étapes :
    1. backup du modèle actuel (prior_scale=0.05) — jamais supprimé ;
    2. entraînement du nouveau modèle officiel sur TRAIN uniquement ;
    3. remplacement du modèle persisté (après vérification) ;
    4. validation finale : rechargement, configuration, historique, TEST,
       métriques cohérentes avec l'expérience.

L'ÉTAPE 5 (prévisions futures) n'est pas commencée.
"""

import os
import pickle
import shutil
import sys

import pandas as pd
from prophet import Prophet

try:
    from .split_dataset import charger_dataset, split_forecasting_dataset, valider_split
    from .forecasting_model import CONFIG_MODELE
    from .evaluate_model import (
        _chemin_modele_defaut,
        evaluer_forecast,
    )
except ImportError:
    from split_dataset import charger_dataset, split_forecasting_dataset, valider_split
    from forecasting_model import CONFIG_MODELE
    from evaluate_model import (
        _chemin_modele_defaut,
        evaluer_forecast,
    )


# La console Windows (cp1252) ne sait pas afficher certains caractères
# (accents, ✓) ; on force la sortie en UTF-8 pour un affichage correct.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError, OSError):
    pass


PRIOR_SCALE_ANCIEN = 0.05
PRIOR_SCALE_OFFICIEL = 0.5

# Métriques de référence issues de l'expérience contrôlée
METRIQUES_EXPERIENCE = {"mae": 226.1, "rmse": 290.6, "mape": 4.73}
TOLERANCE_POURCENT = 5.0  # écart toléré avec l'expérience (variabilité Stan)


# ----------------------------------------------------------------------
# 1. Backup de l'ancien modèle
# ----------------------------------------------------------------------

def chemin_backup() -> str:
    """Chemin du backup : data/models/prophet_ventes_mensuelles_backup_prior_0.05.pkl."""
    chemin = _chemin_modele_defaut()
    return chemin.replace(".pkl", f"_backup_prior_{PRIOR_SCALE_ANCIEN}.pkl")


def sauvegarder_backup() -> str:
    """Copie le modèle actuel (0.05) vers le backup, puis vérifie qu'il
    se charge correctement. Lève une erreur si la vérification échoue."""

    chemin_modele = _chemin_modele_defaut()
    chemin_sauvegarde = chemin_backup()

    if not os.path.exists(chemin_modele):
        raise FileNotFoundError(f"Modèle actuel introuvable : {chemin_modele}")

    shutil.copy2(chemin_modele, chemin_sauvegarde)

    with open(chemin_sauvegarde, "rb") as f:
        modele_backup = pickle.load(f)

    if not hasattr(modele_backup, "predict"):
        raise ValueError("Le backup ne contient pas un modèle Prophet valide.")

    return chemin_sauvegarde


# ----------------------------------------------------------------------
# 2. Entraînement du modèle officiel
# ----------------------------------------------------------------------

def entrainer_modele_officiel(train_df: pd.DataFrame) -> Prophet:
    """Entraîne le modèle officiel (prior_scale=0.5) sur TRAIN uniquement."""

    config = dict(CONFIG_MODELE)
    config["changepoint_prior_scale"] = PRIOR_SCALE_OFFICIEL

    modele = Prophet(**config)

    data = train_df[["ds", "y"]].copy()
    data["ds"] = pd.to_datetime(data["ds"])
    modele.fit(data.sort_values("ds"))

    return modele


# ----------------------------------------------------------------------
# 3. Remplacement du modèle persisté
# ----------------------------------------------------------------------

def remplacer_modele_persiste(modele: Prophet) -> str:
    """Écrit le nouveau modèle officiel à l'emplacement standard
    data/models/prophet_ventes_mensuelles.pkl (le backup reste disponible)."""

    chemin = _chemin_modele_defaut()
    with open(chemin, "wb") as f:
        pickle.dump(modele, f)
    return chemin


# ----------------------------------------------------------------------
# 4. Validation finale
# ----------------------------------------------------------------------

def valider_modele_officiel(train_df: pd.DataFrame, test_df: pd.DataFrame) -> dict:
    """Recharge le modèle officiel depuis le fichier persisté et valide :
    configuration, historique TRAIN, TEST non utilisé, métriques."""

    rapport = {"controles": [], "valide": True}

    def ajouter(nom: str, statut: str, detail):
        rapport["controles"].append({
            "controle": nom,
            "statut": statut,
            "detail": detail,
        })
        if statut == "erreur":
            rapport["valide"] = False

    with open(_chemin_modele_defaut(), "rb") as f:
        modele = pickle.load(f)

    # --- Configuration ---
    if getattr(modele, "changepoint_prior_scale", None) == PRIOR_SCALE_OFFICIEL:
        ajouter("configuration_0.5", "ok",
                "changepoint_prior_scale = 0.5 sur le modèle chargé.")
    else:
        ajouter("configuration_0.5", "erreur",
                f"changepoint_prior_scale = "
                f"{getattr(modele, 'changepoint_prior_scale', None)} (attendu : 0.5).")

    # --- Historique = exactement TRAIN ---
    historique = getattr(modele, "history", None)
    if historique is not None and len(historique) == len(train_df):
        ajouter("train_37_observations", "ok",
                f"Historique : {len(historique)} observations TRAIN.")
    else:
        ajouter("train_37_observations", "erreur",
                f"Historique : {len(historique) if historique is not None else '?'} "
                f"observations (attendu : {len(train_df)}).")

    derniere_date = historique["ds"].max().date()
    if derniere_date.isoformat() == train_df["ds"].max().date().isoformat():
        ajouter("derniere_date_train", "ok",
                f"Dernière date d'entraînement : {derniere_date} (2026-01-01).")
    else:
        ajouter("derniere_date_train", "erreur",
                f"Dernière date d'entraînement : {derniere_date}.")

    # --- TEST non utilisé ---
    if derniere_date < test_df["ds"].min().date():
        ajouter("test_non_utilise", "ok",
                "Aucune donnée TEST dans l'historique d'entraînement.")
    else:
        ajouter("test_non_utilise", "erreur",
                "Des dates TEST sont présentes dans l'historique !")

    # --- Évaluation sur le même TEST ---
    eval_officiel = evaluer_forecast(modele, train_df, test_df)

    for controle in eval_officiel["controles"]:
        if controle["statut"] == "erreur":
            rapport["valide"] = False
        rapport["controles"].append(controle)

    # --- Cohérence avec l'expérience ---
    m = eval_officiel["metriques"]
    for nom, attendue in METRIQUES_EXPERIENCE.items():
        valeur = m[nom]
        if nom == "mape":
            ecart = abs(valeur - attendue) / attendue * 100
        else:
            ecart = abs(valeur - attendue) / attendue * 100
        if ecart <= TOLERANCE_POURCENT:
            ajouter(f"{nom}_verifie", "ok",
                    f"{nom} = {valeur:.1f} (attendu ≈ {attendue}, écart {ecart:.1f} %).")
        else:
            ajouter(f"{nom}_verifie", "erreur",
                    f"{nom} = {valeur:.1f} (attendu ≈ {attendue}, écart {ecart:.1f} % "
                    f"— supérieur à la tolérance de {TOLERANCE_POURCENT:.0f} %).")

    rapport["metriques"] = {
        "mae": m["mae"],
        "rmse": m["rmse"],
        "mape": m["mape"],
    }
    rapport["comparaison"] = eval_officiel["comparaison"]

    return rapport


# ----------------------------------------------------------------------
# 5. Rapport
# ----------------------------------------------------------------------

def afficher_rapport(rapport: dict, train_df: pd.DataFrame, test_df: pd.DataFrame) -> None:
    """Affiche le rapport « MODÈLE OFFICIEL »."""

    try:
        from prophet import __version__ as version_prophet
    except ImportError:
        version_prophet = "?"

    print("\n" + "=" * 40)
    print("       MODÈLE OFFICIEL")
    print("=" * 40)

    print(f"\nModèle : Prophet {version_prophet}")

    print("\nConfiguration :")
    print("Yearly seasonality : ON")
    print("Weekly seasonality : OFF")
    print("Daily seasonality : OFF")
    print("Changepoint range : 0.8")
    print(f"Changepoint prior scale : {PRIOR_SCALE_OFFICIEL}")

    print("\nTRAIN :")
    print(f"{train_df['ds'].min().strftime('%Y-%m')} → {train_df['ds'].max().strftime('%Y-%m')}")
    print(f"{len(train_df)} observations")

    print("\nTEST :")
    print(f"{test_df['ds'].min().strftime('%Y-%m')} → {test_df['ds'].max().strftime('%Y-%m')}")
    print(f"{len(test_df)} observations")

    print("\nValidation :")
    for controle in rapport["controles"]:
        ok = "✓" if controle["statut"] == "ok" else "✗"
        print(f"{ok} {controle['controle']}")

    m = rapport["metriques"]
    print(f"\nMAE  : {m['mae']:.1f}")
    print(f"RMSE : {m['rmse']:.1f}")
    print(f"MAPE : {m['mape']:.2f} %")

    if rapport["valide"]:
        print("\nStatus : MODÈLE OFFICIEL VALIDÉ ✓")
    else:
        print("\nStatus : MODÈLE OFFICIEL — ERREURS ✗")


# ----------------------------------------------------------------------
# Exécution
# ----------------------------------------------------------------------

def adopter_modele_officiel() -> dict:
    """Pipeline complet : backup → entraînement → remplacement → validation."""

    dataset = charger_dataset()
    train_df, test_df = split_forecasting_dataset(dataset)
    valider_split(train_df, test_df)

    # 1. Backup de l'ancien modèle (0.05)
    chemin_backup = sauvegarder_backup()

    # 2. Entraînement du nouveau modèle officiel (0.5) — TRAIN uniquement
    modele = entrainer_modele_officiel(train_df)

    # 3. Remplacement du modèle persisté (le backup reste disponible)
    chemin_modele = remplacer_modele_persiste(modele)

    # 4. Validation finale (rechargement depuis le fichier persisté)
    rapport = valider_modele_officiel(train_df, test_df)

    return {
        "chemin_backup": chemin_backup,
        "chemin_modele": chemin_modele,
        "rapport": rapport,
    }


if __name__ == "__main__":
    resultat = adopter_modele_officiel()

    print(f"\nBackup de l'ancien modèle : {resultat['chemin_backup']}")
    print(f"Modèle officiel persisté : {resultat['chemin_modele']}")

    dataset_ = charger_dataset()
    train_, test_ = split_forecasting_dataset(dataset_)
    afficher_rapport(resultat["rapport"], train_, test_)

    m = resultat["rapport"]["metriques"]
    print("\n" + "-" * 40)
    print("RÉCAPITULATIF FINAL")
    print("-" * 40)
    print("\nANCIEN MODÈLE :")
    print(f"{PRIOR_SCALE_ANCIEN} → sauvegardé en backup")
    print(f"  {resultat['chemin_backup']}")
    print("\nMODÈLE OFFICIEL :")
    print(f"{PRIOR_SCALE_OFFICIEL} → actif")
    print(f"  {resultat['chemin_modele']}")
    print(f"\nMAE  : {m['mae']:.1f}")
    print(f"RMSE : {m['rmse']:.1f}")
    print(f"MAPE : {m['mape']:.2f} %")