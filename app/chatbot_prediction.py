"""
Étape 8 bis — Prediction Intelligence dans le chatbot.

Système de classification / routage des questions prédictives : chaque
question est classifiée en une intention précise (ventes globales, produits
les plus demandés, demande par produit, risque de rupture futur, quantités
à commander, saison, catégories, chiffre d'affaires, marge, tendance) puis
routée vers le service correspondant.

Services utilisés (jamais réimplémentés, jamais modifiés) :
    PredictionService          -> prévisions mensuelles globales
    product_forecasting        -> prévisions par produit (cache persistant)
    seasonal_analysis          -> saisons / catégories / produits en hausse
    stock_prediction           -> risque + réapprovisionnement
    predictions_overview       -> estimation hebdomadaire + horizons 7/15/30 j

Principes :
    - le LLM n'est jamais appelé ici : les chiffres viennent des services ;
    - aucune valeur, date, produit ou prévision n'est codé en dur ;
    - ACTUEL vs FUTUR : "produits en rupture" -> SQL, "produits qui
      risquent d'être en rupture" -> Prediction ;
    - le pipeline SQL du chatbot n'est pas touché ;
    - aucune requête SQL arbitraire : SELECT fixes des services (lecture
      seule), aucun paramètre utilisateur.
"""

import math
import re
import sys
import unicodedata

try:
    from .database import execute_select, execute_select_complet
    from .prediction_service import PredictionServiceError, get_service
    from .product_forecasting import obtenir_previsions_produits
    from .seasonal_analysis import (
        analyser as analyser_saisons,
        categories_en_hausse_saison,
        charger_moyennes_produit_par_saison,
        saison_courante,
    )
    from .stock_prediction import analyser as analyser_stock
    from .predictions_overview import (
        estimation_hebdomadaire,
        produits_a_risque_semaine,
        produits_a_surveiller,
    )
except ImportError:
    from database import execute_select, execute_select_complet
    from prediction_service import PredictionServiceError, get_service
    from product_forecasting import obtenir_previsions_produits
    from seasonal_analysis import (
        analyser as analyser_saisons,
        categories_en_hausse_saison,
        charger_moyennes_produit_par_saison,
        saison_courante,
    )
    from stock_prediction import analyser as analyser_stock
    from stock_prediction import charger_stocks
    from predictions_overview import (
        estimation_hebdomadaire,
        produits_a_risque_semaine,
        produits_a_surveiller,
    )

try:
    sys.stdout.reconfigure(errors="replace")
    sys.stderr.reconfigure(errors="replace")
except (AttributeError, ValueError, OSError):
    pass


# ----------------------------------------------------------------------
# Messages imposés (libellés exacts, voir Étape 8)
# ----------------------------------------------------------------------

MESSAGE_PRODUIT_INTROUVABLE = (
    "Je n'ai pas trouvé ce produit dans les données disponibles."
)

MESSAGE_PREVISION_IMPOSSIBLE = (
    "Je ne peux pas générer cette prévision actuellement."
)

MESSAGE_DONNEES_INSUFFISANTES = (
    "Je ne peux pas estimer la demande pour ce produit "
    "car les données disponibles sont insuffisantes."
)

MESSAGE_REPONSE_GENERIQUE_ECHEC = MESSAGE_PREVISION_IMPOSSIBLE

# Marqueur SQL pour l'historique : la colonne sql_genere est NOT NULL,
# les réponses Prediction n'exécutent aucun SQL (traçabilité explicite).
SQL_MARQUEUR_PREDICTION = "PREDICTION"


# ----------------------------------------------------------------------
# Détection d'intention (détection locale, aucun LLM)
# ----------------------------------------------------------------------

# Mots-clés forts : la question porte clairement sur une prévision
MOTS_PREDICTION_FORTS = (
    "prediction", "predict", "prevision", "previsions", "previsionnel",
    "prevoir", "prevoit", "prevoient", "prevois", "prevoie",
    "forecast", "projection", "anticip", "estimation", "estimer",
    "estime", "estimes", "prevue", "prevues", "prevu", "prevus",
    "commander",
)

# Phrases qui imposent une réponse Prediction ("risque de rupture" = risque
# futur estimé ; à distinguer de "produits en rupture" = état actuel -> SQL)
PHRASES_PREDICTION_FORTES = (
    "risque de rupture", "risques de rupture", "risque futur",
)

# Phrases saisonnières : la question porte sur une saison (actuelle, prochaine)
PHRASES_SAISON = (
    "cet ete", "ete prochain", "cet ete prochain",
    "cet hiver", "hiver prochain", "cet hiver prochain",
    "au printemps", "ce printemps", "printemps prochain",
    "en automne", "cet automne", "automne prochain",
    "saison prochaine", "prochaine saison", "la prochaine saison",
    "cette saison", "cette periode",
    "saison la plus active", "la saison la plus active",
    "saison la plus forte", "la saison la plus forte",
)

# Phrases hebdomadaires
PHRASES_SEMAINE = (
    "cette semaine", "semaine prochaine", "prochaine semaine",
)

# Marqueurs de futur combinés à un sujet métier prévisionnel
MOTS_FUTUR = (
    "prochain", "prochaine", "prochains", "prochaines",
    "futur", "future", "avenir", "vont", "sera", "seront", "serons",
    "risque", "risquent", "risquer", "risquera",
    "manquer", "manquera", "manqueront", "finir", "finira",
    "epuiser", "epuisera", "bientot",
    "devrait", "devraient", "devrais", "prochainement", "auront",
    "vendront", "demain",
)

# Le mot "va" ne peut être testé qu'en mot entier ("valeur" contient "va").
TOKEN_FUTUR_VA = "va"

MOTS_METIER_PREVISIONNEL = (
    "vente", "ventes", "chiffre", "stock", "rupture", "demande",
    "vendre", "approvisionn", "quantite", "inventaire", "surstock",
    "manquer", "manque", "finir", "epuis", "commander", "ca",
    "marge", "categorie", "categories", "generer", "augmenter",
    "baisser", "surveiller", "reapprovisionn",
)

# Questions factuelles qui restent au SQL malgré les marqueurs de futur :
# péremption, livraison (date_livraison_prevue en base), statut, passé.
MOTS_EXCLUSIONS_SQL = (
    "livr", "expir", "perempt", "perime", "statut",
    "hier", "dernier", "derniere", "dernieres", "derniers",
)

# Mots qui déclenchent l'intention "stock_risk" (risque FUTUR de rupture)
MOTS_RISQUE_FUTUR = (
    "risque", "risquent", "risquer", "risquera",
    "manquer", "manquera", "manqueront",
    "finir", "finira", "epuis", "epuiser", "bientot", "surveiller",
)

# Phrases "produits les plus demandés / les plus vendus"
PHRASES_DEMANDE_PRODUITS = (
    "les plus demandes", "plus demandes", "le plus demande",
    "la plus forte demande", "plus forte demande", "forte demande",
    "les plus vendus", "plus vendus", "plus vendra", "se vend le plus",
    "se vendra le plus", "se vendront le plus", "vendront le plus",
    "plus grande quantite", "grande quantite",
    "demande la plus elevee", "demande la plus forte",
)

# Mots "tendance" (augmentation / baisse des ventes)
MOTS_TENDANCE = (
    "augmenter", "augmentera", "augmentent", "augmente",
    "baisser", "baissera", "diminuer", "diminuera",
    "evoluer", "evoluent", "evolution", "hausse", "baisse",
    "meilleur", "meilleure",
)


# Tableau structuré (liste de dicts) associé à la dernière réponse de
# prédiction : rempli par les gestionnaires qui disposent de données
# tabulaires, consommé par traiter_question_prediction pour l'affichage
# en tableau sous la réponse texte côté interface.
_TABLEAU_DERNIER = None


def _memoriser_tableau(lignes):
    """Mémorise les lignes du tableau à afficher sous la réponse texte."""
    global _TABLEAU_DERNIER
    _TABLEAU_DERNIER = list(lignes) if lignes else None


def _normaliser(texte: str) -> str:
    """Minuscules, sans accents, sans caractères spéciaux (ASCII de base)."""
    texte = unicodedata.normalize("NFKD", texte or "")
    texte = texte.encode("ascii", "ignore").decode("ascii")
    return texte.lower().strip()


def _a_marqueur_futur(texte: str) -> bool:
    """Marqueur de futur présent (mots + mot entier "va" + horizon en jours)."""
    if any(mot in texte for mot in MOTS_FUTUR):
        return True
    if TOKEN_FUTUR_VA in texte.split():
        return True
    if _detecter_periode(texte).get("type") == "jours":
        return True
    return False


