"""
Module Prediction — Expérience contrôlée : changepoint_prior_scale = 0.5.

Compare UNE SEULE modification par rapport au modèle de référence
(changepoint_prior_scale = 0.05, la valeur par défaut de Prophet) :

    Nouveau : Prophet(yearly_seasonality=True, weekly_seasonality=False,
                      daily_seasonality=False, changepoint_range=0.8,
                      changepoint_prior_scale=0.5)

Tous les autres paramètres restent exactement identiques à l'ÉTAPE 3/4.
Les deux modèles sont entraînés UNIQUEMENT sur TRAIN (37 mois) et évalués
sur le même TEST (6 mois). Le modèle de référence persisté n'est pas remplacé.
"""

import pickle
import sys

import numpy as np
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
# (accents) ; on force la sortie en UTF-8 pour un affichage correct.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError, OSError):
    pass


PRIOR_SCALE_REFERENCE = 0.05
PRIOR_SCALE_NOUVEAU = 0.5


# ----------------------------------------------------------------------
# Entraînement du modèle expérimental (une seule modification)
# ----------------------------------------------------------------------

def entrainer_modele_experimental(train_df: pd.DataFrame,
                                  changepoint_prior_scale: float) -> Prophet:
    """Entraîne un modèle Prophet avec la même configuration que la
    référence, à l'exception de `changepoint_prior_scale`. TRAIN uniquement."""

    config = dict(CONFIG_MODELE)
    config["changepoint_prior_scale"] = changepoint_prior_scale

    modele = Prophet(**config)

    data = train_df[["ds", "y"]].copy()
    data["ds"] = pd.to_datetime(data["ds"])
    modele.fit(data.sort_values("ds"))

    return modele


# ----------------------------------------------------------------------
# Expérience
# ----------------------------------------------------------------------

def realiser_experience() -> dict:
    """Charge le split, évalue le modèle de référence (persisté) et le
    nouveau modèle (changepoint_prior_scale=0.5) sur le même TEST."""

    # 1. Dataset et split identiques aux étapes précédentes
    dataset = charger_dataset()
    train_df, test_df = split_forecasting_dataset(dataset)
    valider_split(train_df, test_df)

    # 2. Modèle de référence : modèle persisté de l'étape 4 (prior_scale=0.05)
    with open(_chemin_modele_defaut(), "rb") as f:
        modele_reference = pickle.load(f)

    # 3. Nouveau modèle : UNE modification (changepoint_prior_scale=0.5)
    modele_nouveau = entrainer_modele_experimental(train_df, PRIOR_SCALE_NOUVEAU)

    # 4. Évaluation des deux modèles sur le même TEST
    eval_reference = evaluer_forecast(modele_reference, train_df, test_df)
    eval_nouveau = evaluer_forecast(modele_nouveau, train_df, test_df)

    return {
        "train_df": train_df,
        "test_df": test_df,
        "eval_reference": eval_reference,
        "eval_nouveau": eval_nouveau,
        "prior_reference": getattr(modele_reference, "changepoint_prior_scale", None),
        "prior_nouveau": getattr(modele_nouveau, "changepoint_prior_scale", None),
        "hist_nouveau": len(getattr(modele_nouveau, "history", [])),
    }


# ----------------------------------------------------------------------
# Rapport de comparaison
# ----------------------------------------------------------------------

