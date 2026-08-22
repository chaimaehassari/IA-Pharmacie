"""
Module Prédictions — Étape 7 (version décision) : vue rapide.

La page Predictions courte a besoin d'informations hebdomadaires que le
modèle global (mensuel, saisonnalité annualisée) ne peut PAS fournir de
manière fiable en hebdomadaire : on ne fabrique donc aucune « prévision
hebdomadaire » Prophet. À la place, ce module calcule, depuis les ventes
quotidiennes réelles (lecture seule PostgreSQL) et les stocks réels :

  - la semaine courante (lundi → dimanche), libellé dynamique ;
  - une ESTIMATION hebdomadaire = moyenne des N dernières semaines
    complètes et entièrement écoulées (aucune extrapolation) ;
  - les produits dont le stock actuel risque d'être épuisé pendant la
    semaine courante : stock réel vs demande hebdomadaire estimée.

Règles de risque documentées (voir RAPPORT_CORRECTIONS_CHATBOT.md) :
  1. demande hebdo estimée > 0 et rupture prévue <= 3 jours  -> 🔴 élevé ;
  2. rupture prévue entre 4 et 7 jours                        -> 🟠 possible ;
  3. stock déjà à 0 avec consommation mesurée                 -> 🔴 élevé,
     « Déjà épuisé cette semaine » ;
  4. sans consommation mesurée (aucune vente sur la base),
     uniquement si le stock est déjà sous le seuil d'alerte   -> 🟠 possible
     (« Risque de rupture cette semaine », sans date inventée) ;
  5. dans tous les autres cas, le produit n'est PAS affiché.

Une date de rupture n'est affichée QUE si une consommation moyenne
hebdomadaire a pu être mesurée. Sinon : « Risque de rupture cette
semaine ».
"""

import math
import sys

import pandas as pd

try:
    from .database import execute_select, execute_select_complet
    from .split_dataset import charger_dataset
    from .prediction_service import PredictionServiceError, get_service
    from .seasonal_analysis import (
        categories_en_hausse_saison,
        charger_moyennes_produit_par_saison,
        produits_hausse_saisonniere,
        saison_courante,
    )
except ImportError:
    from database import execute_select, execute_select_complet
    from split_dataset import charger_dataset
    from prediction_service import PredictionServiceError, get_service
    from seasonal_analysis import (
        categories_en_hausse_saison,
        charger_moyennes_produit_par_saison,
        produits_hausse_saisonniere,
        saison_courante,
    )


try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError, OSError):
    pass


MOIS_FR = ["", "janvier", "février", "mars", "avril", "mai", "juin",
           "juillet", "août", "septembre", "octobre", "novembre", "décembre"]

NB_SEMAINES = 4            # base de l'estimation hebdomadaire
SEUIL_JOURS_ELEVE = 3      # rupture prévue <= 3 jours -> risque élevé


# ----------------------------------------------------------------------
# 1. Semaine courante
# ----------------------------------------------------------------------

def semaine_courante(date_ref=None) -> dict:
    """Semaine calendaire (lundi → dimanche) contenant une date.

    `date_ref` : date simulée YYYY-MM-DD pour les tests ; par défaut la
    date système réelle. Retourne aussi `mois_chevauche` (vrai si la
    semaine traverse deux mois) pour adapter le libellé.
    """

    ref = pd.Timestamp(date_ref) if date_ref is not None else pd.Timestamp.now()
    lundi = ref - pd.Timedelta(days=ref.weekday())
    dimanche = lundi + pd.Timedelta(days=6)

    return {
        "debut": lundi.strftime("%Y-%m-%d"),
        "fin": dimanche.strftime("%Y-%m-%d"),
        "jour_iso": lundi.strftime("%Y-%m-%d"),
        "libelle": _libeller_semaine(lundi, dimanche),
        "jours_ecoules": int((ref - lundi).days) + 1,
        "mois_chevauche": (lundi.year, lundi.month) != (dimanche.year, dimanche.month),
    }


def _libeller_semaine(lundi: pd.Timestamp, dimanche: pd.Timestamp) -> str:
    """« Semaine du 17 → 23 août 2026 » ou « 31 août → 6 septembre 2026 »."""

    def nom(t: pd.Timestamp) -> str:
        return MOIS_FR[t.month]

    if lundi.year == dimanche.year and lundi.month == dimanche.month:
        return f"Semaine du {lundi.day} → {dimanche.day} {nom(dimanche)} {dimanche.year}"
    if lundi.year == dimanche.year:
        return (f"Semaine du {lundi.day} {nom(lundi)} → "
                f"{dimanche.day} {nom(dimanche)} {dimanche.year}")
    return (f"Semaine du {lundi.day} {nom(lundi)} {lundi.year} → "
            f"{dimanche.day} {nom(dimanche)} {dimanche.year}")