# ----------------------------------------------------------------------
# Intentions spécifiques
# ----------------------------------------------------------------------
def _reappro_etat_actuel(texte: str) -> bool:
    """« Quels produits faut-il commander / sont à commander / doivent être
    réapprovisionnés ? » sans quantité ni horizon : état ACTUEL du stock,
    circuit SQL (règle quantite_stock <= seuil_alerte), pas prévision."""
    if _a_marqueur_futur(texte):
        return False
    sujet_produits = re.search(
        r"\bquels?\s+(?:produits?|articles?|medicaments?|references?)\b",
        texte)
    demande_quantite = any(mot in texte for mot in ("combien", "quantite"))
    return bool(sujet_produits and not demande_quantite)


def _est_reappro(texte: str) -> bool:
    """Question de réapprovisionnement (combien commander / réapprovisionner)."""
    if _reappro_etat_actuel(texte):
        return False
    return any(mot in texte for mot in (
        "commander", "reapprovisionner", "reapprovisionn",
        "quantite a commander", "besoin de commande", "combien commande",
        "combien commander", "quantite dois-je commander",
        "quelle quantite commander", "quantite faut-il commander",
        "combien dois-je prevoir", "dois-je prevoir pour le prochain mois",
    ))


def _est_chiffre_affaires(texte: str) -> bool:
    """Question sur le chiffre d'affaires FUTUR (sinon -> SQL).

    Une question sans marqueur de futur (« quel est le chiffre d'affaires
    d'aujourd'hui ? ») concerne l'état actuel : elle doit être traitée par
    le circuit SQL, pas par les prévisions.
    """
    if "chiffre d affaires" in texte or "chiffre d'affaires" in texte:
        return _a_marqueur_futur(texte) or any(mot in texte for mot in (
            "prevoir", "prevois", "prediction", "estimer", "estimation",
            "prevue", "attendre",
        ))
    if "generer" in texte and _a_marqueur_futur(texte):
        return True
    if "ca" in texte.split() and any(mot in texte for mot in (
        "prevoir", "prevois", "prediction", "estimer", "estimation",
        "prochain", "prochaine", "sera", "seront", "vont", "attendre",
    )):
        return True
    return False


def _est_marge(texte: str) -> bool:
    """Question sur la marge FUTURE (sinon -> SQL)."""
    if "marge" not in texte:
        return False
    return _a_marqueur_futur(texte) or any(mot in texte for mot in (
        "prevoir", "prevois", "prediction", "estimer", "estime",
        "estimation", "prevue", "attendre",
    ))


def _est_categorie(texte: str) -> bool:
    """Question sur les catégories à forte demande FUTURE (sinon -> SQL).

    « Quelles catégories sont les plus demandées ? » (état actuel) reste
    une question SQL ; seule une forme prédictive (futur, prévoir,
    privilégier, surveiller...) déclenche la Prediction.
    """
    if "categorie" not in texte and "categories" not in texte:
        return False
    return (_a_marqueur_futur(texte)
            or any(mot in texte for mot in (
                "prevoir", "prevois", "prevision", "estimation", "estime",
                "prevue", "privilegier", "surveiller", "vendra", "vendent",
            )))


def _est_risque_stock(texte: str) -> bool:
    """Question de risque de rupture / épuisement FUTUR du stock.

    "produits en rupture" (état actuel) n'est PAS concerné -> SQL ;
    "produits qui risquent d'être en rupture" (futur) -> Prediction.
    """
    if any(mot in texte for mot in MOTS_RISQUE_FUTUR):
        return True
    if "rupture" in texte:
        return _a_marqueur_futur(texte) or "risque" in texte
    return False


def _est_tendance(texte: str) -> bool:
    """Question sur l'évolution (augmentation / baisse) des ventes."""
    if not any(mot in texte for mot in MOTS_TENDANCE):
        return False
    return any(mot in texte for mot in ("vente", "ventes", "demande", "mois"))


def _est_demande_produits(texte: str) -> bool:
    """Question sur les PRODUITS les plus demandés (classement par produit).

    Nécessite un marqueur prédictif : « Quels produits seront les plus
    vendus ? » -> Prediction ; « Quels sont les produits les plus vendus ? »
    (état actuel) reste une question SQL.
    """
    if not any(phrase in texte for phrase in PHRASES_DEMANDE_PRODUITS):
        return False
    # « top » / « liste » sont des mots de présentation, pas des marqueurs
    # de futur : « Top 10 des produits les plus vendus » concerne l'état
    # actuel et reste au circuit SQL.
    return (_a_marqueur_futur(texte)
            or any(mot in texte for mot in (
                "prevoir", "prevois", "prevision", "estimation", "estime",
                "prevue", "prochainement", "donne", "plus grande",
            )))


def _detecter_periode(texte: str) -> dict:
    """Période demandée (dynamique, jamais de date codée en dur).

    Retourne {"type": ...} avec :
      - "jours" : horizon en jours explicite (« dans 3 jours », « dans les
        15 prochains jours ») — {"type": "jours", "jours": n} ;
      - "semaine_courante" / "semaine_prochaine" (7 jours) ;
      - "15j" (8-15 jours) / "30j" (16-30 jours) — formes en toutes lettres ;
      - sinon un horizon mensuel {"type": "mois", "periods": n,
        "garder": [indices]} (mois prochain, ce mois, n mois...).
    """

    m = re.search(r"\bdans\s+(?:les\s+)?(\d{1,2})\s+jours?\b", texte)
    if m:
        return {"type": "jours", "jours": int(m.group(1))}
    m = re.search(r"\b(\d{1,2})\s+prochains?\s+jours?\b", texte)
    if m:
        return {"type": "jours", "jours": int(m.group(1))}
    if "cette semaine" in texte:
        return {"type": "semaine_courante"}
    if "semaine prochaine" in texte or "prochaine semaine" in texte:
        return {"type": "semaine_prochaine"}
    if "quinze jours" in texte:
        return {"type": "15j"}
    if "trente jours" in texte:
        return {"type": "30j"}
    if "fin du mois" in texte:
        return {"type": "mois", "periods": 1, "garder": [0], "fin_mois": True}

    # Horizons mensuels (règles Étape 8 inchangées)
    if "ce mois-ci" in texte or "ce mois" in texte:
        return {"type": "mois", "periods": 1}
    if ("six prochains mois" in texte or "6 prochains mois" in texte
            or "6 mois" in texte):
        return {"type": "mois", "periods": 6}
    if ("douze prochains mois" in texte or "12 prochains mois" in texte
            or "12 mois" in texte or "annee prochaine" in texte):
        return {"type": "mois", "periods": 12}
    if ("trois prochains mois" in texte or "3 prochains mois" in texte
            or "3 mois" in texte or "trimestre" in texte):
        return {"type": "mois", "periods": 3}
    if ("deux prochains mois" in texte or "2 prochains mois" in texte
            or "2 mois" in texte):
        return {"type": "mois", "periods": 2}
    if "mois prochain" in texte or "prochain mois" in texte:
        return {"type": "mois", "periods": 2, "garder": [1]}
    return {"type": None, "periods": 3}


# « a été », « ont été », « a-t-elle été »… : participe passé du verbe
# être, pas la saison. Sans cette distinction, une question au passé comme
# « Quel a été le chiffre d'affaires aujourd'hui ? » était routée vers les
# prévisions saisonnières au lieu du circuit SQL.
_RE_VERBE_ETE = re.compile(
    r"\b(?:a|ont|ai|as|avons|avez|avait|avaient|aura|auront"
    r"|sera|seront|serait|seraient|ait|aient|soit|soient"
    r"|suis|est|etes|etais|etait|etaient|etre)"
    r"(?:\s*-\s*t\s*-\s*\w+)?\s+ete\b"
)


def _detecter_saison(texte: str):
    """Clé de saison demandée ("ete", "hiver", "printemps", "automne",
    "actuelle" pour la saison courante, "prochaine" pour la suivante)."""

    if "prochaine saison" in texte or "saison prochaine" in texte:
        return "prochaine"
    if "cette saison" in texte or "cette periode" in texte:
        return "actuelle"
    # Le mot « ete » précédé d'un auxiliaire est le verbe être, pas la saison.
    texte_saison = _RE_VERBE_ETE.sub(" ", texte)
    for cle, token in (("ete", "ete"), ("hiver", "hiver"),
                       ("printemps", "printemps"), ("automne", "automne")):
        if re.search(rf"\b{token}\b", texte_saison):
            return cle
    return None


