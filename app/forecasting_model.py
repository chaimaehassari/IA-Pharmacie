"""
Module Prediction — Étape 3 : Choix et entraînement du modèle de forecasting.

Premier modèle : Prophet, entraîné UNIQUEMENT sur le dataset TRAIN
(37 mois, 2023-01 → 2026-01). Les données TEST restent invisibles pour
l'entraînement et ne servent ici qu'à un contrôle technique du forecast.

Cette étape ne fait NI évaluation, NI prévisions finales, NI comparaison
Réel vs Prévu (étapes 4 et 5).
"""

import sys

import pandas as pd
from prophet import Prophet

try:
    from .split_dataset import charger_dataset, split_forecasting_dataset, valider_split
except ImportError:
    from split_dataset import charger_dataset, split_forecasting_dataset, valider_split


# La console Windows (cp1252) ne sait pas afficher certains caractères
# (accents, ✓) ; on force la sortie en UTF-8 pour un affichage correct.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError, OSError):
    pass


# ----------------------------------------------------------------------
# Configuration du modèle
# ----------------------------------------------------------------------

# Configuration initiale simple et justifiable :
# - saisonnalité annuelle activée  -> tendance saisonnière annuelle attendue
#   dans les ventes mensuelles d'une pharmacie ;
# - saisonnalité hebdomadaire désactivée -> données mensuelles, aucun intérêt ;
# - saisonnalité quotidienne désactivée -> données mensuelles, aucun intérêt.
CONFIG_MODELE = {
    "yearly_seasonality": True,
    "weekly_seasonality": False,
    "daily_seasonality": False,
}

HORIZON_TEST_MOIS = 6  # durée de la période TEST (contrôle technique uniquement)


# ----------------------------------------------------------------------
# Entraînement
# ----------------------------------------------------------------------

def train_forecasting_model(train_df: pd.DataFrame) -> Prophet:
    """Entraîne un modèle Prophet sur le dataset TRAIN uniquement.

    Vérifications avant l'entraînement :
        1. présences des colonnes `ds` et `y` ;
        2. dates valides (convertibles, sans NaT) ;
        3. valeurs `y` numériques.

    Configuration : saisonnalité annuelle ON, hebdomadaire OFF,
    quotidienne OFF. Aucun autre paramètre complexe.

    Retourne le modèle entraîné.
    """

    if not {"ds", "y"}.issubset(train_df.columns):
        raise ValueError(
            "TRAIN doit contenir les colonnes `ds` et `y` "
            f"(reçu : {list(train_df.columns)})."
        )

    data = train_df[["ds", "y"]].copy()
    data["ds"] = pd.to_datetime(data["ds"], errors="coerce")

    if data["ds"].isna().any():
        raise ValueError("Dates invalides détectées dans TRAIN (NaT).")

    if not pd.api.types.is_numeric_dtype(data["y"]):
        raise ValueError("La colonne `y` doit être numérique.")

    if data["y"].isna().any():
        raise ValueError("Valeurs `y` manquantes (NaN) dans TRAIN.")

    modele = Prophet(**CONFIG_MODELE)
    modele.fit(data.sort_values("ds"))

    return modele


# ----------------------------------------------------------------------
# Contrôle technique du forecast (aucune évaluation)
# ----------------------------------------------------------------------