# ----------------------------------------------------------------------
# 2. Ventes quotidiennes + semaines de base
# ----------------------------------------------------------------------

def date_max_donnees() -> pd.Timestamp:
    """Dernière date de vente enregistrée (lecture seule)."""

    lignes = execute_select("SELECT MAX(date_vente) AS max FROM ventes")
    return pd.Timestamp(lignes[0]["max"]) if lignes and lignes[0]["max"] else None


def ventes_quotidiennes(date_ref=None) -> pd.DataFrame:
    """Ventes agrégées par jour et par produit (lecture seule).

    Requête interne analytique : porte sur TOUTES les ventes
    (execute_select_complet, sans le plafond conversationnel de 200
    lignes — des milliers de groupes jour × produit ici).
    """

    lignes = execute_select_complet(
        "SELECT DATE(date_vente) AS jour, produit_id, "
        "       SUM(quantite) AS y "
        "FROM ventes GROUP BY 1, 2 ORDER BY 1"
    )
    df = pd.DataFrame(lignes)
    if df.empty:
        return df
    df["jour"] = pd.to_datetime(df["jour"])
    df["y"] = df["y"].astype(float)
    return df


def semaines_completes_precedentes(df: pd.DataFrame, date_ref=None,
                                   nb: int = NB_SEMAINES) -> list:
    """Lundis des `nb` dernières semaines 100 % écoulées avant la semaine
    courante. Une semaine est « complète » si son dimanche est avant la
    dernière date de vente enregistrée (une semaine en cours / des ventes
    partielles sont ainsi exclues)."""

    ref = pd.Timestamp(date_ref) if date_ref is not None else pd.Timestamp.now()
    lundi_courant = ref - pd.Timedelta(days=ref.weekday())
    max_donnees = date_max_donnees()
    min_donnees = df["jour"].min() if not df.empty else None

    lundis = []
    curseur = lundi_courant
    while len(lundis) < nb:
        curseur = curseur - pd.Timedelta(days=7)
        if min_donnees is not None and curseur < min_donnees:
            break  # pas de données avant cette semaine
        fin_semaine = curseur + pd.Timedelta(days=6)
        if max_donnees is not None and fin_semaine > max_donnees:
            continue  # semaine incomplète : on remonte d'une semaine
        lundis.append(curseur)

    return lundis


def estimation_hebdomadaire(date_ref=None,
                            nb_semaines: int = NB_SEMAINES) -> dict:
    """Estimation de la semaine courante depuis les ventes réelles.

    Retourne :
      - `observe_actuel` : ventes déjà enregistrées cette semaine
        (lundi → maintenant / date de référence) ;
      - `moyenne_stade`  : moyenne des ventes cumulées au même stade
        (lundi → jour actuel) sur les semaines de base ;
      - `estimation_semaine` : moyenne des totaux des semaines de base
        (pas de prévision modèle : mesure réelle 100 % écoulée) ;
      - `semaines_base` : nombre de semaines utilisées ;
      - `progression_pct` : observé vs moyenne au même stade.
    """

    ref = pd.Timestamp(date_ref) if date_ref is not None else pd.Timestamp.now()
    df = ventes_quotidiennes()
    if df.empty:
        return {"disponible": False, "observe_actuel": 0, "moyenne_stade": 0,
                "estimation_semaine": None, "semaines_base": 0,
                "progression_pct": None}

    lundi_courant = ref - pd.Timedelta(days=ref.weekday())
    lundis_base = semaines_completes_precedentes(df, ref, nb_semaines)
    if not lundis_base:
        return {"disponible": False, "observe_actuel": 0, "moyenne_stade": 0,
                "estimation_semaine": None, "semaines_base": 0,
                "progression_pct": None}

    totaux = []
    stades = []
    jours_ecoules = (ref - lundi_courant).days + 1

    for lundi in lundis_base:
        fin = lundi + pd.Timedelta(days=6)
        masque_semaine = (df["jour"] >= lundi) & (df["jour"] <= fin)
        totaux.append(float(df.loc[masque_semaine, "y"].sum()))
        stade_max = lundi + pd.Timedelta(days=jours_ecoules - 1)
        masque_stade = (df["jour"] >= lundi) & (df["jour"] <= stade_max)
        stades.append(float(df.loc[masque_stade, "y"].sum()))

    masque_actuel = (df["jour"] >= lundi_courant) & \
                    (df["jour"] <= ref.normalize() + pd.Timedelta(days=1))
    observe_actuel = float(df.loc[masque_actuel, "y"].sum())

    moyenne_stade = sum(stades) / len(stades) if stades else 0.0
    estimation = sum(totaux) / len(totaux) if totaux else None

    progression = None
    if moyenne_stade > 0:
        progression = round((observe_actuel - moyenne_stade) / moyenne_stade * 100, 1)

    return {
        "disponible": True,
        "observe_actuel": round(observe_actuel),
        "moyenne_stade": round(moyenne_stade),
        "estimation_semaine": round(estimation) if estimation is not None else None,
        "semaines_base": len(lundis_base),
        "progression_pct": progression,
        "date_max_donnees": str(date_max_donnees().date())
        if date_max_donnees() is not None else None,
    }