def _detecter_nombre(texte: str):
    """Nombre demandé par l'utilisateur (« les 5 produits », « les 10 qui
    risquent »...). Retourne None si aucun nombre n'est mentionné."""

    for motif in (
        r"\b(?:les|des|le|la|top)\s*(\d{1,2})\s+(?:produits|produit|medicaments|medicament|articles|article)\b",
        r"\b(\d{1,2})\s+(?:produits|produit|medicaments|medicament|articles|article)\b",
    ):
        m = re.search(motif, texte)
        if m:
            return max(1, min(int(m.group(1)), 20))
    return None


# ----------------------------------------------------------------------
# Détection de produit
# ----------------------------------------------------------------------

# Tokens non distinctifs d'un nom de produit (dose, conditionnement...)
TOKENS_GENERIQUES = {
    "bte", "sachet", "pqt", "tube", "comprimes", "gel", "sirop", "spray",
    "creme", "lait", "solution", "ml", "mg", "mcg", "g", "spf",
    "x8", "x10", "x16", "x20", "x28", "x30", "x40", "x44", "x60", "x70",
    "48h", "5m", "2.4", "900g", "500ml", "200ml", "150ml", "100g",
    "75ml", "50ml", "250ml", "125ml", "500mg", "1000mg", "850mg",
    "75mcg", "10mg", "5mg", "400mg", "2.4%", "500", "1000", "900",
    "16", "30", "7", "8", "20", "28", "40", "44", "60", "70", "15",
    "10", "100", "4", "5", "48", "125", "150", "200", "250", "50", "75",
}

# Mots trop communs pour désigner un produit inconnu
MOTS_COMMUNS = {
    "mois", "semaine", "saison", "vente", "ventes", "chiffre", "stock",
    "produit", "produits", "annee", "jour", "jours", "trimestre",
    "budget", "besoin", "quantite", "demande", "prix", "client",
    "clients", "fournisseur", "fournisseurs", "commande", "commandes",
    "avenir", "futur", "future", "prochain", "prochaine", "prochains",
    "prochaines", "prediction", "predictions", "prevision", "previsions",
    "tendance", "activite", "resultat", "resultats", "hiver", "ete",
    "printemps", "automne", "medicament", "medicaments", "article",
    "articles", "reference", "references", "rupture", "surstock",
    "approvisionnement", "reapprovisionnement", "inventaire", "marque",
    "marges", "marge", "benefice", "chiffres", "categorie", "categories",
    "surveiller",
}

# Mots de liaison / trop courts pour désigner un produit inconnu
MOTS_LIASONS = {
    "de", "du", "des", "la", "le", "les", "un", "une", "au", "aux",
    "en", "et", "ou", "ce", "sa", "se", "son", "ses", "pour", "par",
    "sur", "avec", "dans", "sans", "vers", "chez", "que", "qui", "est",
    "sont", "cette", "ces", "mes", "tes", "nos", "vos", "mon", "ton",
}

_cache_produits = None


def _charger_produits() -> list:
    """Liste des produits (id, nom) depuis PostgreSQL, lecture seule."""
    global _cache_produits
    if _cache_produits is None:
        _cache_produits = execute_select_complet("SELECT id, nom FROM produits ORDER BY id")
    return _cache_produits


def _tokens_distinctifs(nom_normalise: str) -> list:
    """Tokens d'un nom de produit qui permettent de l'identifier."""
    tokens = nom_normalise.split()
    return [t for t in tokens
            if len(t) >= 4 and t not in TOKENS_GENERIQUES]


def _detecter_produits(texte: str) -> list:
    """Produits mentionnés dans la question (meilleures correspondances).

    Retourne une liste de {"id", "nom", "score"} triée par pertinence
    décroissante (jusqu'à 3). La correspondance se fait sur les tokens
    distinctifs : "Doliprane" correspond à "Doliprane Grippe 500mg" ;
    "effaclar" à "La Roche-Posay Effaclar Gel 200ml".
    """

    tokens_question = set(texte.split())
    if not tokens_question:
        return []

    resultats = []
    for ligne in _charger_produits():
        nom_norm = _normaliser(ligne["nom"])
        distinctifs = _tokens_distinctifs(nom_norm)
        if not distinctifs:
            continue
        nb = sum(1 for t in distinctifs if t in tokens_question)
        if nb > 0:
            resultats.append({
                "id": int(ligne["id"]),
                "nom": ligne["nom"],
                "score": (nb, len(nom_norm)),
            })

    resultats.sort(key=lambda r: r["score"], reverse=True)
    return resultats[:3]


def _termes_candidats(texte: str) -> list:
    """Termes précédés d'un mot qui introduit un produit.

    Priorité 1 : "produit Bidule", "médicament X", "article Y"...
    Priorité 2 : terme après un déterminant ("pour le Bidule", "du Bidule").
    """

    termes = []

    for m in re.finditer(
        r"\b(?:produit|medicament|article|reference|molecule|specialite)\s+"
        r"([a-z0-9]+)\b",
        texte,
    ):
        terme = m.group(1)
        if terme in MOTS_LIASONS or terme in MOTS_COMMUNS or terme in TOKENS_GENERIQUES:
            continue
        termes.append(terme)

    for m in re.finditer(
        r"\b(?:pour le|pour la|pour l|pour les|du|de la|de l|des|le|la|l)\s+"
        r"([a-z0-9]{4,})\b",
        texte,
    ):
        termes.append(m.group(1))

    return termes


def _terme_produit_possible(texte: str):
    """Terme candidat désignant un produit inconnu (None si trop commun)."""

    for terme in _termes_candidats(texte):
        if terme in MOTS_COMMUNS or terme in TOKENS_GENERIQUES:
            continue
        return terme
    return None


# ----------------------------------------------------------------------
# Horizon / saison / intentions (suite)
# ----------------------------------------------------------------------

SAISONS_ORDRE = ("hiver", "printemps", "ete", "automne")

LIBELLES_SAISONS = {
    "hiver": "Hiver (déc-fév)",
    "printemps": "Printemps (mars-mai)",
    "ete": "Été (juin-août)",
    "automne": "Automne (sept-nov)",
}


def _saison_suivante() -> str:
    """Saison qui suit la saison actuelle (calculée, jamais codée)."""
    cle = saison_courante()["cle"]
    index = SAISONS_ORDRE.index(cle) if cle in SAISONS_ORDRE else 0
    return SAISONS_ORDRE[(index + 1) % len(SAISONS_ORDRE)]


def _saison_resolue(saison=None) -> str:
    """Résout une clé de saison ("prochaine"/"actuelle"/None -> clé réelle)."""
    if saison == "prochaine":
        return _saison_suivante()
    if saison == "actuelle":
        return saison_courante()["cle"]
    if saison in SAISONS_ORDRE:
        return saison
    return saison_courante()["cle"]


# ----------------------------------------------------------------------
# Classificateur d'intention (table de routage)
# ----------------------------------------------------------------------

def classifier_intention(question: str) -> dict:
    """Classe une question prédictive en une intention précise.

    Retourne par exemple :
        {"intent": "product_demand", "texte": ..., "produits": [...],
         "periode": {...}, "saison": ..., "nombre": 5}
    ou None si la question ne relève d'aucune intention prédictive
    (dans ce cas elle reste au pipeline SQL du chatbot).

    Table de routage (ordre de priorité) :
        replenishment        -> quantités à commander
        revenue_forecast     -> chiffre d'affaires futur
        margin_forecast      -> marge future
        category_demand      -> catégories les plus demandées
        seasonal_demand      -> produits/catégories selon la saison
        stock_risk           -> produits qui risquent de manquer (futur)
        product_forecast     -> demande d'un produit précis
        sales_trend_forecast -> augmentation / baisse des ventes
        product_demand       -> produits les plus demandés
        global_sales_forecast-> ventes globales futures
    """

    texte = _normaliser(question)
    if not texte:
        return None

    # Factuel / passé : jamais routé vers les prévisions
    if any(mot in texte for mot in MOTS_EXCLUSIONS_SQL):
        return None

    base = {
        "texte": texte,
        "produits": _detecter_produits(texte),
        "periode": _detecter_periode(texte),
        "saison": _detecter_saison(texte),
        "nombre": _detecter_nombre(texte),
    }

    if _est_reappro(texte):
        return {"intent": "replenishment", **base}
    if _est_chiffre_affaires(texte):
        return {"intent": "revenue_forecast", **base}
    if _est_marge(texte):
        return {"intent": "margin_forecast", **base}
    if _est_categorie(texte):
        return {"intent": "category_demand", **base}
    if base["saison"] is not None:
        return {"intent": "seasonal_demand", **base}
    if _est_risque_stock(texte):
        return {"intent": "stock_risk", **base}
    if base["produits"] and any(mot in texte for mot in (
            "prevision", "prevoir", "prevois", "predict", "prevue",
            "demande", "demandes", "vendre", "vendra", "vendu",
            "estimation", "estime", "prochain", "prochaine", "sera",
            "seront", "vont", "manquer", "commander")):
        return {"intent": "product_forecast", **base}
    if _est_tendance(texte):
        return {"intent": "sales_trend_forecast", **base}
    if _est_demande_produits(texte):
        return {"intent": "product_demand", **base}
    if _a_marqueur_futur(texte) and any(mot in texte for mot in MOTS_METIER_PREVISIONNEL):
        return {"intent": "global_sales_forecast", **base}

    return None


