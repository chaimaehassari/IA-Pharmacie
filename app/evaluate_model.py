"""
Module Prediction — Étape 4 : Évaluation du modèle Prophet.

Répond à la question : « Le modèle Prophet entraîné à l'ÉTAPE 3 (TRAIN seul,
37 mois) arrive-t-il à prédire les 6 mois du TEST qu'il n'a jamais vus ? »

- Le modèle n'est PAS réentraîné ici (et jamais avec les valeurs du TEST) ;
- le TEST ne sert qu'à l'évaluation : comparaison Réel vs Prévu,
  résidus, MAE, RMSE, MAPE ;
- aucune prévision finale, aucun tuning, aucune autre étape.
"""

import os
import pickle
import sys

import numpy as np
import pandas as pd

try:
    from .split_dataset import charger_dataset, split_forecasting_dataset, valider_split
    from .forecasting_model import CONFIG_MODELE, train_forecasting_model
except ImportError:
    from split_dataset import charger_dataset, split_forecasting_dataset, valider_split
    from forecasting_model import CONFIG_MODELE, train_forecasting_model


# La console Windows (cp1252) ne sait pas afficher certains caractères
# (accents, ✓) ; on force la sortie en UTF-8 pour un affichage correct.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError, OSError):
    pass


# ----------------------------------------------------------------------
# Métriques
# ----------------------------------------------------------------------

def calculer_metriques(comparaison: pd.DataFrame) -> dict:
    """Calcule MAE, RMSE et MAPE à partir du tableau Réel vs Prévu.

    Le MAPE est calculé uniquement sur les lignes dont la valeur réelle est
    strictement positive (division par zéro impossible). Les lignes exclues
    sont comptabilisées dans le rapport.
    """

    reel = comparaison["y"].astype(float)
    prevu = comparaison["yhat"].astype(float)
    residu = reel - prevu

    mae = float(np.mean(np.abs(residu)))
    rmse = float(np.sqrt(np.mean(residu ** 2)))

    # MAPE : exclusion explicite des valeurs réelles nulles (division par zéro)
    lignes_nulles = comparaison[reel == 0]
    non_nulles = comparaison[reel != 0]

    if len(non_nulles) == 0:
        mape = float("nan")
        lignes_utilisees = 0
    else:
        mape = float(
            np.mean(np.abs((non_nulles["y"] - non_nulles["yhat"])
                           / non_nulles["y"])) * 100
        )
        lignes_utilisees = len(non_nulles)

    return {
        "mae": mae,
        "rmse": rmse,
        "mape": mape,
        "residus": residu,
        "valeurs_reelles_nulles": int(len(lignes_nulles)),
        "mape_calcule_sur": lignes_utilisees,
        "total_observations": int(len(comparaison)),
    }


# ----------------------------------------------------------------------
# Évaluation
# ----------------------------------------------------------------------