# ----------------------------------------------------------------------
# 3. Produits à risque de rupture cette semaine
# ----------------------------------------------------------------------

def produits_a_risque_semaine(date_ref=None,
                              nb_semaines: int = NB_SEMAINES) -> dict:
    """Produits dont le stock réel risque de s'épuiser cette semaine.

    Demande hebdomadaire estimée = somme des ventes du produit sur les
    semaines de base / nombre de semaines de base. Ne retourne QUE les
    produits réellement concernés (voir règles en tête de module).
    """

    ref = pd.Timestamp(date_ref) if date_ref is not None else pd.Timestamp.now()
    df = ventes_quotidiennes()
    lundis_base = semaines_completes_precedentes(df, ref, nb_semaines) if not df.empty else []

    stocks = execute_select_complet(
        "SELECT id, nom, categorie, quantite_stock, seuil_alerte "
        "FROM produits ORDER BY id"
    )

    # Demande hebdomadaire par produit (moyenne sur les semaines de base)
    demande_hebdo = {}
    if lundis_base:
        for lundi in lundis_base:
            fin = lundi + pd.Timedelta(days=6)
            masque = (df["jour"] >= lundi) & (df["jour"] <= fin)
            sous = df.loc[masque, ["produit_id", "y"]].groupby("produit_id")["y"].sum()
            for pid, y in sous.items():
                demande_hebdo.setdefault(int(pid), []).append(float(y))

    concernes = []
    for ligne in stocks:
        pid = int(ligne["id"])
        stock = int(ligne["quantite_stock"] or 0)
        seuil = int(ligne["seuil_alerte"] or 0)

        valeurs = demande_hebdo.get(pid, [])
        n = len(lundis_base)
        demande = (sum(valeurs) / n) if valeurs and n else 0.0

        if demande > 0:
            jours_restants = stock / (demande / 7)
            if jours_restants > 7:
                continue
            # Ceil : tant qu'il reste au moins une unité, la date est le
            # prochain jour entier (« dans 1 jour » si < 1 jour).
            rupture_jours = max(0, math.ceil(jours_restants))
            niveau = "eleve" if rupture_jours <= SEUIL_JOURS_ELEVE else "possible"
            if rupture_jours >= 1:
                rupture_text = (f"Rupture estimée dans {rupture_jours} jour"
                                + ("s" if rupture_jours > 1 else ""))
            else:
                rupture_text = "Déjà épuisé cette semaine"
            detail = (f"Stock {stock} pour une demande hebdomadaire estimée à "
                      f"{round(demande)} unités")
        elif stock <= seuil:
            # Pas de consommation mesurée récemment : on signale le risque
            # SANS inventer de date (stock déjà sous le seuil d'alerte).
            niveau = "possible"
            rupture_jours = None
            rupture_text = "Risque de rupture cette semaine"
            detail = f"Stock ({stock}) sous le seuil d'alerte ({seuil})"
        else:
            continue

        concernes.append({
            "id": pid,
            "nom": ligne["nom"],
            "categorie": ligne["categorie"],
            "stock": stock,
            "seuil": seuil,
            "demande_hebdo_estimee": round(demande, 1) if demande else None,
            "niveau": niveau,
            "libelle": "Risque élevé" if niveau == "eleve" else "Risque possible",
            "emoji": "🔴" if niveau == "eleve" else "🟠",
            "rupture_jours": rupture_jours,
            "rupture_text": rupture_text,
            "detail": detail,
        })

    ordre = {"eleve": 0, "possible": 1}
    concernes.sort(key=lambda p: (ordre[p["niveau"]],
                                  p["rupture_jours"] if p["rupture_jours"] is not None else 999))

    return {
        "disponible": True,
        "produits": concernes,
        "total_concernes": len(concernes),
        "regle": "stock réel vs demande hebdomadaire estimée "
                 f"(moyenne des {len(lundis_base)} dernières semaines complètes)",
        "nb_semaines_base": len(lundis_base),
    }