def est_question_prediction(question: str) -> bool:
    """True si la question concerne une prévision (futur, risque, saison,
    réapprovisionnement, CA/marge, produits demandés).

    Détection locale, sans appel au LLM ni à PostgreSQL. Les questions
    factuelles (stock actuel, rupture du moment, péremption, livraison
    prévue, mois dernier...) ne sont pas concernées et continuent de
    passer par le SQL.
    """

    texte = _normaliser(question)

    if not texte:
        return False

    # Factuel / passé : jamais routé vers les prévisions
    if any(mot in texte for mot in MOTS_EXCLUSIONS_SQL):
        return False

    if classifier_intention(question) is not None:
        return True

    # Héritage Étape 8 : phrases et mots-clés Prediction
    if any(phrase in texte for phrase in PHRASES_PREDICTION_FORTES):
        return True
    if any(phrase in texte for phrase in PHRASES_SAISON):
        return True
    if any(phrase in texte for phrase in PHRASES_SEMAINE):
        return True
    if any(mot in texte for mot in MOTS_PREDICTION_FORTS):
        # « ...commander » sans quantité ni horizon = état actuel -> SQL
        if "commander" in texte and _reappro_etat_actuel(texte):
            return False
        return True
    if not _a_marqueur_futur(texte):
        return False
    return any(mot in texte for mot in MOTS_METIER_PREVISIONNEL)


# ----------------------------------------------------------------------
# Formatage (français, aucun détail technique)
# ----------------------------------------------------------------------