def verifier_forecast_technique(modele: Prophet, train_df: pd.DataFrame) -> dict:
    """Vérifie que le modèle entraîné produit un forecast correct.

    Génère uniquement le forecast sur la période correspondant au TEST
    (6 mois après la fin du TRAIN) pour un contrôle technique :
    présence de `yhat`, dates correctes, absence de NaN.

    Aucune métrique d'évaluation n'est calculée ici.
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

    # --- Le modèle n'a été entraîné que sur TRAIN ---
    historique = getattr(modele, "history", None)
    if historique is not None and len(historique) == len(train_df):
        debut = historique["ds"].min().date()
        fin = historique["ds"].max().date()
        ajouter("entrainement_uniquement_train", "ok",
                f"Modèle entraîné sur {len(historique)} observations "
                f"({debut} → {fin}), TEST invisible.")
    else:
        ajouter("entrainement_uniquement_train", "erreur",
                "Impossible de vérifier l'historique d'entraînement.")

    # --- Génération du forecast technique ---
    futur = modele.make_future_dataframe(
        periods=HORIZON_TEST_MOIS, freq="MS"
    )
    forecast = modele.predict(futur)

    # --- Dates du forecast ---
    nb_lignes = len(forecast)
    attendues = len(train_df) + HORIZON_TEST_MOIS
    if nb_lignes == attendues:
        ajouter("dates_forecast", "ok",
                f"{nb_lignes} dates générées "
                f"({len(train_df)} TRAIN + {HORIZON_TEST_MOIS} de contrôle).")
    else:
        ajouter("dates_forecast", "erreur",
                f"{nb_lignes} lignes au lieu de {attendues}.")

    # --- Présence de yhat ---
    if "yhat" in forecast.columns and forecast["yhat"].notna().any():
        ajouter("yhat_present", "ok", "Colonne `yhat` présente et non vide.")
    else:
        ajouter("yhat_present", "erreur", "Colonne `yhat` absente ou vide.")

    # --- Absence de NaN inattendus ---
    colonnes_cles = ["yhat", "yhat_lower", "yhat_upper", "trend"]
    na_par_colonne = {
        col: int(forecast[col].isna().sum()) for col in colonnes_cles
    }
    if sum(na_par_colonne.values()) == 0:
        ajouter("nan_absents", "ok",
                "Aucune valeur NaN dans yhat, yhat_lower, yhat_upper, trend.")
    else:
        ajouter("nan_absents", "erreur",
                f"Valeurs NaN détectées : {na_par_colonne}.")

    # --- Fin du forecast : dates attendues (fin TRAIN + 6 mois) ---
    fin_train = train_df["ds"].max()
    mois_attendus = pd.date_range(
        fin_train + pd.offsets.MonthBegin(1),
        periods=HORIZON_TEST_MOIS,
        freq="MS",
    )
    dernieres = forecast.tail(HORIZON_TEST_MOIS)
    if list(dernieres["ds"].dt.date) == [d.date() for d in mois_attendus]:
        ajouter("fin_forecast", "ok",
                f"Dernier mois du forecast : {dernieres['ds'].iloc[-1].date()}.")
    else:
        ajouter("fin_forecast", "erreur",
                "Les dernières dates du forecast ne correspondent pas "
                "aux 6 mois attendus après la fin du TRAIN.")

    rapport["forecast"] = dernieres[["ds", "yhat", "yhat_lower", "yhat_upper"]]
    return rapport


# ----------------------------------------------------------------------
# Affichage du rapport
# ----------------------------------------------------------------------

def afficher_rapport(rapport: dict, train_df: pd.DataFrame, modele: Prophet) -> None:
    """Affiche le rapport d'entraînement de l'étape 3."""

    print("\n" + "=" * 40)
    print("       FORECASTING MODEL")
    print("=" * 40)

    print("\nModèle : Prophet")
    print(f"Version : {prophet_version()}")
    print("\nTRAIN :")
    print(f"Période : {train_df['ds'].min().strftime('%Y-%m')} → "
          f"{train_df['ds'].max().strftime('%Y-%m')}")
    print(f"Observations : {len(train_df)}")

    print("\nConfiguration :")
    print(f"Yearly seasonality : {'ON' if CONFIG_MODELE['yearly_seasonality'] else 'OFF'}")
    print(f"Weekly seasonality : {'ON' if CONFIG_MODELE['weekly_seasonality'] else 'OFF'}")
    print(f"Daily seasonality : {'ON' if CONFIG_MODELE['daily_seasonality'] else 'OFF'}")

    print("\nValidation :")
    for controle in rapport["controles"]:
        ok = "✓" if controle["statut"] == "ok" else "✗"
        print(f"{ok} {controle['controle']}")

    if rapport["valide"]:
        print("\nStatus : MODEL TRAINED ✓")
    else:
        print("\nStatus : MODEL TRAINED — ERREURS ✗")

    print("\nForecast technique (6 derniers mois) :")
    print(rapport["forecast"].to_string(index=False))


def prophet_version() -> str:
    """Version de Prophet installée (repli si l'attribut est absent)."""
    try:
        from prophet import __version__ as v
        return v
    except ImportError:
        return "inconnue"


# ----------------------------------------------------------------------
# Exécution : pipeline complet de l'étape 3
# ----------------------------------------------------------------------

def etape3(chemin_csv: str = None) -> dict:
    """Enchaîne : chargement → split → entraînement → contrôle technique.

    Retourne un résumé {modele, rapport, train_df, test_df}.
    """

    dataset = charger_dataset(chemin_csv)
    train_df, test_df = split_forecasting_dataset(dataset)
    valider_split(train_df, test_df)

    modele = train_forecasting_model(train_df)
    rapport = verifier_forecast_technique(modele, train_df)

    return {
        "modele": modele,
        "rapport": rapport,
        "train_df": train_df,
        "test_df": test_df,
    }


if __name__ == "__main__":
    resultat = etape3()
    afficher_rapport(resultat["rapport"], resultat["train_df"], resultat["modele"])