# ----------------------------------------------------------------------
# 3 bis. Produits à surveiller (3 horizons : 7 / 15 / 30 jours)
# ----------------------------------------------------------------------

def produits_a_surveiller(date_ref=None,
                          nb_semaines: int = NB_SEMAINES) -> dict:
    """Produits à surveiller regroupés par horizon de rupture.

    Même base de calcul que `produits_a_risque_semaine` (stock réel vs
    demande hebdomadaire estimée sur les dernières semaines complètes) :

      - "semaine"       : rupture prévue dans 0-7 jours (ou stock déjà
                          sous le seuil sans consommation mesurée) ;
      - "quinze_jours"  : rupture prévue entre 8 et 15 jours ;
      - "trente_jours"  : rupture prévue entre 16 et 30 jours.

    Les produits déjà placés dans un horizon plus proche ne sont pas
    répétés dans les suivants. Aucune date n'est inventée : un produit
    n'apparaît que si une consommation moyenne a pu être mesurée (ou
    si son stock est déjà sous le seuil d'alerte, horizon semaine).
    """

    semaine = produits_a_risque_semaine(date_ref, nb_semaines)
    ids_semaine = {int(p["id"]) for p in semaine["produits"]}

    ref = pd.Timestamp(date_ref) if date_ref is not None else pd.Timestamp.now()
    df = ventes_quotidiennes()
    lundis_base = semaines_completes_precedentes(df, ref, nb_semaines) if not df.empty else []

    stocks = execute_select_complet(
        "SELECT id, nom, categorie, quantite_stock, seuil_alerte "
        "FROM produits ORDER BY id"
    )

    demande_hebdo = {}
    if lundis_base:
        for lundi in lundis_base:
            fin = lundi + pd.Timedelta(days=6)
            masque = (df["jour"] >= lundi) & (df["jour"] <= fin)
            sous = df.loc[masque, ["produit_id", "y"]].groupby("produit_id")["y"].sum()
            for pid, y in sous.items():
                demande_hebdo.setdefault(int(pid), []).append(float(y))

    def _groupe(borne_basse: float, borne_haute: float) -> list:
        items = []
        for ligne in stocks:
            pid = int(ligne["id"])
            if pid in ids_semaine:
                continue
            stock = int(ligne["quantite_stock"] or 0)
            valeurs = demande_hebdo.get(pid, [])
            n = len(lundis_base)
            demande = (sum(valeurs) / n) if valeurs and n else 0.0
            if demande <= 0:
                continue
            jours = stock / (demande / 7)
            if jours <= borne_basse or jours > borne_haute:
                continue
            rupture_jours = math.ceil(jours)
            items.append({
                "id": pid,
                "nom": ligne["nom"],
                "categorie": ligne["categorie"],
                "stock": stock,
                "demande_hebdo_estimee": round(demande, 1),
                "jours_restants": round(jours, 1),
                "rupture_jours": rupture_jours,
                "rupture_text": f"Risque dans {rupture_jours} jour"
                                + ("s" if rupture_jours > 1 else ""),
            })
        items.sort(key=lambda p: p["jours_restants"])
        return items

    quinze_jours = _groupe(7.0, 15.0)
    ids_quinze = {int(p["id"]) for p in quinze_jours}
    ids_epoques = ids_semaine | ids_quinze

    trente_jours = []
    for ligne in stocks:
        pid = int(ligne["id"])
        if pid in ids_epoques:
            continue
        stock = int(ligne["quantite_stock"] or 0)
        valeurs = demande_hebdo.get(pid, [])
        n = len(lundis_base)
        demande = (sum(valeurs) / n) if valeurs and n else 0.0
        if demande <= 0:
            continue
        jours = stock / (demande / 7)
        if jours <= 15.0 or jours > 30.0:
            continue
        rupture_jours = math.ceil(jours)
        trente_jours.append({
            "id": pid,
            "nom": ligne["nom"],
            "categorie": ligne["categorie"],
            "stock": stock,
            "demande_hebdo_estimee": round(demande, 1),
            "jours_restants": round(jours, 1),
            "rupture_jours": rupture_jours,
            "rupture_text": f"Risque dans {rupture_jours} jour"
                            + ("s" if rupture_jours > 1 else ""),
        })
    trente_jours.sort(key=lambda p: p["jours_restants"])

    return {
        "semaine": semaine["produits"],
        "quinze_jours": quinze_jours,
        "trente_jours": trente_jours,
        "total": (len(semaine["produits"]) + len(quinze_jours)
                  + len(trente_jours)),
    }


