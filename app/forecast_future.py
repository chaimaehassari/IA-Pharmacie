"""
Module Prediction — Étape 5 : Génération des prévisions futures.

Utilise la configuration officielle validée (changepoint_prior_scale = 0.5)
pour prévoir les 3 prochains mois de ventes mensuelles :
2026-08, 2026-09, 2026-10.

Pour prévoir des mois postérieurs à l'historique, le modèle est ré-entraîné
avec la configuration officielle sur l'historique complet disponible
(2023-01 → 2026-07, 43 mois, août 2026 exclu car incomplet). Le modèle
persisté officiel (évaluation) n'est pas modifié.

Ce ne sont que des prévisions / estimations avec intervalle d'incertitude,
pas des valeurs certaines.
"""

import sys

import pandas as pd
from prophet import Prophet

try:
    from .split_dataset import charger_dataset
    from .forecasting_model import CONFIG_MODELE
except ImportError:
    from split_dataset import charger_dataset
    from forecasting_model import CONFIG_MODELE


# La console Windows (cp1252) ne sait pas afficher certains caractères
# (accents, ✓) ; on force la sortie en UTF-8 pour un affichage correct.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError, OSError):
    pass


PRIOR_SCALE_OFFICIEL = 0.5
HORIZON_MOIS = 3
FREQ = "MS"


# ----------------------------------------------------------------------
# Configuration officielle
# ----------------------------------------------------------------------

def config_officielle() -> dict:
    """Configuration officielle du modèle (inchangée, validée à l'étape 4)."""
    config = dict(CONFIG_MODELE)
    config["changepoint_prior_scale"] = PRIOR_SCALE_OFFICIEL
    return config


# ----------------------------------------------------------------------
# Modèle pour les prévisions futures
# ----------------------------------------------------------------------

def entrainer_modele_historique_complet(dataset: pd.DataFrame) -> Prophet:
    """Ré-entraîne la configuration officielle sur l'historique complet
    (43 mois, 2023-01 → 2026-07). Aucun paramètre modifié, aucun tuning."""
    modele = Prophet(**config_officielle())
    data = dataset[["ds", "y"]].copy()
    data["ds"] = pd.to_datetime(data["ds"])
    modele.fit(data.sort_values("ds"))
    return modele


def dates_futures(dataset: pd.DataFrame, periods: int = HORIZON_MOIS) -> pd.Series:
    """Les `periods` premiers jours de mois strictement après la fin de
    l'historique (mensuel)."""
    dernier = dataset["ds"].max()
    return pd.date_range(dernier + pd.offsets.MonthBegin(1), periods=periods, freq=FREQ)


# ----------------------------------------------------------------------
# Prévisions
# ----------------------------------------------------------------------

def forecast_future(modele: Prophet, periods: int = HORIZON_MOIS,
                    ds: pd.Series = None) -> pd.DataFrame:
    """Génère les prévisions futures structurées.

    Retourne un DataFrame avec : `ds`, `yhat`, `yhat_lower`, `yhat_upper`
    (et la colonne de référence `mois` au format YYYY-MM).
    """
    if ds is None:
        raise ValueError("Les dates futures (`ds`) sont obligatoires.")

    previsions = modele.predict(pd.DataFrame({"ds": pd.to_datetime(ds)}))

    return pd.DataFrame({
        "ds": pd.to_datetime(previsions["ds"]),
        "mois": pd.to_datetime(previsions["ds"]).dt.strftime("%Y-%m"),
        "yhat": previsions["yhat"].astype(float),
        "yhat_lower": previsions["yhat_lower"].astype(float),
        "yhat_upper": previsions["yhat_upper"].astype(float),
    })


# ----------------------------------------------------------------------
# Validation
# ----------------------------------------------------------------------

