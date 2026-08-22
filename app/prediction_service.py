"""
Module Prediction — Étape 6 : Prediction Service.

Couche intermédiaire entre le modèle Prophet et les futures fonctionnalités
de l'application (page Predictions, chatbot).

    Application → Prediction Service → Forecasting Model → Prophet

Le service :
  1. charge la configuration officielle du modèle
     (changepoint_prior_scale = 0.5) ;
  2. lit les données historiques en lecture seule (rien n'est modifié :
     ni PostgreSQL, ni data/ventes_mensuelles.csv) ;
  3. exclut automatiquement un éventuel mois incomplet (dernier mois
     == mois courant) ;
  4. ré-entraîne la configuration officielle sur l'historique complet
     (le modèle persisté officiel reste inchangé) ;
  5. génère les prévisions futures sur l'horizon demandé ;
  6. retourne une structure propre et exploitable
     {date, prediction, lower, upper} ;
  7. valide les paramètres d'entrée (`periods` entier > 0) ;
  8. gère proprement les erreurs : jamais de crash applicatif.
"""

import sys

import pandas as pd
from prophet import Prophet

try:
    from .split_dataset import charger_dataset
    from .forecasting_model import CONFIG_MODELE
    from .forecast_future import (
        PRIOR_SCALE_OFFICIEL,
        config_officielle,
        entrainer_modele_historique_complet,
    )
except ImportError:
    from split_dataset import charger_dataset
    from forecasting_model import CONFIG_MODELE
    from forecast_future import (
        PRIOR_SCALE_OFFICIEL,
        config_officielle,
        entrainer_modele_historique_complet,
    )

try:
    from prophet import __version__ as VERSION_PROPHET
except ImportError:
    VERSION_PROPHET = "?"

FREQ = "MS"


# La console Windows (cp1252) ne sait pas afficher certains caractères
# (accents, ✓) ; on force la sortie en UTF-8 pour un affichage correct.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError, OSError):
    pass


class PredictionServiceError(Exception):
    """Erreur métier du Prediction Service : message propre, l'application
    ne plante jamais (l'erreur peut être attrapée par l'appelant)."""