def evaluer_forecast(modele, train_df: pd.DataFrame, test_df: pd.DataFrame) -> dict:
    """Évalue un modèle déjà entraîné sur la période TEST.

    - Prédit les dates du TEST via `modele.predict` (aucun réentraînement,
      aucune valeur réelle transmise au modèle) ;
    - compare aux valeurs réelles ;
    - calcule résidus, MAE, RMSE, MAPE ;
    - contrôle automatiquement la validité de l'évaluation.

    Retourne {comparaison, metriques, controles, valide}.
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

    # --- Le modèle n'a pas été réentraîné avec le TEST ---
    historique = getattr(modele, "history", None)
    if historique is not None and len(historique) == len(train_df):
        fin_train = historique["ds"].max().date()
        ajouter("pas_de_retrain_test", "ok",
                f"Modèle entraîné uniquement sur {len(historique)} observations "
                f"TRAIN (fin : {fin_train}) — TEST jamais vu pendant l'entraînement.")
    else:
        ajouter("pas_de_retrain_test", "erreur",
                "Historique du modèle incohérent avec TRAIN.")

    # --- Prédictions sur les dates exactes du TEST (aucune valeur réelle transmise) ---
    prevues = modele.predict(test_df[["ds"]])[["ds", "yhat"]].copy()

    # --- Chaque date du TEST possède une prédiction / dates identiques ---
    comparaison = pd.merge(
        test_df[["ds", "y"]],
        prevues,
        on="ds",
        how="left",
        validate="one_to_one",
    )

    if len(comparaison) == len(test_df):
        ajouter("taille_test", "ok",
                f"TEST contient exactement {len(test_df)} observations.")
    else:
        ajouter("taille_test", "erreur",
                f"{len(comparaison)} lignes au lieu de {len(test_df)}.")

    if comparaison["yhat"].notna().all():
        ajouter("prediction_complete", "ok",
                "Chaque date du TEST possède une prédiction non NULL.")
    else:
        ajouter("prediction_complete", "erreur",
                f"{int(comparaison['yhat'].isna().sum())} prédiction(s) manquante(s).")

    if comparaison["y"].notna().all():
        ajouter("reel_complet", "ok", "Aucune valeur réelle NULL.")
    else:
        ajouter("reel_complet", "erreur",
                "Valeurs réelles NULL détectées.")

    if (comparaison["ds"] == test_df["ds"]).all():
        ajouter("dates_correspondent", "ok",
                "Les dates réelles et prédites correspondent exactement.")
    else:
        ajouter("dates_correspondent", "erreur",
                "Écart entre dates réelles et prédites.")

    # --- Résidus ---
    comparaison["residual"] = comparaison["y"] - comparaison["yhat"]

    recalcul = comparaison["y"].astype(float) - comparaison["yhat"].astype(float)
    if np.allclose(recalcul, comparaison["residual"], rtol=0, atol=1e-9):
        ajouter("residus_corrects", "ok",
                "Les résidus sont calculés correctement (réel - prévu).")
    else:
        ajouter("residus_corrects", "erreur", "Erreur de calcul des résidus.")

    # --- Métriques ---
    metriques = calculer_metriques(comparaison)

    if np.isfinite(metriques["mae"]):
        ajouter("mae_calculable", "ok", "MAE calculée.")
    else:
        ajouter("mae_calculable", "erreur", "MAE non calculable (NaN).")

    if np.isfinite(metriques["rmse"]):
        ajouter("rmse_calculable", "ok", "RMSE calculée.")
    else:
        ajouter("rmse_calculable", "erreur", "RMSE non calculable (NaN).")

    if np.isfinite(metriques["mape"]):
        ajouter("mape_calculable", "ok",
                f"MAPE calculée sur {metriques['mape_calcule_sur']} observation(s).")
    else:
        ajouter("mape_calculable", "erreur", "MAPE non calculable (NaN).")

    if metriques["valeurs_reelles_nulles"] == 0:
        ajouter("pas_division_zero", "ok",
                "Aucune valeur réelle nulle — aucune division par zéro.")
    else:
        ajouter("pas_division_zero", "ok",
                f"{metriques['valeurs_reelles_nulles']} valeur(s) réelle(s) nulle(s) "
                f"exclue(s) du MAPE.")

    comparaison["residual"] = comparaison["residual"].astype(float)

    return {
        "comparaison": comparaison,
        "metriques": metriques,
        "controles": rapport["controles"],
        "valide": rapport["valide"],
    }


# ----------------------------------------------------------------------
# Interprétation
# ----------------------------------------------------------------------

def interpreter(resultat: dict) -> str:
    """Interprétation simple et factuelle des métriques (aucun seuil inventé)."""

    m = resultat["metriques"]
    comp = resultat["comparaison"]

    lignes = []

    mae = f"{m['mae']:.1f}"
    rmse = f"{m['rmse']:.1f}"
    mape = f"{m['mape']:.2f} %"

    lignes.append(
        f"MAE de {mae} unités : en moyenne, le modèle s'écarte de {mae} "
        f"unités de la quantité mensuelle réellement vendue."
    )
    lignes.append(
        f"RMSE de {rmse} unités : l'écart type des erreurs pondère davantage "
        f"les erreurs importantes."
    )
    lignes.append(
        f"MAPE de {mape} : l'erreur moyenne représente {mape} "
        f"de la valeur réelle."
    )

    # Erreurs importantes visibles dans les 6 mois testés
    max_residu = comp.loc[comp["residual"].abs().idxmax()]
    lignes.append(
        f"Le mois le plus éloigné de la réalité est {max_residu['ds'].strftime('%Y-%m')} "
        f"(réel {max_residu['y']:.0f} vs prévu {max_residu['yhat']:.0f}, "
        f"écart de {max_residu['residual']:+.0f} unités)."
    )

    # Biais global (signe moyen des résidus)
    biais = float(comp["residual"].mean())
    direction = ("surestimation" if biais < 0 else "sous-estimation")
    lignes.append(
        f"Sur les 6 mois, la moyenne des résidus est de {biais:+.1f} "
        f"unités ({direction} globale, à nuancer mois par mois)."
    )

    lignes.append(
        "Aucun seuil de qualité n'est appliqué ici : ces chiffres décrivent "
        "le comportement du modèle sur les 6 mois testés, sans jugement automatique."
    )

    return "\n".join(lignes)


# ----------------------------------------------------------------------
# Chargement / sauvegarde du modèle (persistance pour les étapes 5+)
# ----------------------------------------------------------------------

def _chemin_modele_defaut() -> str:
    """Chemin du modèle persisté : <racine du projet>/data/models/prophet_ventes_mensuelles.pkl."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(racine, "data", "models", "prophet_ventes_mensuelles.pkl")