def valider_forecast_future(previsions: pd.DataFrame, dataset: pd.DataFrame,
                            modele: Prophet) -> dict:
    """Contrôles automatiques des prévisions futures (9 vérifications)."""

    rapport = {"controles": [], "valide": True}

    def ajouter(nom: str, statut: str, detail):
        rapport["controles"].append({
            "controle": nom,
            "statut": statut,
            "detail": detail,
        })
        if statut == "erreur":
            rapport["valide"] = False

    # 1. Les 3 dates futures sont présentes
    if len(previsions) == HORIZON_MOIS:
        ajouter("dates_futures_presentes", "ok",
                f"{len(previsions)} dates futures générées.")
    else:
        ajouter("dates_futures_presentes", "erreur",
                f"{len(previsions)} dates au lieu de {HORIZON_MOIS}.")

    # 2. Dates mensuelles (premier jour du mois, pas à pas d'un mois)
    ds = pd.to_datetime(previsions["ds"])
    sont_debuts_mois = (ds == ds.dt.to_period("M").dt.to_timestamp()).all()
    ecarts_mois = ds.dt.to_period("M").astype("int64").diff().dropna()
    pas_mensuels = (ecarts_mois == 1).all()

    if sont_debuts_mois and pas_mensuels:
        ajouter("dates_mensuelles", "ok", "Dates mensuelles (1er du mois, pas de 1 mois).")
    else:
        ajouter("dates_mensuelles", "erreur", "Dates non mensuelles ou pas irrégulier.")

    # 3. Strictement postérieures au dernier mois historique complet
    dernier_historique = dataset["ds"].max()
    if ds.min() > dernier_historique:
        ajouter("posterieur_historique", "ok",
                f"Première prévision ({ds.min().date()}) strictement après le "
                f"dernier mois historique complet ({dernier_historique.date()}).")
    else:
        ajouter("posterieur_historique", "erreur",
                "Les dates de prévision chevauchent l'historique.")

    # 4-6. Aucune valeur NULL
    for col, nom in [("yhat", "yhat"), ("yhat_lower", "yhat_lower"),
                     ("yhat_upper", "yhat_upper")]:
        nuls = int(previsions[col].isna().sum())
        if nuls == 0:
            ajouter(f"{nom}_non_nul", "ok", f"Colonne {nom} sans valeur NULL.")
        else:
            ajouter(f"{nom}_non_nul", "erreur", f"{nuls} valeur(s) NULL dans {nom}.")

    # 7. yhat_lower <= yhat <= yhat_upper
    ordre = ((previsions["yhat_lower"] <= previsions["yhat"]) &
             (previsions["yhat"] <= previsions["yhat_upper"])).all()
    if ordre:
        ajouter("intervalle_coherent", "ok",
                "yhat_lower <= yhat <= yhat_upper sur tous les mois.")
    else:
        ajouter("intervalle_coherent", "erreur", "Intervalle incohérent.")

    # 8. Aucun mois historique présenté comme prévision
    historiques = set(dataset["ds"].dt.strftime("%Y-%m"))
    communs = set(previsions["mois"]) & historiques
    if not communs:
        ajouter("aucun_mois_historique", "ok",
                "Aucun mois historique dans les prévisions.")
    else:
        ajouter("aucun_mois_historique", "erreur",
                f"Mois historiques dans les prévisions : {sorted(communs)}.")

    # 9. Modèle avec changepoint_prior_scale = 0.5
    prior = getattr(modele, "changepoint_prior_scale", None)
    if prior == PRIOR_SCALE_OFFICIEL:
        ajouter("modele_officiel", "ok",
                f"changepoint_prior_scale = {prior} (configuration officielle).")
    else:
        ajouter("modele_officiel", "erreur",
                f"changepoint_prior_scale = {prior} (attendu : {PRIOR_SCALE_OFFICIEL}).")

    return rapport


# ----------------------------------------------------------------------
# Interprétation
# ----------------------------------------------------------------------