class PredictionService:
    """Service de prévision des ventes mensuelles futures.

    Les prévisions démarrent toujours au mois courant (déterminé par la
    date système) : la page reste dynamique dans le temps, y compris au
    passage d'une année à l'autre. Aucune date n'est codée en dur.

    Utilisation :
        service = PredictionService()
        resultat = service.predict(periods=3)

    Option de test : `service.mois_reference = "2026-10"` simule une
    autre date système (utile pour vérifier le comportement mois par
    mois) ; par défaut None = date réelle.
    """

    def __init__(self):
        self._dataset = None
        self._modele = None
        self._mois_incomplet_exclu = None
        self._mois_reference = None

    # ------------------------------------------------------------------
    # Mois de référence (date système simulable pour les tests)
    # ------------------------------------------------------------------

    @property
    def mois_reference(self):
        """Mois de référence (Period) ; None = date système réelle."""
        return self._mois_reference

    @mois_reference.setter
    def mois_reference(self, valeur):
        if valeur is None:
            self._mois_reference = None
            return
        periode = pd.Timestamp(valeur).to_period("M")
        if str(periode) != str(valeur):
            raise ValueError(
                f"`mois_reference` doit être un mois YYYY-MM (reçu : {valeur!r})."
            )
        self._mois_reference = periode

    def _mois_courant(self) -> pd.Period:
        """Le mois de départ des prévisions (mois courant par défaut)."""
        if self._mois_reference is not None:
            return self._mois_reference
        return pd.Timestamp.now().to_period("M")

    def _dates_forecast(self, periods: int) -> pd.Series:
        """Les `periods` premiers jours de mois à partir du mois courant
        (le passage de fin d'année est géré automatiquement)."""
        depart = self._mois_courant().to_timestamp()
        return pd.date_range(depart, periods=periods, freq=FREQ)

    # ------------------------------------------------------------------
    # Données (lecture seule)
    # ------------------------------------------------------------------

    def charger_donnees(self, chemin_csv: str = None) -> pd.DataFrame:
        """Charge l'historique en lecture seule et exclut automatiquement
        un éventuel mois incomplet (dernier mois == mois courant)."""

        try:
            dataset = charger_dataset(chemin_csv)
        except (FileNotFoundError, ValueError, OSError) as e:
            raise PredictionServiceError(
                f"Données historiques indisponibles : {e}"
            ) from e

        dataset = dataset.copy()
        dataset["ds"] = pd.to_datetime(dataset["ds"], errors="coerce")
        dataset = dataset.dropna(subset=["ds"]).sort_values("ds").reset_index(drop=True)

        mois_courant = pd.Timestamp.now().to_period("M")
        dernier_mois = dataset["ds"].max().to_period("M")

        self._mois_incomplet_exclu = None
        if dernier_mois == mois_courant:
            self._mois_incomplet_exclu = str(dernier_mois)
            dataset = dataset[dataset["ds"].dt.to_period("M") < dernier_mois]
            dataset = dataset.reset_index(drop=True)

        self._dataset = dataset
        return self._dataset

    @property
    def dataset(self) -> pd.DataFrame:
        """Historique complet (avec exclusion du mois incomplet)."""
        if self._dataset is None:
            self.charger_donnees()
        return self._dataset

    @property
    def mois_incomplet_exclu(self):
        """Mois incomplet automatiquement exclu (None si aucun)."""
        return self._mois_incomplet_exclu

    # ------------------------------------------------------------------
    # Modèle
    # ------------------------------------------------------------------

    def charger_modele(self) -> Prophet:
        """Modèle Prophet avec la configuration officielle, entraîné sur
        l'historique complet. Le modèle persisté officiel n'est pas
        modifié."""

        if self._modele is None:
            try:
                self._modele = entrainer_modele_historique_complet(self.dataset)
            except Exception as e:
                raise PredictionServiceError(f"Modèle indisponible : {e}") from e
        return self._modele

    @property
    def modele(self) -> Prophet:
        return self.charger_modele()

    # ------------------------------------------------------------------
    # Paramètres d'entrée
    # ------------------------------------------------------------------

    @staticmethod
    def _valider_periods(periods) -> int:
        """`periods` doit être un entier strictement positif."""

        if isinstance(periods, bool) or not isinstance(periods, int):
            raise ValueError(
                f"`periods` doit être un entier positif (reçu : {periods!r})."
            )
        if periods <= 0:
            raise ValueError(
                f"`periods` doit être supérieur à 0 (reçu : {periods})."
            )
        return periods

    # ------------------------------------------------------------------
    # Prévision
    # ------------------------------------------------------------------

    def predict(self, periods: int = 3) -> dict:
        """Génère les prévisions futures structurées.

        Retourne :
            {
                "model": "Prophet",
                "prophet_version": "1.4.0",
                "changepoint_prior_scale": 0.5,
                "historical_data": {"start", "end", "incomplete_month_excluded"},
                "horizon": periods,
                "forecast": [
                    {"date", "prediction", "lower", "upper"},
                    ...
                ]
            }
        """

        periods = self._valider_periods(periods)
        dataset = self.dataset
        modele = self.charger_modele()

        try:
            dates = self._dates_forecast(periods)
            tableau = modele.predict(pd.DataFrame({"ds": pd.to_datetime(dates)}))
        except PredictionServiceError:
            raise
        except Exception as e:
            raise PredictionServiceError(f"Échec de la prévision : {e}") from e

        forecast = [
            {
                "date": pd.to_datetime(r["ds"]).strftime("%Y-%m-%d"),
                "prediction": float(r["yhat"]),
                "lower": float(r["yhat_lower"]),
                "upper": float(r["yhat_upper"]),
            }
            for _, r in tableau.iterrows()
        ]

        return {
            "model": "Prophet",
            "prophet_version": VERSION_PROPHET,
            "changepoint_prior_scale": PRIOR_SCALE_OFFICIEL,
            "historical_data": {
                "start": dataset["ds"].min().strftime("%Y-%m"),
                "end": dataset["ds"].max().strftime("%Y-%m"),
                "incomplete_month_excluded": self._mois_incomplet_exclu,
            },
            "horizon": periods,
            "forecast": forecast,
        }

    # ------------------------------------------------------------------
    # Validation du service
    # ------------------------------------------------------------------

    def valider_service(self, periods: int = 3) -> dict:
        """Contrôles automatiques du service (12 vérifications)."""

        rapport = {"controles": [], "valide": True}

        def ajouter(nom, statut, detail):
            rapport["controles"].append({
                "controle": nom,
                "statut": statut,
                "detail": detail,
            })
            if statut == "erreur":
                rapport["valide"] = False

        # 1. Le service se charge correctement
        try:
            self.charger_donnees()
            ajouter("service_loaded", "ok",
                    "Service instancié, données lues en lecture seule.")
        except Exception as e:
            ajouter("service_loaded", "erreur", str(e))

        # 2. Configuration officielle du modèle
        config = config_officielle()
        attendu = {"yearly_seasonality": True, "weekly_seasonality": False,
                   "daily_seasonality": False,
                   "changepoint_prior_scale": PRIOR_SCALE_OFFICIEL}
        if all(config.get(k) == v for k, v in attendu.items()):
            ajouter("model_configuration", "ok",
                    "Configuration officielle chargée (saisonnalités + prior scale 0.5).")
        else:
            ajouter("model_configuration", "erreur",
                    f"Configuration inattendue : {config}.")

        # 3. Données historiques valides
        dataset = self.dataset
        ok_ds = pd.api.types.is_datetime64_any_dtype(dataset["ds"]) and \
            not dataset["ds"].isna().any()
        ok_y = pd.api.types.is_numeric_dtype(dataset["y"]) and \
            not dataset["y"].isna().any()
        ok_croissant = dataset["ds"].is_monotonic_increasing and len(dataset) >= 2
        if ok_ds and ok_y and ok_croissant:
            ajouter("historical_data", "ok",
                    f"{len(dataset)} mois valides "
                    f"({dataset['ds'].min().strftime('%Y-%m')} → "
                    f"{dataset['ds'].max().strftime('%Y-%m')}).")
        else:
            ajouter("historical_data", "erreur",
                    "Colonnes `ds`/`y` invalides ou série non croissante.")

        # 4-6. predict(periods) produit le bon nombre de prévisions
        try:
            resultat = self.predict(periods)
        except Exception as e:
            resultat = None
            ajouter("forecast_count", "erreur", f"predict() a échoué : {e}")

        if resultat is not None:
            if len(resultat["forecast"]) == periods:
                ajouter("forecast_count", "ok",
                        f"predict(periods={periods}) → {len(resultat['forecast'])} prévisions.")
            else:
                ajouter("forecast_count", "erreur",
                        f"{len(resultat['forecast'])} prévisions au lieu de {periods}.")

        # 5. Dates mensuelles
        if resultat is not None:
            dates = pd.to_datetime([f["date"] for f in resultat["forecast"]])
            debut_mois = (dates == dates.to_period("M").to_timestamp()).all()
            ecarts = dates.to_period("M").astype("int64").diff().dropna()
            pas_mensuel = (ecarts == 1).all()
            if debut_mois and pas_mensuel:
                ajouter("monthly_dates", "ok",
                        "Dates mensuelles (1er du mois, pas d'un mois).")
            else:
                ajouter("monthly_dates", "erreur", "Dates non mensuelles.")

        # 6. Dates futures strictement après le dernier mois complet
        if resultat is not None:
            dernier_historique = dataset["ds"].max()
            if dates.min() > dernier_historique:
                ajouter("future_dates", "ok",
                        f"Prévisions après le dernier mois complet "
                        f"({dernier_historique.strftime('%Y-%m')}).")
            else:
                ajouter("future_dates", "erreur",
                        "Des prévisions chevauchent l'historique.")

        # 7-9. Aucune valeur NULL
        if resultat is not None:
            for cle, nom in [("prediction", "prediction"),
                             ("lower", "lower"), ("upper", "upper")]:
                nuls = sum(1 for f in resultat["forecast"] if f[cle] is None)
                if nuls == 0:
                    ajouter(f"{nom}_non_null", "ok", f"`{nom}` sans NULL.")
                else:
                    ajouter(f"{nom}_non_null", "erreur", f"{nuls} valeur(s) NULL.")

        # 10. lower <= prediction <= upper
        if resultat is not None:
            ordre = all(f["lower"] <= f["prediction"] <= f["upper"]
                        for f in resultat["forecast"])
            if ordre:
                ajouter("intervals_valid", "ok",
                        "lower <= prediction <= upper sur tous les mois.")
            else:
                ajouter("intervals_valid", "erreur", "Intervalle incohérent.")

        # 11. Le modèle utilise bien changepoint_prior_scale = 0.5
        try:
            prior = getattr(self.charger_modele(), "changepoint_prior_scale", None)
        except Exception as e:
            prior = None
            ajouter("model_prior_scale", "erreur", f"Modèle indisponible : {e}")
        if prior is not None:
            if prior == PRIOR_SCALE_OFFICIEL:
                ajouter("model_prior_scale", "ok",
                        f"changepoint_prior_scale = {prior} (officiel).")
            else:
                ajouter("model_prior_scale", "erreur",
                        f"changepoint_prior_scale = {prior} (attendu : {PRIOR_SCALE_OFFICIEL}).")

        # 12. Une valeur invalide de periods produit une erreur propre
        invalides = [0, -3, "3", 3.5, None, True]
        echecs = []
        for valeur in invalides:
            try:
                self.predict(valeur)
                echecs.append(repr(valeur))
            except (ValueError, PredictionServiceError):
                pass
        if not echecs:
            ajouter("input_validation", "ok",
                    f"{len(invalides)} valeurs invalides de `periods` "
                    "rejetées avec une erreur propre.")
        else:
            ajouter("input_validation", "erreur",
                    f"Valeurs non rejetées : {echecs}.")

        return rapport

    # ------------------------------------------------------------------
    # Rapport
    # ------------------------------------------------------------------

    def afficher_rapport(self, rapport: dict, periods: int = 3) -> None:
        """Affiche le rapport « PREDICTION SERVICE »."""

        dataset = self.dataset
        resultat = self.predict(periods)

        print("\n" + "=" * 40)
        print("       PREDICTION SERVICE")
        print("=" * 40)

        print(f"\nModel : Prophet {resultat['prophet_version']}")
        print(f"Changepoint prior scale : {resultat['changepoint_prior_scale']}")

        print(f"\nHistorical data :")
        print(f"{resultat['historical_data']['start']} → "
              f"{resultat['historical_data']['end']}")
        if self._mois_incomplet_exclu:
            print(f"Mois incomplet exclu automatiquement : "
                  f"{self._mois_incomplet_exclu}")

        print(f"\nForecast horizon :")
        print(f"{resultat['horizon']} months")

        print("\n" + "-" * 40)
        print("FORECAST")
        print("-" * 40)

        lignes = []
        for f in resultat["forecast"]:
            lignes.append((
                f["date"],
                str(int(round(f["prediction"]))),
                str(int(round(f["lower"]))),
                str(int(round(f["upper"]))),
            ))
        tableau = pd.DataFrame(
            lignes, columns=["Date", "Prediction", "Lower", "Upper"]
        )
        print("\n" + tableau.to_string(index=False))

        print("\n" + "-" * 40)
        print("Validation")
        print("-" * 40)
        for controle in rapport["controles"]:
            ok = "✓" if controle["statut"] == "ok" else "✗"
            print(f"{ok} {controle['controle']}")

        if rapport["valide"]:
            print("\nStatus : PREDICTION SERVICE VALIDATED ✓\n")
        else:
            print("\nStatus : PREDICTION SERVICE VALIDATED — ERREURS ✗\n")


# ----------------------------------------------------------------------
# API de confort (singleton partagé)
# ----------------------------------------------------------------------

_service_partage = None


def get_service() -> PredictionService:
    """Instance partagée du service (les modules de l'application peuvent
    l'utiliser sans connaître les détails internes de Prophet)."""
    global _service_partage
    if _service_partage is None:
        _service_partage = PredictionService()
    return _service_partage


def predict(periods: int = 3) -> dict:
    """Prévision future rapide via le service partagé."""
    return get_service().predict(periods)


# ----------------------------------------------------------------------
# Exécution / test du service
# ----------------------------------------------------------------------

def etape6(periods: int = 3) -> dict:
    """Pipeline complet de l'étape 6 : test du service avec periods=3."""

    service = PredictionService()
    rapport = service.valider_service(periods)
    return {"service": service, "rapport": rapport, "periods": periods}


if __name__ == "__main__":
    resultat = etape6()
    resultat["service"].afficher_rapport(resultat["rapport"], resultat["periods"])