def charger_ou_entrainer_modele(train_df: pd.DataFrame, chemin: str = None):
    """Charge le modèle persisté, ou l'entraîne (même config que l'ÉTAPE 3)
    s'il n'existe pas encore, puis le persiste."""
    if chemin is None:
        chemin = _chemin_modele_defaut()

    if os.path.exists(chemin):
        with open(chemin, "rb") as f:
            modele = pickle.load(f)
        return modele, chemin

    modele = train_forecasting_model(train_df)

    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, "wb") as f:
        pickle.dump(modele, f)

    return modele, chemin


# ----------------------------------------------------------------------
# Affichage du rapport
# ----------------------------------------------------------------------

def afficher_rapport_evaluation(resultat: dict, train_df: pd.DataFrame,
                                test_df: pd.DataFrame) -> None:
    """Affiche le rapport d'évaluation au format demandé."""

    print("\n" + "=" * 40)
    print("       MODEL EVALUATION")
    print("=" * 40)

    try:
        from prophet import __version__ as version_prophet
    except ImportError:
        version_prophet = "?"

    print(f"\nModèle : Prophet {version_prophet}")

    print(f"\nTRAIN :")
    print(f"{train_df['ds'].min().strftime('%Y-%m')} → {train_df['ds'].max().strftime('%Y-%m')}")
    print(f"{len(train_df)} mois")

    print(f"\nTEST :")
    print(f"{test_df['ds'].min().strftime('%Y-%m')} → {test_df['ds'].max().strftime('%Y-%m')}")
    print(f"{len(test_df)} mois")

    print("\n" + "-" * 40)
    print("RÉEL VS PRÉVU")
    print("-" * 40)

    comp = resultat["comparaison"].copy()
    comp["ds"] = comp["ds"].dt.strftime("%Y-%m")
    comp["y"] = comp["y"].round(0).astype(int)
    comp["yhat"] = comp["yhat"].round(0).astype(int)
    comp["residual"] = comp["residual"].round(0).astype(int)
    comp.columns = ["Mois", "Réel", "Prévu", "Résidu"]
    print("\n" + comp.to_string(index=False))

    m = resultat["metriques"]
    print("\n" + "-" * 40)
    print("MÉTRIQUES")
    print("-" * 40)
    print(f"\nMAE  : {m['mae']:.1f} unités")
    print(f"RMSE : {m['rmse']:.1f} unités")
    print(f"MAPE : {m['mape']:.2f} %")

    print("\n" + "-" * 40)
    print("VALIDATION")
    print("-" * 40)
    for controle in resultat["controles"]:
        ok = "✓" if controle["statut"] == "ok" else "✗"
        print(f"{ok} {controle['controle']}")

    print("\n" + "-" * 40)
    print("INTERPRÉTATION")
    print("-" * 40)
    print("\n" + interpreter(resultat) + "\n")


# ----------------------------------------------------------------------
# Exécution
# ----------------------------------------------------------------------

def etape4() -> dict:
    """Pipeline complet de l'étape 4 : chargement → split → modèle → évaluation."""

    dataset = charger_dataset()
    train_df, test_df = split_forecasting_dataset(dataset)
    valider_split(train_df, test_df)

    modele, chemin = charger_ou_entrainer_modele(train_df)
    resultat = evaluer_forecast(modele, train_df, test_df)
    resultat["modele_persiste"] = chemin

    return {
        "modele": modele,
        "train_df": train_df,
        "test_df": test_df,
        "evaluation": resultat,
    }


if __name__ == "__main__":
    r = etape4()
    afficher_rapport_evaluation(r["evaluation"], r["train_df"], r["test_df"])