def interpreter(previsions: pd.DataFrame) -> str:
    """Interprétation simple : prévisions, intervalles, évolutions."""

    lignes = []
    rows = previsions.reset_index(drop=True)

    for i, r in rows.iterrows():
        amp = r["yhat_upper"] - r["yhat_lower"]
        lignes.append(
            f"- {r['mois']} : prévision ≈ {r['yhat']:.0f} unités "
            f"(estimation entre {r['yhat_lower']:.0f} et {r['yhat_upper']:.0f}, "
            f"amplitude {amp:.0f})."
        )

    for i in range(1, len(rows)):
        diff = rows.loc[i, "yhat"] - rows.loc[i - 1, "yhat"]
        signe = "hausse" if diff > 0 else ("baisse" if diff < 0 else "stabilité")
        pct = abs(diff) / rows.loc[i - 1, "yhat"] * 100
        lignes.append(
            f"- {rows.loc[i, 'mois']} vs {rows.loc[i - 1, 'mois']} : "
            f"{signe} estimée de {abs(diff):.0f} unités ({pct:.1f} %)."
        )

    lignes.append(
        "Ces chiffres sont des prévisions/estimations avec intervalle "
        "d'incertitude — pas des valeurs certaines."
    )

    return "\n".join(lignes)


# ----------------------------------------------------------------------
# Rapport
# ----------------------------------------------------------------------

def afficher_rapport(rapport: dict, previsions: pd.DataFrame,
                     dataset: pd.DataFrame) -> None:
    """Affiche le rapport « FUTURE FORECAST »."""

    try:
        from prophet import __version__ as version_prophet
    except ImportError:
        version_prophet = "?"

    print("\n" + "=" * 40)
    print("       FUTURE FORECAST")
    print("=" * 40)

    print(f"\nModèle : Prophet {version_prophet}")
    print(f"Changepoint prior scale : {PRIOR_SCALE_OFFICIEL}")

    dernier = dataset["ds"].max()
    print(f"\nDernier mois historique complet : {dernier.strftime('%Y-%m')}")
    print(f"Horizon : {HORIZON_MOIS} mois")

    print("\n" + "-" * 40)
    print("PRÉVISIONS")
    print("-" * 40)

    tableau = previsions[["mois", "yhat", "yhat_lower", "yhat_upper"]].copy()
    tableau["mois"] = tableau["mois"]
    tableau["yhat"] = tableau["yhat"].round(0).astype(int)
    tableau["yhat_lower"] = tableau["yhat_lower"].round(0).astype(int)
    tableau["yhat_upper"] = tableau["yhat_upper"].round(0).astype(int)
    tableau.columns = ["Mois", "Prévision", "Borne basse", "Borne haute"]
    print("\n" + tableau.to_string(index=False))

    print("\n" + "-" * 40)
    print("VALIDATION")
    print("-" * 40)
    for controle in rapport["controles"]:
        ok = "✓" if controle["statut"] == "ok" else "✗"
        print(f"{ok} {controle['controle']}")

    print("\n" + "-" * 40)
    print("INTERPRÉTATION")
    print("-" * 40)
    print("\n" + interpreter(previsions) + "\n")

    if rapport["valide"]:
        print("Status : FORECAST GENERATED ✓\n")
    else:
        print("Status : FORECAST GENERATED — ERREURS ✗\n")


# ----------------------------------------------------------------------
# Exécution
# ----------------------------------------------------------------------

def etape5() -> dict:
    """Pipeline complet de l'étape 5 : modèle officiel sur historique
    complet → prévisions 3 mois → validation → interprétation."""

    dataset = charger_dataset()

    modele = entrainer_modele_historique_complet(dataset)
    dates = dates_futures(dataset, HORIZON_MOIS)
    previsions = forecast_future(modele, HORIZON_MOIS, ds=dates)
    rapport = valider_forecast_future(previsions, dataset, modele)

    return {
        "dataset": dataset,
        "modele": modele,
        "previsions": previsions,
        "rapport": rapport,
    }


if __name__ == "__main__":
    resultat = etape5()
    afficher_rapport(resultat["rapport"], resultat["previsions"], resultat["dataset"])