# ----------------------------------------------------------------------
# 4. Assemblage de la vue (module principal)
# ----------------------------------------------------------------------

def overview(date_ref=None) -> dict:
    """Assemble la vue courte de la page Predictions.

    `date_ref` : date simulée (tests) ; le mois de référence du
    PredictionService est posé séparément par la route (YYYY-MM).
    """

    semaine = semaine_courante(date_ref)
    estimation = estimation_hebdomadaire(date_ref)
    risque = produits_a_risque_semaine(date_ref)
    surveiller = produits_a_surveiller(date_ref)
    saison = saison_courante(date_ref)

    # Prévisions globales (PredictionService, jamais réimplémenté ici)
    service = get_service()
    try:
        prevision_globale = service.predict(periods=3)
    except PredictionServiceError:
        prevision_globale = None
    except Exception:
        prevision_globale = None

    # Demande saisonnière de la saison ACTUELLE (données réelles) :
    # listes complètes calculées par seasonal_analysis (seuil ratio 1.15).
    # La page principale tronque l'affichage (2 catégories / 3 produits) ;
    # la page détaillée /predictions/saison affiche tout.
    produits_saison = charger_moyennes_produit_par_saison()
    en_hausse = produits_hausse_saisonniere(produits_saison)
    categories = categories_en_hausse_saison(saison["cle"], produits_saison)
    produits_top = en_hausse.get(saison["cle"], [])

    # Mois courant + variation vs dernier mois réel
    cf = prevision_globale["forecast"] if prevision_globale else []
    mois_actuel = cf[0] if cf else None
    dernier_reel = None
    if prevision_globale:
        ds = charger_dataset()
        ds["ds"] = pd.to_datetime(ds["ds"], errors="coerce")
        ds = ds.dropna(subset=["ds"]).sort_values("ds")
        if mois_actuel:
            ds = ds[ds["ds"].dt.to_period("M") < pd.Timestamp(mois_actuel["date"]).to_period("M")]
        if len(ds):
            dernier_reel = {
                "mois": ds["ds"].max().strftime("%Y-%m"),
                "valeur": float(ds["y"].iloc[-1]),
            }

    variation_mois = None
    if mois_actuel and dernier_reel and dernier_reel["valeur"]:
        variation_mois = round(
            (mois_actuel["prediction"] - dernier_reel["valeur"])
            / dernier_reel["valeur"] * 100, 1)

    # Évolution historique (mêmes données que le forecast global)
    df = charger_dataset()
    df["ds"] = pd.to_datetime(df["ds"], errors="coerce")
    df = df.dropna(subset=["ds"]).sort_values("ds")
    ref_ok = pd.Timestamp(date_ref) if date_ref else pd.Timestamp.now()
    mois_courant = str(ref_ok.to_period("M"))
    if str(df["ds"].max().to_period("M")) == mois_courant:
        df = df[df["ds"].dt.to_period("M").astype(str) < mois_courant]
    evolution = {
        "historique": [
            {"date": r.ds.strftime("%Y-%m"), "valeur": float(r.y)}
            for r in df.itertuples(index=False)
        ],
        "previsions": cf,
    }

    return {
        "semaine": semaine,
        "cette_semaine": estimation,
        "ce_mois": {
            "mois": mois_actuel["date"] if mois_actuel else None,
            "prediction": mois_actuel["prediction"] if mois_actuel else None,
            "variation_pct": variation_mois,
        } if mois_actuel else None,
        "dernier_mois_reel": dernier_reel,
        "saison_actuelle": saison,
        "demande_saisonniere": {
            "cle": saison["cle"],
            "categories": categories,
            "produits": produits_top,
            "seuil_ratio": 1.15,
        },
        "produits_a_risque": risque,
        "produits_a_surveiller": surveiller,
        "date_max_donnees": estimation.get("date_max_donnees"),
        "previsions": cf,
        "evolution": evolution,
    }