MOIS_FR = ["", "janvier", "février", "mars", "avril", "mai", "juin",
           "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


def _nb(valeur: float) -> str:
    """Entier arrondi au format français (4 551)."""
    return f"{int(round(valeur)):,}".replace(",", " ")


def _pct(valeur: float) -> str:
    """Pourcentage signé au format français (+3,2 %)."""
    return f"{valeur:+,.1f}".replace(".", ",") + " %"


def _pourcentage(valeur: float) -> str:
    """Pourcentage au format français (28,1 %)."""
    return f"{valeur:.1f}".replace(".", ",") + " %"


def _ratio(valeur: float) -> str:
    """Ratio au format français (×2,12)."""
    return f"{valeur:g}".replace(".", ",")


def _montant(valeur: float) -> str:
    """Montant DH au format français (12 450,00 DH)."""
    return f"{valeur:,.2f}".replace(",", " ").replace(".", ",") + " DH"


def _mois_fr(date_iso: str) -> str:
    """"2026-08-01" -> "août 2026"."""
    try:
        mois = int(date_iso[5:7])
        annee = date_iso[:4]
        return f"{MOIS_FR[mois]} {annee}"
    except (IndexError, ValueError):
        return date_iso


def _date_fr(date_iso: str) -> str:
    """"2026-08-07" -> "07/08/2026"."""
    try:
        return f"{date_iso[8:10]}/{date_iso[5:7]}/{date_iso[:4]}"
    except (IndexError, ValueError):
        return date_iso


# ----------------------------------------------------------------------
# Accès aux prévisions par produit (cache persistant, lecture seule)
# ----------------------------------------------------------------------

def _previsions_produits_disponibles():
    """Produits avec une prévision exploitable (qualité « disponible »)."""
    donnees = obtenir_previsions_produits()
    return [p for p in donnees.get("produits", [])
            if p.get("qualite") == "disponible" and p.get("forecast")]


def _index_demande(periode: dict) -> int:
    """Indice du mois demandé dans forecast[] (0 = mois courant, 1 = suivant)."""
    if periode and periode.get("type") == "mois" and periode.get("periods") == 1:
        return 0
    return 1


# ----------------------------------------------------------------------
# Réponses (déterministes, à partir des valeurs des services)
# ----------------------------------------------------------------------

def _reponse_globale(texte: str) -> str:
    """Prévision mensuelle globale (PredictionService).

    Une question à l'échelle du jour (« demain », « dans 3 jours ») reçoit
    l'estimation hebdomadaire avec une note honnête : les prévisions sont
    mensuelles, pas jour par jour.
    """

    periode = _detecter_periode(texte)

    if periode.get("type") in ("semaine_courante", "semaine_prochaine"):
        return _reponse_semaine(periode["type"] == "semaine_prochaine")
    if periode.get("type") == "jours":
        if periode.get("jours") == 7:
            return _reponse_semaine(True)
        return (_reponse_semaine(True)
                + "\nLes données ne permettent pas une estimation jour par jour : "
                "cette estimation couvre les 7 prochains jours.")
    if "demain" in texte:
        return (_reponse_semaine(True)
                + "\nLes données ne permettent pas une estimation jour par jour : "
                "cette estimation hebdomadaire couvre les 7 prochains jours.")

    service = get_service()
    try:
        resultat = service.predict(periods=periode.get("periods", 3))
    except (PredictionServiceError, ValueError) as e:
        raise RuntimeError(str(e)) from e

    forecast = resultat["forecast"]
    if periode.get("garder"):
        forecast = [forecast[i] for i in periode["garder"]]

    lignes = []
    for point in forecast[:6]:
        lignes.append(
            f"- {_mois_fr(point['date'])} : environ {_nb(point['prediction'])} "
            f"unités (fourchette estimée : {_nb(point['lower'])} – "
            f"{_nb(point['upper'])})"
        )
    if len(forecast) > 6:
        lignes.append(f"- … et {len(forecast) - 6} mois supplémentaires")

    suite = "\n".join(lignes)

    if len(forecast) == 1:
        point = forecast[0]
        return (
            f"Ventes estimées pour {_mois_fr(point['date'])} : environ "
            f"{_nb(point['prediction'])} unités (fourchette estimée : "
            f"{_nb(point['lower'])} – {_nb(point['upper'])})."
        )

    return f"Prévisions de ventes pour les prochains mois :\n{suite}"


def _reponse_semaine(prochaine: bool) -> str:
    """Estimation hebdomadaire (moyenne des dernières semaines complètes)."""

    est = estimation_hebdomadaire()
    if not est.get("disponible") or est.get("estimation_semaine") is None:
        raise RuntimeError("Estimation hebdomadaire indisponible")

    base = f"moyenne des {est['semaines_base']} dernières semaines complètes"
    if prochaine:
        reponse = (
            f"Pour la semaine prochaine, l'estimation est d'environ "
            f"{_nb(est['estimation_semaine'])} unités ({base})."
        )
    else:
        reponse = (
            f"Cette semaine, les ventes sont estimées à environ "
            f"{_nb(est['estimation_semaine'])} unités ({base}). "
            f"{_nb(est['observe_actuel'])} unité(s) déjà enregistrée(s) "
            f"cette semaine."
        )

    if est.get("date_max_donnees"):
        reponse += f"\nDernières ventes enregistrées : {_date_fr(est['date_max_donnees'])}."
    return reponse


def _reponse_produit(produits: list, periode=None) -> str:
    """Prévisions par produit (product_forecasting, cache persistant).

    Pour chaque produit : uniquement l'estimation du mois demandé selon la
    période de la question (« ce mois-ci » → mois courant, « mois prochain »
    → suivant, n mois → les n prochains mois) — aucune donnée hors sujet.
    """

    donnees = obtenir_previsions_produits()
    by_id = {p["id"]: p for p in donnees.get("produits", [])}

    type_periode = (periode or {}).get("type")
    if type_periode in ("jours", "semaine_courante", "semaine_prochaine"):
        # Prévisions mensuelles : la semaine demandée tombe dans le mois
        # courant (aucune estimation jour par jour) — on renvoie le mois
        # courant pour rester au plus proche de la question.
        garder = [0]
    elif type_periode == "mois" and periode.get("garder"):
        garder = periode["garder"]
    else:
        garder = [_index_demande(periode)]

    paragraphes = []
    for prod in produits[:3]:
        info = by_id.get(prod["id"])
        if not info or not info.get("forecast"):
            paragraphes.append(
                f"Produit : {prod['nom']}\n{MESSAGE_DONNEES_INSUFFISANTES}"
            )
            continue

        points = [info["forecast"][i] for i in garder
                  if i < len(info["forecast"])]
        if not points:
            paragraphes.append(
                f"Produit : {prod['nom']}\n{MESSAGE_DONNEES_INSUFFISANTES}"
            )
            continue

        lignes = [
            f"- {_mois_fr(point['date'])} : environ {_nb(point['prediction'])} "
            f"unités (fourchette estimée : {_nb(point['lower'])} – "
            f"{_nb(point['upper'])})"
            for point in points
        ]
        paragraphes.append(f"Pour {info['nom']} :\n" + "\n".join(lignes))

    return "\n\n".join(paragraphes)


def _reponse_produits_demandes(nombre, periode=None) -> str:
    """Produits dont la demande estimée est la plus élevée (classement).

    Classement par produit depuis les prévisions par produit
    (product_forecasting), mois demandé selon la période.
    """

    dispos = _previsions_produits_disponibles()
    if not dispos:
        return ("Les données disponibles ne permettent pas d'identifier "
                "les produits les plus demandés.")

    idx = _index_demande(periode)
    for p in dispos:
        p["_demande"] = p["forecast"][idx]["prediction"]
    dispos.sort(key=lambda p: p["_demande"], reverse=True)

    nb = nombre or 5
    top = dispos[:nb]
    lignes = [
        f"{i + 1}. {p['nom']} — environ {_nb(p['_demande'])} unités"
        for i, p in enumerate(top)
    ]
    mois = _mois_fr(top[0]["forecast"][idx]["date"])
    return (
        "Les produits dont la demande est estimée la plus élevée sont :\n"
        + "\n".join(lignes)
        + f"\nCette estimation concerne {mois}."
    )


def _reponse_categories_demandes(periode=None, saison=None) -> str:
    """Catégories les plus demandées.

    - Avec une saison : catégories historiquement en hausse pendant cette
      saison (seasonal_analysis, calculées depuis les données réelles) ;
    - sinon : agrégation des demandes par produit (forecast par produit)
      regroupées par catégorie pour le mois demandé.
    """

    if saison:
        cle = _saison_resolue(saison)
        produits = charger_moyennes_produit_par_saison()
        categories = categories_en_hausse_saison(cle, produits)
        if not categories:
            return ("Les données disponibles ne permettent pas d'identifier "
                    "des catégories particulièrement demandées "
                    f"pendant {LIBELLES_SAISONS[cle]}.")
        lignes = [
            f"{i + 1}. {c['categorie']} (×{_ratio(c['ratio'])})"
            for i, c in enumerate(categories[:5])
        ]
        return (
            f"Pendant la saison {LIBELLES_SAISONS[cle]}, les catégories "
            f"historiquement les plus demandées sont :\n" + "\n".join(lignes)
        )

    dispos = _previsions_produits_disponibles()
    if not dispos:
        return ("Les données disponibles ne permettent pas de faire cette "
                "analyse par catégorie.")

    idx = _index_demande(periode)
    par_categorie = {}
    for p in dispos:
        cle = p.get("categorie") or "Autres"
        par_categorie[cle] = par_categorie.get(cle, 0.0) \
            + p["forecast"][idx]["prediction"]
    classement = sorted(par_categorie.items(), key=lambda x: x[1], reverse=True)
    if not classement:
        return ("Les données disponibles ne permettent pas de faire cette "
                "analyse par catégorie.")

    lignes = [
        f"{i + 1}. {cle} — demande estimée : {_nb(valeur)} unités"
        for i, (cle, valeur) in enumerate(classement[:5])
    ]
    mois = _mois_fr(dispos[0]["forecast"][idx]["date"])
    return (
        f"Les catégories les plus demandées ({mois}) sont :\n"
        + "\n".join(lignes)
    )


def _fenetre_mensuelle(periode: dict):
    """Fenêtre (début, nombre de mois) d'un horizon mensuel.

    - « ce mois-ci » -> (0, 1) ; « mois prochain » -> (1, 1) ;
    - « 3 / 6 / 12 mois » -> (0, n) : le cumul couvre les n prochains mois.
    """
    if not periode or periode.get("type") != "mois":
        return 1, 1
    garder = periode.get("garder")
    if garder:
        return int(garder[0]), 1
    return 0, max(1, int(periode.get("periods") or 1))


def _reponse_chiffre_affaires(periode=None) -> str:
    """Chiffre d'affaires estimé : quantité prévue × prix de vente.

    Calculé uniquement si les prix de vente sont disponibles (ils le sont
    dans les données réelles) ; jamais de CA inventé. Un horizon multi-mois
    (« et pour 6 mois ? ») donne le cumul sur la fenêtre + le détail par
    mois (tableau affiché sous la réponse).
    """

    prix = {
        int(r["id"]): float(r["prix_vente"] or 0.0)
        for r in execute_select_complet("SELECT id, prix_vente FROM produits")
    }
    dispos = _previsions_produits_disponibles()
    if not dispos or not prix:
        return ("Les données disponibles ne permettent pas de calculer le "
                "chiffre d'affaires futur.")

    debut, nb_mois = _fenetre_mensuelle(periode)

    if nb_mois > 1:
        total = 0.0
        detail = []
        for k in range(debut, debut + nb_mois):
            sous_total = 0.0
            for p in dispos:
                if len(p["forecast"]) <= k:
                    continue
                pv = prix.get(p["id"])
                if pv:
                    sous_total += p["forecast"][k]["prediction"] * pv
            if sous_total > 0:
                total += sous_total
                detail.append({
                    "Mois": _mois_fr(dispos[0]["forecast"][k]["date"]),
                    "CA estimé": _montant(sous_total),
                })
        if total <= 0:
            return ("Les données disponibles ne permettent pas de calculer le "
                    "chiffre d'affaires futur.")
        _memoriser_tableau(detail)
        return (
            f"Le chiffre d'affaires estimé pour les {nb_mois} prochains mois "
            f"est d'environ {_montant(total)} "
            f"(quantités prévues × prix de vente). Détail par mois :\n"
            + "\n".join(f"- {d['Mois']} : {d['CA estimé']}" for d in detail)
        )

    idx = debut
    total = 0.0
    for p in dispos:
        pv = prix.get(p["id"])
        if pv:
            total += p["forecast"][idx]["prediction"] * pv
    if total <= 0:
        return ("Les données disponibles ne permettent pas de calculer le "
                "chiffre d'affaires futur.")

    mois = _mois_fr(dispos[0]["forecast"][idx]["date"])
    return (f"Le chiffre d'affaires estimé pour {mois} est d'environ "
            f"{_montant(total)} (quantités prévues × prix de vente).")


def _reponse_marge(periode=None) -> str:
    """Marge estimée : (prix de vente − coût) × quantités prévues.

    Calculée uniquement si les prix de vente et les coûts sont disponibles
    (ils le sont dans les données réelles) ; jamais de marge inventée.
    """

    prix = {
        int(r["id"]): (float(r["prix_vente"] or 0.0), float(r["prix_achat"] or 0.0))
        for r in execute_select_complet("SELECT id, prix_vente, prix_achat FROM produits")
    }
    dispos = _previsions_produits_disponibles()
    if not dispos or not prix:
        return ("Les données disponibles ne permettent pas de calculer la "
                "marge future.")

    debut, nb_mois = _fenetre_mensuelle(periode)

    if nb_mois > 1:
        total = 0.0
        detail = []
        for k in range(debut, debut + nb_mois):
            sous_total = 0.0
            for p in dispos:
                if len(p["forecast"]) <= k:
                    continue
                pv, pa = prix.get(p["id"], (0.0, 0.0))
                if pv > 0 and pa > 0:
                    sous_total += p["forecast"][k]["prediction"] * (pv - pa)
            if sous_total != 0:
                total += sous_total
                detail.append({
                    "Mois": _mois_fr(dispos[0]["forecast"][k]["date"]),
                    "Marge estimée": _montant(sous_total),
                })
        if total <= 0:
            return ("Les données disponibles ne permettent pas de calculer la "
                    "marge future.")
        _memoriser_tableau(detail)
        return (
            f"La marge estimée pour les {nb_mois} prochains mois est "
            f"d'environ {_montant(total)} (prix de vente − coût, appliqués "
            f"aux quantités prévues). Détail par mois :\n"
            + "\n".join(f"- {d['Mois']} : {d['Marge estimée']}" for d in detail)
        )

    idx = debut
    total = 0.0
    for p in dispos:
        pv, pa = prix.get(p["id"], (0.0, 0.0))
        if pv > 0 and pa > 0:
            total += p["forecast"][idx]["prediction"] * (pv - pa)
    if total <= 0:
        return ("Les données disponibles ne permettent pas de calculer la "
                "marge future.")

    mois = _mois_fr(dispos[0]["forecast"][idx]["date"])
    return (f"La marge estimée pour {mois} est d'environ {_montant(total)} "
            f"(prix de vente − coût, appliqués aux quantités prévues).")


def _reponse_tendance(periode=None) -> str:
    """Évolution des ventes : comparaison dynamique prévision vs passé."""

    service = get_service()
    try:
        resultat = service.predict(periods=3)
    except (PredictionServiceError, ValueError) as e:
        raise RuntimeError(str(e)) from e

    forecast = resultat["forecast"]
    idx = _index_demande(periode)
    cible = forecast[idx]

    dernier = service.dataset.iloc[-1]
    if not dernier["y"]:
        raise RuntimeError("Historique indisponible pour comparer")

    variation = (cible["prediction"] - float(dernier["y"])) \
        / float(dernier["y"]) * 100
    mois_reel = _mois_fr(str(dernier["ds"].to_period("M")))
    mois_estime = _mois_fr(cible["date"])

    if variation >= 0:
        tendance = (
            f"Les ventes estimées devraient augmenter d'environ "
            f"{_pourcentage(variation)} par rapport à {mois_reel}."
        )
    else:
        tendance = (
            f"Les ventes estimées devraient diminuer d'environ "
            f"{_pourcentage(abs(variation))} par rapport à {mois_reel}."
        )

    return (
        f"{tendance}\nEstimation pour {mois_estime} : environ "
        f"{_nb(cible['prediction'])} unités (fourchette estimée : "
        f"{_nb(cible['lower'])} – {_nb(cible['upper'])})."
    )


def _reponse_saison(texte: str, saison=None) -> str:
    """Analyse saisonnière orientée SAISON -> ce que demande la question.

    - Question sur les PRODUITS (« quels produits… en été ? ») : uniquement
      les produits les plus demandés de la saison ;
    - question sur les CATÉGORIES : uniquement les catégories ;
    - question générale ou relance (« et pour l'été ? ») : synthèse
      complète (moyenne mensuelle + catégories + produits).
    """

    cle = _saison_resolue(saison if saison is not None else _detecter_saison(texte))
    data = analyser_saisons()
    if not data.get("disponible"):
        raise RuntimeError("Analyse saisonnière indisponible")

    stats = data["saisons"].get(cle, {})
    if not stats:
        raise RuntimeError("Données saisonnières indisponibles")

    if saison == "prochaine" or (saison is None and _detecter_saison(texte) == "prochaine"):
        intro = f"Pour la saison prochaine ({LIBELLES_SAISONS[cle]}),"
    else:
        intro = f"Pendant la saison {LIBELLES_SAISONS[cle]},"

    texte_norm = _normaliser(texte)
    demande_produits = "produit" in texte_norm or "article" in texte_norm
    demande_categories = "categorie" in texte_norm

    produits = charger_moyennes_produit_par_saison()
    categories = categories_en_hausse_saison(cle, produits)
    en_hausse = (data.get("produits_en_hausse") or {}).get(cle, [])[:5]

    if demande_categories and not demande_produits:
        if not categories:
            return ("Les données disponibles ne permettent pas d'identifier "
                    f"des catégories particulièrement demandées "
                    f"pendant {LIBELLES_SAISONS[cle]}.")
        lignes = [
            f"{i + 1}. {c['categorie']} (×{_ratio(c['ratio'])})"
            for i, c in enumerate(categories[:5])
        ]
        return f"{intro} les catégories les plus demandées sont :\n" + "\n".join(lignes)

    if demande_produits and not demande_categories:
        if not en_hausse:
            return ("Les données disponibles ne permettent pas d'identifier "
                    f"des produits particulièrement demandés "
                    f"pendant {LIBELLES_SAISONS[cle]}.")
        lignes = [
            f"- {p['nom']} (×{_ratio(p['ratio'])})" for p in en_hausse
        ]
        return f"{intro} les produits les plus demandés sont :\n" + "\n".join(lignes)

    reponse = (
        f"{intro}\nVentes moyennes mensuelles d'environ "
        f"{_nb(stats['moyenne_mensuelle'])} unités, soit "
        f"{_pourcentage(stats['part_pct'])} des ventes annuelles."
    )

    if categories:
        lignes = [
            f"{i + 1}. {c['categorie']} (×{_ratio(c['ratio'])})"
            for i, c in enumerate(categories[:3])
        ]
        reponse += "\nCatégories les plus demandées :\n" + "\n".join(lignes)
    else:
        reponse += "\nAucune catégorie en hausse marquée pendant cette saison."

    if en_hausse:
        lignes = [
            f"- {p['nom']} (×{_ratio(p['ratio'])})" for p in en_hausse
        ]
        reponse += "\nProduits particulièrement demandés :\n" + "\n".join(lignes)
    else:
        reponse += "\nAucun produit en hausse marquée pendant cette saison."

    return reponse


# Horizons de risque (produits_a_surveiller) par période demandée
_LIMITES_HORIZON = {
    "semaine_courante": 7,
    "semaine_prochaine": 7,
    "15j": 15,
    "30j": 30,
    "mois": 30,
}

_TITRES_HORIZON = {
    "semaine_courante": "cette semaine",
    "semaine_prochaine": "dans les 7 prochains jours",
    "15j": "dans les 15 prochains jours",
    "30j": "dans les 30 prochains jours",
    "mois": "ce mois-ci",
}

_NIVEAUX_HORIZON = {"semaine": "Critique", "quinze_jours": "Élevé", "trente_jours": "À surveiller"}


def _ligne_risque(produit: dict, niveau: str) -> str:
    """Une ligne « Produit — risque estimé aujourd'hui / dans X jours »."""
    jours = produit.get("rupture_jours")
    if jours == 0:
        texte = "Risque estimé aujourd'hui"
    elif jours is not None:
        unite = "jour" if jours == 1 else "jours"
        texte = f"Risque estimé dans environ {jours} {unite}"
    else:
        texte = produit.get("rupture_text") or "Risque de rupture"
    return f"[{niveau}] {produit['nom']} — {texte}."


def _reponse_risque(produits: list, periode=None, nombre=None) -> str:
    """Risque de rupture futur, limité à l'horizon demandé.

    - Produit précis : évaluation du produit (stock_prediction +
      produits_a_risque_semaine) ;
    - horizon explicite (jours / semaine / 15 / 30 / mois) : produits
      retenus UNIQUEMENT si leur rupture estimée tombe dans la période
      demandée — jamais un horizon élargi par défaut ;
    - sinon : synthèse mensuelle (stock_prediction) + semaine courante.

    Aucune valeur n'est inventée : la sélection se fait sur les
    `rupture_jours` calculés par `produits_a_surveiller` (stock réel vs
    consommation récente), le calcul du risque n'est pas modifié.
    """

    if produits:
        return _reponse_risque_produit(produits[0])

    type_periode = (periode or {}).get("type")

    if type_periode == "jours":
        limite = max(1, min(int(periode.get("jours") or 7), 90))
    elif type_periode in _LIMITES_HORIZON:
        limite = _LIMITES_HORIZON[type_periode]
    else:
        limite = None

    if limite is not None:
        surveiller = produits_a_surveiller()
        items = []
        for cle in ("semaine", "quinze_jours", "trente_jours"):
            for p in surveiller.get(cle, []):
                jours = p.get("rupture_jours")
                if jours is None:
                    # Stock sous seuil sans consommation mesurée : risque
                    # signalé cette semaine, hors d'un horizon plus court.
                    if limite < 7:
                        continue
                    items.append({**p, "_niveau": _NIVEAUX_HORIZON[cle]})
                elif jours <= limite:
                    items.append({**p, "_niveau": _NIVEAUX_HORIZON[cle]})
        if not items:
            return (f"Aucun produit ne présente de risque de rupture "
                    f"{_TITRES_HORIZON.get(type_periode, f'dans les {limite} prochains jours')}, "
                    f"sur la base du stock et des ventes récentes.")

        items.sort(key=lambda p: (p.get("rupture_jours") is None,
                                  p.get("rupture_jours") or 0))
        nb = nombre or 10
        retenus = items[:nb]
        _memoriser_tableau([
            {
                "Produit": p.get("nom"),
                "Rupture estimée": (
                    "aujourd'hui" if p.get("rupture_jours") == 0
                    else f"dans ~{p.get('rupture_jours')} jours"
                    if p.get("rupture_jours") is not None
                    else (p.get("rupture_text") or "risque de rupture")
                ),
                "Niveau de risque": p["_niveau"],
            }
            for p in retenus
        ])
        lignes = [_ligne_risque(p, p["_niveau"]) for p in retenus]
        titre = _TITRES_HORIZON.get(type_periode,
                                    f"dans les {limite} prochains jours")
        return (f"Voici les produits qui présentent un risque de rupture "
                f"{titre} :\n" + "\n".join(lignes))

    # Synthèse mensuelle (comportement Étape 8 conservé)
    anal = analyser_stock(obtenir_previsions_produits())
    resume = anal["resume"]
    reponse = (
        f"Sur la base du stock actuel et de la demande prévue du mois : "
        f"{resume['rupture']} produit(s) en risque de rupture, "
        f"{resume['faible']} en stock faible, "
        f"{resume['suffisant']} suffisants."
    )

    semaine = produits_a_risque_semaine()
    concernes = semaine.get("produits", [])[:3]
    if concernes:
        _memoriser_tableau([
            {
                "Produit": p.get("nom"),
                "Rupture estimée": (
                    "aujourd'hui" if p.get("rupture_jours") == 0
                    else f"dans ~{p.get('rupture_jours')} jours"
                    if p.get("rupture_jours") is not None
                    else (p.get("rupture_text") or "risque de rupture")
                ),
                "Niveau de risque": _NIVEAUX_HORIZON["semaine"],
            }
            for p in concernes
        ])
        lignes = [_ligne_risque(p, _NIVEAUX_HORIZON["semaine"]) for p in concernes]
        reponse += "\nCette semaine :\n" + "\n".join(lignes)
    else:
        reponse += ("\nAucun produit ne devrait s'épuiser cette semaine, "
                    "sur la base des ventes récentes.")

    return reponse


def _reponse_risque_produit(prod: dict, anal: dict = None, semaine: dict = None) -> str:
    """Risque de rupture d'un produit précis (ex. « quand le stock va finir »)."""

    if anal is None:
        anal = analyser_stock(obtenir_previsions_produits())
    if semaine is None:
        semaine = produits_a_risque_semaine()

    info = next((r for r in anal["produits"] if r["id"] == prod["id"]), None)
    hebdo = next((r for r in semaine.get("produits", []) if r["id"] == prod["id"]), None)

    stock = info["stock"] if info else None
    demande = info["demande_prevue"] if info else None
    besoin = info["besoin_reappro"] if info else 0

    if hebdo and hebdo.get("rupture_jours") is not None:
        jours = hebdo["rupture_jours"]
        unite = "jour" if jours == 1 else "jours"
        rupture = f"risque estimé de rupture dans environ {jours} {unite}"
    elif hebdo:
        rupture = hebdo["rupture_text"].lower()
    elif demande:
        if stock is not None and stock <= 0:
            rupture = "déjà épuisé (stock à 0)"
        elif stock is not None and demande > 0:
            jours = math.ceil(stock / (demande / 30))
            unite = "jour" if jours == 1 else "jours"
            rupture = f"risque estimé de rupture dans environ {jours} {unite}"
        else:
            rupture = "risque estimé de rupture ce mois"
    else:
        rupture = "risque estimé de rupture"

    detail_stock = f"stock actuel {stock} unités" if stock is not None else "stock actuel inconnu"
    detail_demande = (
        f"demande prévue ≈ {_nb(demande)} unités ce mois"
        if demande is not None else "demande prévue indisponible"
    )

    return (
        f"{prod['nom']} : {detail_stock}, {detail_demande} → {rupture}.\n"
        f"Besoin estimé : {besoin} unités."
    )


def _reponse_reappro(produits: list, periode=None) -> str:
    """Quantités à réapprovisionner pour la période demandée (mois prochain
    par défaut), présentées comme une ESTIMATION (jamais un ordre).

    Besoin = max(0, demande prévue du mois cible − stock actuel), calculé
    depuis les prévisions par produit (product_forecasting) et le stock
    réel (PostgreSQL) — aucune valeur inventée. Le mois cible suit la
    question (« ce mois-ci » → mois courant, « mois prochain » → suivant).
    """

    idx = _index_demande(periode)
    if (periode or {}).get("type") in ("jours", "semaine_courante",
                                       "semaine_prochaine"):
        # La semaine demandée tombe dans le mois courant (pas d'estimation
        # jour par jour) : la demande de référence est celle du mois courant.
        idx = 0
    donnees = obtenir_previsions_produits()
    by_id = {p["id"]: p for p in donnees.get("produits", [])}
    stocks = charger_stocks()

    cible = "mois prochain"
    for p in donnees.get("produits", []):
        if p.get("forecast") and len(p["forecast"]) > idx:
            cible = _mois_fr(p["forecast"][idx]["date"])
            break

    def _besoin_produit(pid: int):
        info = by_id.get(pid)
        if info is None or not info.get("forecast") or len(info["forecast"]) <= idx:
            return None
        stock = int(stocks.get(pid, {}).get("stock") or 0)
        demande = round(info["forecast"][idx]["prediction"])
        return max(0, demande - stock), demande, stock

    if produits:
        pid = produits[0]["id"]
        info = by_id.get(pid)
        if info is None or not info.get("forecast") or len(info["forecast"]) <= idx:
            return f"Produit : {produits[0]['nom']}\n{MESSAGE_PRODUIT_INTROUVABLE}"
        besoin, demande, stock = _besoin_produit(pid)
        if besoin <= 0:
            return (
                f"Aucun besoin de réapprovisionnement estimé pour "
                f"{info['nom']} pour {cible} : le stock ({stock}) couvre la "
                f"demande prévue ({_nb(demande)} unités)."
            )
        return (
            f"{info['nom']} — Besoin estimé : {besoin} unités "
            f"(stock actuel {stock}, demande prévue ≈ {_nb(demande)} unités "
            f"pour {cible}).\n"
            f"Une commande d'environ {besoin} unités pourrait couvrir la "
            f"demande estimée."
        )

    a_commander = []
    for pid, s in stocks.items():
        info = by_id.get(pid)
        if info is None or not info.get("forecast") or len(info["forecast"]) <= idx:
            continue
        stock = int(s.get("stock") or 0)
        demande = round(info["forecast"][idx]["prediction"])
        besoin = max(0, demande - stock)
        if besoin > 0:
            a_commander.append({
                "nom": info["nom"],
                "besoin": besoin,
                "stock": stock,
                "demande": demande,
                "prix_achat": float(s.get("prix_achat") or 0.0),
            })
    if not a_commander:
        return (
            f"Aucun besoin de réapprovisionnement estimé pour {cible} : "
            "les stocks couvrent la demande prévue."
        )

    a_commander.sort(key=lambda r: r["besoin"], reverse=True)
    _memoriser_tableau([
        {
            "Produit": r["nom"],
            "Stock actuel": r["stock"],
            "Demande prévue": r["demande"],
            "Besoin estimé (unités)": r["besoin"],
        }
        for r in a_commander[:10]
    ])
    budget = sum(r["besoin"] * r["prix_achat"] for r in a_commander)
    lignes = [
        f"- {r['nom']} : Besoin estimé : {r['besoin']} unités "
        f"(stock {r['stock']}, demande prévue ≈ {_nb(r['demande'])})"
        for r in a_commander[:5]
    ]
    return (
        f"Réapprovisionnement estimé pour {cible} :\n"
        + "\n".join(lignes)
        + f"\nBudget de réapprovisionnement estimé : {_montant(budget)}."
    )


# ----------------------------------------------------------------------
# Rupture ACTUELLE (état du stock maintenant, réponse déterministe)
# ----------------------------------------------------------------------

_RUPTURE_MOTS = ("rupture",)

def est_question_rupture_actuelle(question: str) -> bool:
    """True si la question porte sur l'état ACTUEL de rupture / épuisement.

    « Quels produits sont en rupture de stock ? », « quels produits sont
    épuisés ? » -> réponse déterministe (produits dont le stock est à 0).
    Les formes FUTURES (« qui risquent d'être en rupture », « seront en
    rupture », « vont s'épuiser »...) ne sont PAS concernées -> Prediction.
    """

    texte = _normaliser(question)
    if not texte:
        return False

    # Sujet obligatoire : produits / stock / articles / médicaments
    if not any(mot in texte for mot in (
            "produit", "produits", "stock", "article", "articles",
            "medicament", "medicaments", "reference", "references")):
        return False

    # Marqueur de rupture ou d'épuisement (forme d'état, pas le verbe futur)
    if any(mot in texte for mot in _RUPTURE_MOTS):
        pass
    elif not re.search(r"\bepuise(?:s|e|es)?\b", texte):
        return False

    # Formes futures / risque estimé : laissées à la Prediction
    if _a_marqueur_futur(texte):
        return False
    if any(mot in texte for mot in (
            "risque", "risquent", "risquer", "risquera",
            "manquer", "manquera", "manqueront", "surveiller")):
        return False

    return True


def produits_en_rupture():
    """Lignes brutes des produits actuellement en rupture (quantite_stock
    <= 0), triées par nom : [{"nom": ...}, ...]. Sert à la fois au texte
    de réponse et à l'affichage structuré (tableau) côté interface."""
    return execute_select_complet(
        "SELECT nom FROM produits WHERE quantite_stock <= 0 ORDER BY nom"
    )


def reponse_rupture_actuelle(question: str, lignes=None) -> str:
    """Produits actuellement en rupture (quantite_stock <= 0), noms seuls.

    Réponse minimale : la liste des produits épuisés — aucune autre donnée
    (aucune quantité, aucun produit encore en stock). Les noms sont aussi
    disponibles sous forme structurée via produits_en_rupture() pour
    l'affichage en tableau côté interface.

    `lignes` : résultats déjà récupérés par l'appelant (évite une seconde
    requête identique dans le même tour de chatbot) ; chargés ici sinon.
    """

    texte = _normaliser(question)
    if lignes is None:
        lignes = produits_en_rupture()
    if not lignes:
        return "Aucun produit n'est actuellement en rupture de stock."

    noms = [r["nom"] for r in lignes]
    if "combien" in texte:
        return (
            f"{len(noms)} produit(s) sont actuellement en rupture de stock : "
            + ", ".join(noms) + "."
        )
    return (
        "Les produits actuellement en rupture de stock sont :\n"
        + "\n".join(f"- {nom}" for nom in noms)
    )


# ----------------------------------------------------------------------
# Routage principal (table de routage)
# ----------------------------------------------------------------------

_REPONSES_INTENTIONS = {
    "replenishment": lambda c, q: _reponse_reappro(c["produits"], c["periode"]),
    "revenue_forecast": lambda c, q: _reponse_chiffre_affaires(c["periode"]),
    "margin_forecast": lambda c, q: _reponse_marge(c["periode"]),
    "category_demand": lambda c, q: _reponse_categories_demandes(
        c["periode"], c["saison"]),
    "seasonal_demand": lambda c, q: _reponse_saison(q, c["saison"]),
    "stock_risk": lambda c, q: _reponse_risque(
        c["produits"], c["periode"], c["nombre"]),
    "product_forecast": lambda c, q: _reponse_produit(c["produits"], c["periode"]),
    "sales_trend_forecast": lambda c, q: _reponse_tendance(c["periode"]),
    "product_demand": lambda c, q: _reponse_produits_demandes(
        c["nombre"], c["periode"]),
    "global_sales_forecast": lambda c, q: _reponse_globale(q),
}


def traiter_question_prediction(question: str, contexte: str = None) -> dict:
    """Répond à une question Prediction avec les services existants.

    `contexte` : question prédictive précédente (facultatif). Si la
    question courante est trop vague (« Et pour l'été ? »), l'intention
    est retrouvée en combinant la question avec le contexte.

    Retourne le même format que `ask()` : {"question", "answer",
    "results": [], "sql": "PREDICTION"} ou {"error": ...} en cas d'échec
    (jamais de traceback).
    """

    try:
        intention = classifier_intention(question)

        # Relance contextuelle : question vague + contexte prédictif précédent
        if intention is None and contexte:
            intention = classifier_intention(f"{contexte} {question}")
            if intention is not None:
                # La relance peut préciser une période ou une saison
                relance = _normaliser(question)
                saison = _detecter_saison(relance)
                if saison is not None:
                    intention["saison"] = saison
                periode = _detecter_periode(relance)
                if relance and (periode.get("type") != "mois"
                                or periode.get("periods", 1) > 1
                                or periode.get("garder")):
                    # Relance qui précise un horizon (« et pour 6 mois ? »),
                    # une saison ou un découpage : on l'applique. Un simple
                    # « mois » isolé ne écrase pas le contexte précédent.
                    intention["periode"] = periode
                if intention["intent"] == "global_sales_forecast":
                    intention["intent"] = intention.get("intent_sous_jacent") \
                        or intention["intent"]

        # Parcours hérité (aucune intention précise détectée)
        if intention is None:
            texte = _normaliser(question)

            if _est_reappro(texte):
                intention = {"intent": "replenishment", "produits": _detecter_produits(texte)}
            elif _est_risque_stock(texte):
                intention = {"intent": "stock_risk", "produits": _detecter_produits(texte)}
            elif _detecter_saison(texte) is not None:
                intention = {"intent": "seasonal_demand", "saison": _detecter_saison(texte)}
            elif any(phrase in texte for phrase in PHRASES_SEMAINE):
                return {
                    "question": question,
                    "answer": _reponse_semaine(
                        "semaine prochaine" in texte or "prochaine semaine" in texte
                    ),
                    "results": [],
                    "sql": SQL_MARQUEUR_PREDICTION,
                }
            elif _detecter_produits(texte) and any(mot in texte for mot in (
                "prevision", "prevoir", "prevois", "predict", "prevue",
                "demande", "demandes", "vendre", "vendra", "vendu",
                "estimation", "estime", "prochain", "prochaine", "sera",
                "seront", "vont", "manquer", "commander",
            )):
                intention = {"intent": "product_forecast", "produits": _detecter_produits(texte)}
            elif _terme_produit_possible(texte) is not None:
                return {
                    "question": question,
                    "answer": MESSAGE_PRODUIT_INTROUVABLE,
                    "results": [],
                    "sql": SQL_MARQUEUR_PREDICTION,
                }
            else:
                intention = {"intent": "global_sales_forecast"}

        intent = intention["intent"]
        if intent not in _REPONSES_INTENTIONS:
            return {
                "question": question,
                "answer": _reponse_globale(question),
                "results": [],
                "sql": SQL_MARQUEUR_PREDICTION,
            }

        _memoriser_tableau(None)
        reponse = _REPONSES_INTENTIONS[intent](intention, question)
        return {
            "question": question,
            "answer": reponse,
            "results": _TABLEAU_DERNIER or [],
            "sql": SQL_MARQUEUR_PREDICTION,
            "intent": intent,
        }

    except Exception as e:
        print(f"[CHAT] Erreur prédiction : {type(e).__name__}: {e}")
        return {
            "question": question,
            "error": MESSAGE_PREVISION_IMPOSSIBLE,
            "sql": SQL_MARQUEUR_PREDICTION,
        }


if __name__ == "__main__":
    questions = [
        "Quelles seront les ventes le mois prochain ?",
        "Quels produits seront les plus demandés ?",
        "Quels produits seront les plus demandés cet été ?",
        "Quels produits risquent d'être en rupture la semaine prochaine ?",
        "Quels produits risquent de manquer dans 15 jours ?",
        "Quelle quantité dois-je commander pour le mois prochain ?",
        "Quelle sera la demande du Doliprane le mois prochain ?",
        "Prévois le chiffre d'affaires du mois prochain.",
        "Quelle sera la marge du mois prochain ?",
        "Les ventes vont-elles augmenter le mois prochain ?",
        "Quelles catégories seront les plus demandées ?",
        "Donne-moi les 3 produits les plus demandés.",
        "Et pour l'été ?",
    ]
    for q in questions:
        resultat = traiter_question_prediction(q)
        print(f"\nQ : {q}\nI : {resultat.get('intent')}\n"
              f"R : {resultat.get('answer') or resultat.get('error')}")