def afficher_comparaison(resultat: dict) -> None:
    """Affiche la comparaison obligatoire : ancien vs nouveau modèle."""

    m_ref = resultat["eval_reference"]["metriques"]
    m_nouv = resultat["eval_nouveau"]["metriques"]

    def variation(nouveau, ancien):
        return (nouveau - ancien) / ancien * 100

    print("\n" + "=" * 40)
    print("      COMPARAISON DES MODÈLES")
    print("=" * 40)

    print("\nANCIEN MODÈLE")
    print("---------------")
    print(f"changepoint_prior_scale = {resultat['prior_reference']}")
    print(f"MAE  = {m_ref['mae']:.1f}")
    print(f"RMSE = {m_ref['rmse']:.1f}")
    print(f"MAPE = {m_ref['mape']:.2f} %")

    print("\nNOUVEAU MODÈLE")
    print("---------------")
    print(f"changepoint_prior_scale = {resultat['prior_nouveau']}")
    print(f"MAE  = {m_nouv['mae']:.1f}")
    print(f"RMSE = {m_nouv['rmse']:.1f}")
    print(f"MAPE = {m_nouv['mape']:.2f} %")

    print("\n" + "-" * 40)
    print("VARIATIONS")
    print("-" * 40)
    print(f"Variation MAE  : {variation(m_nouv['mae'], m_ref['mae']):+.2f} %")
    print(f"Variation RMSE : {variation(m_nouv['rmse'], m_ref['rmse']):+.2f} %")
    print(f"Variation MAPE : {variation(m_nouv['mape'], m_ref['mape']):+.2f} %")
    print("(variation négative = erreur réduite = amélioration)")

    print("\n" + "-" * 40)
    print("RÉEL vs PRÉVU — ANCIEN vs NOUVEAU")
    print("-" * 40)

    comp = resultat["eval_reference"]["comparaison"].copy()
    comp_nouv = resultat["eval_nouveau"]["comparaison"].copy()

    tableau = pd.DataFrame({
        "Mois": comp["ds"].dt.strftime("%Y-%m"),
        "Réel": comp["y"].round(0).astype(int),
        "Ancien Prévu": comp["yhat"].round(0).astype(int),
        "Nouveau Prévu": comp_nouv["yhat"].round(0).astype(int),
        "Ancien Résidu": comp["residual"].round(0).astype(int),
        "Nouveau Résidu": comp_nouv["residual"].round(0).astype(int),
    })
    print("\n" + tableau.to_string(index=False))

    # --- Surestimation systématique : réduction du biais ? ---
    biais_ref = float(comp["residual"].mean())
    biais_nouv = float(comp_nouv["residual"].mean())

    print("\n" + "-" * 40)
    print("SUREESTIMATION SYSTÉMATIQUE")
    print("-" * 40)
    print(f"Résidu moyen (ancien)  : {biais_ref:+.1f} "
          f"({'surestimation' if biais_ref < 0 else 'sous-estimation'})")
    print(f"Résidu moyen (nouveau) : {biais_nouv:+.1f} "
          f"({'surestimation' if biais_nouv < 0 else 'sous-estimation'})")
    print(f"Écart de biais : {biais_nouv - biais_ref:+.1f} "
          f"({'biais réduit' if abs(biais_nouv) < abs(biais_ref) else 'biais non réduit'})")

    # --- Conclusion ---
    amelioration_mae = m_nouv["mae"] < m_ref["mae"]
    amelioration_rmse = m_nouv["rmse"] < m_ref["rmse"]
    amelioration_mape = m_nouv["mape"] < m_ref["mape"]

    print("\n" + "-" * 40)
    print("CONCLUSION")
    print("-" * 40)
    print(f"MAE  : {'meilleur' if amelioration_mae else 'moins bon'} "
          f"({m_ref['mae']:.1f} → {m_nouv['mae']:.1f})")
    print(f"RMSE : {'meilleur' if amelioration_rmse else 'moins bon'} "
          f"({m_ref['rmse']:.1f} → {m_nouv['rmse']:.1f})")
    print(f"MAPE : {'meilleur' if amelioration_mape else 'moins bon'} "
          f"({m_ref['mape']:.2f} % → {m_nouv['mape']:.2f} %)")

    if amelioration_mae and amelioration_rmse and amelioration_mape:
        print("\nVerdict : AMÉLIORATION — le nouveau modèle "
              "(changepoint_prior_scale=0.5) est meilleur sur les 3 métriques.")
    elif amelioration_mae or amelioration_rmse or amelioration_mape:
        print("\nVerdict : AMÉLIORATION PARTIELLE — résultats mitigés selon la métrique.")
    else:
        print("\nVerdict : PAS D'AMÉLIORATION — le modèle de référence reste le meilleur.")


# ----------------------------------------------------------------------
# Exécution
# ----------------------------------------------------------------------

if __name__ == "__main__":
    resultat_exp = realiser_experience()

    print("\nCONTRÔLES DE L'EXPÉRIENCE")
    print("-" * 40)
    print(f"Modèle de référence chargé (changepoint_prior_scale = "
          f"{resultat_exp['prior_reference']})")
    print(f"Nouveau modèle appliqué (changepoint_prior_scale = "
          f"{resultat_exp['prior_nouveau']})")
    print(f"Entraînement du nouveau modèle : {resultat_exp['hist_nouveau']} "
          f"observations TRAIN (TEST non utilisé)")
    for controle in resultat_exp["eval_reference"]["controles"]:
        ok = "✓" if controle["statut"] == "ok" else "✗"
        print(f"{ok} référence : {controle['controle']}")
    for controle in resultat_exp["eval_nouveau"]["controles"]:
        ok = "✓" if controle["statut"] == "ok" else "✗"
        print(f"{ok} nouveau : {controle['controle']}")

    afficher_comparaison(resultat_exp)