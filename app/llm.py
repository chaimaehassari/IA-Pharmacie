"""
Module de génération de requêtes SQL à partir de questions en langage naturel.
Utilise l'API Groq (gratuite) avec un modèle Llama open-source.
"""

import json
import os
import re
import sys
import time
import unicodedata
from datetime import date, datetime
from decimal import Decimal
from groq import Groq
from dotenv import load_dotenv

# La console Windows (cp1252) ne sait pas afficher certains caractères
# produits par le modèle (ex. espace fine \u202f dans les prix) ; un simple
# print() lèverait UnicodeEncodeError et ferait échouer une question valide.
try:
    sys.stdout.reconfigure(errors="replace")
    sys.stderr.reconfigure(errors="replace")
except (AttributeError, ValueError, OSError):
    pass

try:
    from .database import execute_select, save_historique
except ImportError:
    from database import execute_select, save_historique

try:
    from .chatbot_prediction import (
        est_question_prediction,
        traiter_question_prediction,
        est_question_rupture_actuelle,
        reponse_rupture_actuelle,
    )
except ImportError:
    from chatbot_prediction import (
        est_question_prediction,
        traiter_question_prediction,
        est_question_rupture_actuelle,
        reponse_rupture_actuelle,
        produits_en_rupture,
    )

load_dotenv()

# Client créé paresseusement au premier appel : une clé API absente ou
# invalide ne doit pas empêcher l'application de démarrer (les autres
# fonctionnalités — dashboard, analytics, notifications — n'utilisent pas
# le LLM).
_client = None


def _get_client():
    global _client
    if _client is None:
        _client = Groq(api_key=os.getenv("GROQ_API_KEY"))
    return _client

# Modèles disponibles sur le compte (liste vérifiée via /models), par ordre
# de préférence. Chaque modèle a SON propre quota journalier (TPD) : quand
# le quota d'un modèle est épuisé (429), le suivant prend le relais
# automatiquement pour que le chat ne soit jamais interrompu.
# - gpt-oss-120b : principal, meilleure qualité (raisonnement "low" : sans ça
#   le modèle réfléchit longuement avant de répondre, ce qui est la première
#   cause de lenteur, et consomme inutilement le quota journalier).
# - gpt-oss-20b : premier repli.
# - qwen3.6-27b : deuxième repli (raisonnement désactivé : il consommerait
#   le budget max_tokens et produirait des réponses tronquées).
# - gpt-oss-safeguard-20b : dernier repli avant échec (dérivé de gpt-oss-20b).
# NB : groq/compound et groq/compound-mini partagent le quota de gpt-oss-120b
# (routage interne) : ils ne servent à rien comme replis.
CHAIN_MODELS = (
    ("openai/gpt-oss-120b", {"reasoning_effort": "low"}),
    ("openai/gpt-oss-20b", {"reasoning_effort": "low"}),
    ("qwen/qwen3.6-27b", {"reasoning_effort": "none"}),
    ("openai/gpt-oss-safeguard-20b", {}),
)

# Cache d'épuisement : {modèle: instant (time.monotonic) jusqu'auquel ne pas
# le retester}. Sans ce cache, CHAQUE question payait 2 allers-retours HTTP
# en 429 avant d'atteindre un modèle disponible — latence purement perdue.
_epuises_jusqua = {}

# Repli si Groq n'envoie pas d'en-tête Retry-After exploitable : les quotas
# journaliers (TPD) se renouvellent au changement de jour UTC ; un cooldown
# court permet de retenter tôt sans pénaliser chaque question.
_COOLDOWN_DEFAUT_S = 90.0


def _retry_after_secondes(e) -> float:
    """Secondes d'attente indiquées par Groq (en-tête Retry-After), sinon 0."""
    try:
        headers = getattr(e, "headers", None)
        if not headers and hasattr(e, "response"):
            headers = getattr(e.response, "headers", None)
        if headers:
            valeur = headers.get("retry-after")
            if valeur is not None:
                return max(1.0, float(valeur))
    except (TypeError, ValueError, AttributeError):
        pass
    return 0.0


def _appel_llm(messages: list, temperature: float, max_tokens: int):
    """Appel au premier modèle disponible de CHAIN_MODELS ; si le quota
    journalier d'un modèle est épuisé (erreur 429), le modèle suivant prend
    le relais automatiquement et le modèle épuisé est mis en cache (Retry-After
    ou cooldown court) pour ne plus être retesté à chaque question. Si tous
    les modèles sont épuisés, une erreur claire est levée."""
    derniere_erreur = None
    for i, (model, extra) in enumerate(CHAIN_MODELS):
        maintenant = time.monotonic()
        if maintenant < _epuises_jusqua.get(model, 0.0):
            reste = _epuises_jusqua[model] - maintenant
            # --- DEBUG temporaire (diagnostic quota) ---
            print(f"[LLM][DEBUG] {model} ignore (429 en cache, encore {reste:.0f}s)")
            continue
        # --- DEBUG temporaire (diagnostic quota) ---
        print(f"[LLM][DEBUG] Tentative modele {i + 1}/{len(CHAIN_MODELS)} : {model} "
              f"(params supl. : {extra or 'aucun'})")
        debut = time.perf_counter()
        try:
            reponse = _get_client().chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                **extra,
            )
            contenu = (reponse.choices[0].message.content or "")
            print(f"[LLM][DEBUG] SUCCES {model} en "
                  f"{time.perf_counter() - debut:.2f}s -> "
                  f"{len(contenu)} caractere(s), debut={contenu[:60]!r}")
            return reponse
        except Exception as e:
            duree = time.perf_counter() - debut
            code = getattr(e, "status_code", None)
            if code != 429:
                # --- DEBUG temporaire ---
                print(f"[LLM][DEBUG] ECHEC NON-429 {model} apres {duree:.2f}s "
                      f"({type(e).__name__}, code={code}) -> exception relancee")
                raise
            derniere_erreur = e
            attente = _retry_after_secondes(e) or _COOLDOWN_DEFAUT_S
            _epuises_jusqua[model] = time.monotonic() + attente
            suivant = CHAIN_MODELS[i + 1][0] if i + 1 < len(CHAIN_MODELS) else None
            # --- DEBUG temporaire ---
            print(f"[LLM][DEBUG] 429 sur {model} apres {duree:.2f}s -> "
                  f"cache {attente:.0f}s, "
                  f"{'passage au modele suivant : ' + suivant if suivant else 'DERNIER modele de la chaine, plus aucun repli'}")
            if suivant is None:
                print(f"[CHAT] Quota {model} épuisé aussi (429)")
            else:
                print(f"[CHAT] Quota {model} épuisé (429) -> repli {suivant}")
    # --- DEBUG temporaire ---
    print("[LLM][DEBUG] TOUS les modeles ont retourne 429 -> QUOTA_IA_EPUISE")
    raise RuntimeError("QUOTA_IA_EPUISE") from derniere_erreur

# Le schéma est donné en contexte au modèle pour qu'il génère du SQL correct.
SCHEMA = """
Tables disponibles dans pharmacie_db (PostgreSQL) :

fournisseurs(id, nom, telephone, email)
produits(id, nom, categorie, fournisseur_id, prix_achat, prix_vente, quantite_stock, seuil_alerte, date_peremption)
ventes(id, produit_id, date_vente, quantite, prix_unitaire_vente)
commandes(id, fournisseur_id, produit_id, quantite, date_commande, date_livraison_prevue, statut)
predictions(id, produit_id, type, valeur_predite, date_prediction, periode_cible)
utilisateurs(id, nom, email, mot_de_passe_hash, role)
historique_requetes(id, utilisateur_id, question_nl, sql_genere, reponse_nl, resultat_json, date_requete, statut_validation)
"""

SYSTEM_PROMPT = f"""Tu es un generateur de requetes SQL PostgreSQL pour une pharmacie.
{SCHEMA}

Regles metier a respecter absolument :
- "rupture de stock" ou "produits en rupture" = quantite_stock <= 0 (produits TOTALEMENT epuises, PAS ceux encore en stock)
- "produits a commander" / "a reapprovisionner" / "doivent etre commandes" (sans horizon futur) = quantite_stock <= seuil_alerte
- "surstock" = quantite_stock tres superieur au seuil_alerte (par exemple > seuil_alerte * 3)
- "expire bientot" / "proche de la peremption" = date_peremption dans les 30 prochains jours a partir d'aujourd'hui
- "aujourd'hui" = date_vente::date = CURRENT_DATE
- "ce mois-ci" / "le mois dernier" = utiliser date_trunc('month', ...)
- Le chiffre d'affaires = SUM(quantite * prix_unitaire_vente) dans la table ventes
- La marge = SUM(quantite * (prix_unitaire_vente - prix_achat)) en joignant ventes et produits
- Pour chercher un produit par son nom mentionne dans la question (ex: "Doliprane"), utilise TOUJOURS une recherche partielle insensible a la casse : nom ILIKE '%terme%' et jamais une egalite stricte (=)

Regles techniques STRICTES :
- Reponds UNIQUEMENT avec la requete SQL, sans aucune explication, sans markdown, sans balises de code.
- La requete doit etre un SELECT uniquement. Jamais de INSERT, UPDATE, DELETE, DROP.
- La table des comptes utilisateurs (utilisateurs) ainsi que le catalogue
  systeme (information_schema, pg_catalog, tables pg_*) sont INTERDITS :
  n'ecris jamais une requete qui les concerne.
- Utilise EXACTEMENT les noms de tables et colonnes ci-dessus, aucun autre nom n'existe.
- Termine toujours la requete par un point-virgule.
- Si la question de l'utilisateur ne concerne PAS le domaine de la pharmacie
  (produits, stock, ventes, chiffre d'affaires, commandes, fournisseurs, clients,
  peremption, predictions) — par exemple une question de culture generale, de
  politique ou de bavardage — reponds UNIQUEMENT avec le mot : HORS_DOMAINE

Regles de langue :
- Reponds uniquement en francais.
- Ne jamais utiliser de mots anglais dans la reponse.
- Ecris les dates au format francais (ex : 28/07/2026 ou 28 juillet 2026).

Regles de selection des colonnes :
- JAMAIS de SELECT * : selectionne uniquement les colonnes necessaires pour repondre a la question.
- N'inclus jamais de colonnes inutiles comme id ou fournisseur_id, sauf si la question les demande explicitement.
- N'ajoute jamais de filtre, de periode ou de colonne qui n'est pas demande(e) dans la question.
- Exemples :
  * Question sur le stock -> SELECT nom, quantite_stock
  * Question sur les prix -> SELECT nom, prix_vente
  * Question sur la peremption -> SELECT nom, date_peremption
  * Question sur la categorie -> SELECT nom, categorie
  * Question "produits en rupture" -> SELECT nom (uniquement les noms, sauf si les quantites sont demandees)
"""


# ----------------------------------------------------------------------
# Validation des messages avant tout appel au LLM
# ----------------------------------------------------------------------

# Message affiché quand le texte saisi n'est pas une question métier
MESSAGE_QUESTION_ATTENDUE = (
    "Je suis l'Assistant IA Pharmacie. Veuillez poser une question concernant "
    "les produits, le stock, les ventes, les commandes, les fournisseurs ou les prédictions."
)

# Message affiché quand la question est hors du domaine de la pharmacie
MESSAGE_HORS_DOMAINE = (
    "Cette question ne concerne pas le domaine de la pharmacie. "
    "Je peux vous renseigner sur les produits, le stock, les ventes, "
    "les commandes, les fournisseurs ou les prédictions."
)

# Message affiché quand aucune requête SQL valide n'a pu être générée
MESSAGE_SQL_INVALIDE = (
    "Je n'ai pas réussi à générer une requête valide pour votre question. "
    "Veuillez reformuler votre demande."
)

# Message affiché quand le SQL est valide mais que la réponse naturelle
# n'a pas pu être générée (ou que tous les modèles IA ont atteint leur quota)
MESSAGE_REPONSE_ECHEC = (
    "La requête a bien été exécutée, mais je n'ai pas pu rédiger la réponse "
    "(quota IA momentanément épuisé). Réessayez dans quelques instants."
)

# Mots de salutation / politesse / bavardage : une question composée uniquement
# de ces mots n'est pas une question métier.
MOTS_NON_METIER = {
    # Salutations
    "salut", "bonjour", "bonsoir", "bonne", "nuit", "hello", "hi", "hey",
    "yo", "coucou", "cc", "wsh", "salam", "salem", "bjr", "bnj", "bsr",
    "hallo", "slt", "hii", "salutations",
    # Politesse, remerciements, confirmations
    "merci", "thanks", "thank", "ok", "okay", "okok", "daccord", "dacc",
    "dac", "super", "parfait", "nickel", "cool", "genial", "bien", "tres",
    "beaucoup", "trop", "vraiment", "oui", "non", "yes", "no", "bye",
    "aurevoir", "aplus", "test", "rien", "lol", "mdr", "de", "et", "mais",
    "alors", "voila", "ouais", "nan", "kk", "merciiii",
}

# Petites phrases de bavardage (sans espaces) : rejetées sauf si la question
# contient un mot métier.
PHRASES_BAVARDAGE = (
    "commentcava", "cava", "commenttuvas", "commentvastu", "commentvas",
    "tuvasbien", "vasbien", "quoideneuf", "quiestu", "tuesqui",
    "commenttappelles", "tappelles",
)

# Mots indiquant un sujet métier (utilisés pour ne pas rejeter par erreur
# un message de bavardage mélangé à une vraie question).
MOTS_METIER_COMPACTS = (
    "produit", "stock", "vente", "commande", "fournisseur", "client",
    "prix", "perempt", "expir", "rupture", "surstock", "categorie",
    "prediction", "marge", "benefice", "quantite", "chiffre", "medicament",
    "article", "pharmacie", "remise", "inventaire", "approvisionnement",
)


def _normaliser(texte: str) -> str:
    """Minuscules, sans accents, sans caractères spéciaux (ASCII de base)."""
    texte = unicodedata.normalize("NFKD", texte or "")
    texte = texte.encode("ascii", "ignore").decode("ascii")
    return texte.lower().strip()


def _est_message_valide(question: str) -> bool:
    """True si le message ressemble à une vraie question métier.

    Rejetés sans appeler le LLM ni PostgreSQL : message vide, ponctuation
    seule (???), chiffres seuls (123), messages très courts (cc, ok) et
    salutations / bavardage ("salut", "merci beaucoup", "ça va ?").
    """

    texte = _normaliser(question)

    if not texte:
        return False

    # Ponctuation seule (???, ...) ou chiffres seuls (123, 42)
    lettres = re.sub(r"[^a-z0-9]", "", texte)
    if not lettres or not re.search(r"[a-z]", lettres):
        return False

    # Trop court pour être une question métier (cc, ok)
    if len(lettres) < 3:
        return False

    # Composé uniquement de mots non métier ("salut", "ok merci", "de rien")
    mots = re.findall(r"[a-z0-9]+", texte)
    mots_utiles = [m for m in mots if m not in MOTS_NON_METIER]
    if not mots_utiles:
        return False

    # Bavardage ("comment ça va ?", "qui es-tu ?") sans aucun mot métier
    compact = re.sub(r"[^a-z]", "", texte)
    if any(phrase in compact for phrase in PHRASES_BAVARDAGE):
        if not any(mot in compact for mot in MOTS_METIER_COMPACTS):
            return False

    return True


# Tables interdites au chatbot : comptes utilisateurs et catalogue système.
# Un SELECT sur ces tables n'est jamais une question métier légitime
# (exfiltration de comptes, d'empreintes de mots de passe ou de schéma).
_TABLES_INTERDITES = re.compile(
    r"\b(utilisateurs|information_schema|pg_catalog"
    r"|pg_tables|pg_roles|pg_user|pg_shadow|pg_database)\b"
)


def _analyser_sql(sql: str) -> str:
    """Classifie la réponse du LLM : "hors_domaine", "invalide" ou "ok"."""

    texte = (sql or "").strip().lower()

    if "hors_domaine" in texte:
        return "hors_domaine"

    if not texte.startswith("select"):
        return "invalide"

    if _TABLES_INTERDITES.search(texte):
        return "hors_domaine"

    return "ok"


def generate_sql(question: str) -> str:
    """Transforme une question en langage naturel en requête SQL.

    gpt-oss raisonne avant de répondre et ce raisonnement consomme le
    budget max_tokens : avec 800 tokens la marge était de ~50-150 tokens
    et le contenu final revenait vide (tronqué) de façon intermittente,
    ce qui produisait « requête invalide » pour des questions correctes.
    Budget relevé, + une régénération si le contenu revient malgré tout
    vide."""
    print(f"[CHAT] Question reçue : {question}")
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]
    response = _appel_llm(messages=messages, temperature=0, max_tokens=2000)
    sql = response.choices[0].message.content or ""
    if not sql.strip():
        # Raisonnement exceptionnellement long : nouvelle tentative avec
        # un budget doublé plutôt que d'échouer côté utilisateur.
        print("[CHAT] SQL vide (raisonnement tronqué) -> nouvelle tentative")
        response = _appel_llm(messages=messages, temperature=0, max_tokens=4000)
        sql = response.choices[0].message.content or ""
    # Nettoyage au cas où le modèle ajoute quand même des balises markdown
    sql = sql.replace("```sql", "").replace("```", "").strip()
    print(f"[CHAT] SQL généré : {sql}")
    return sql


NATURAL_RESPONSE_PROMPT = """Tu es un assistant IA destine a une pharmacie situee au Maroc.
On te fournit : la question de l'utilisateur, et les resultats au format JSON.

Regles STRICTES :
- Reponds toujours en francais, n'utilise jamais l'anglais.
- N'utilise jamais une devise autre que le dirham marocain (DH).
- Tous les prix doivent etre affiches au format : 9,00 DH - 12,50 DH - 150,00 DH (virgule decimale, espace, puis DH).
- Les dates doivent etre ecrites en francais : 28 juillet 2026 - 30 septembre 2026 - 04 aout 2026.
- N'invente JAMAIS d'informations qui ne sont pas presentes dans les resultats.
- Si une information n'existe pas, indique simplement qu'elle n'est pas disponible.
- Reponds de maniere professionnelle, concise et adaptee a un pharmacien.
- Ne mentionne jamais SQL, PostgreSQL, base de donnees ou requete SQL dans ta reponse.
- Ne mentionne JAMAIS de vocabulaire technique : modele, algorithme, statistique, MAE, RMSE, API,
  prediction algorithmique, calcul interne, code, programme, Intelligence Artificielle, IA, ML,
  apprentissage, donnees brutes, dataset. Parle uniquement de produits, stocks, ventes, dates,
  quantites, prix et actions concretes (commander, surveiller, verifier).

Regles de PRECISION (les plus importantes) :
- Reponds UNIQUEMENT a la question posee. N'ajoute AUCUNE information qui n'est pas demandee :
  ni autres produits, ni autres colonnes, ni autres periodes, ni historique, ni previsions,
  ni recommandations, ni contexte general, ni commentaire sur le reste des donnees.
- Si la question demande une liste (ex. produits, categories), liste UNIQUEMENT les elements
  demandes avec la seule colonne demandee. Si la liste est longue, affiche au maximum les 5 premiers.
- Ne mentionne jamais le "seuil d'alerte", les "autres articles" encore en stock, ni aucun ecart
  entre les resultats et la question.
- Si la question porte sur un seul produit ou une seule valeur, reponds en une phrase.
- Resume les resultats de facon naturelle, sans tableau, sans totaux non demandes.
- Le tableau HTML sera affiche par l'application : ne reproduis pas le tableau dans le texte.
"""


def _json_default(obj):
    """Sérialise les types non natifs de psycopg2 (Decimal, dates, ...)."""
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, (date, datetime)):
        return obj.isoformat()
    return str(obj)


def generate_response(question: str, sql: str, results) -> str:
    """Génère une réponse naturelle en français à partir des résultats SQL."""
    if not results:
        print(f"[CHAT] 0 ligne retournée pour : {sql}")
        return "Aucun résultat trouvé."

    print(f"[CHAT] {len(results)} ligne(s) retournée(s) pour : {sql}")

    # Limite le nombre de lignes envoyées au modèle pour rester sous la limite de tokens
    limited = results[:20]

    response = _appel_llm(
        messages=[
            {"role": "system", "content": NATURAL_RESPONSE_PROMPT},
            {"role": "user", "content": (
                f"Question : {question}\n"
                f"SQL exécuté : {sql}\n"
                f"Résultats (JSON) : {json.dumps(limited, ensure_ascii=False, indent=2, default=_json_default)}"
            )},
        ],
        temperature=0.2,
        max_tokens=2000,
    )
    content = (response.choices[0].message.content or "").strip()
    if not content:
        # Réponse vide (modèle de repli) : une seule nouvelle tentative.
        # gpt-oss raisonne avant de répondre et ce raisonnement consomme le
        # budget de tokens : un budget doublé laisse la place à la réponse
        # finale quand le raisonnement a été long.
        print("[CHAT] Réponse naturelle vide -> nouvelle tentative")
        response = _appel_llm(
            messages=[
                {"role": "system", "content": NATURAL_RESPONSE_PROMPT},
                {"role": "user", "content": (
                    f"Question : {question}\n"
                    f"SQL exécuté : {sql}\n"
                    f"Résultats (JSON) : {json.dumps(limited, ensure_ascii=False, indent=2, default=_json_default)}"
                )},
            ],
            temperature=0.2,
            max_tokens=4000,
        )
        content = (response.choices[0].message.content or "").strip()
    if not content:
        raise ValueError("Le modèle a retourné une réponse vide.")
    return content


def _save_history(question: str, sql: str, statut: str, reponse: str = None,
                  resultat=None, utilisateur_id=None) -> None:
    """Enregistre la conversation (question, SQL, réponse, tableau de résultats)
    dans historique_requetes sans bloquer le chat en cas d'échec."""
    try:
        save_historique(question, sql, statut, reponse, resultat,
                        utilisateur_id=utilisateur_id)
        print(f"[CHAT] Historique enregistré ({statut})")
    except Exception as e:
        print(f"[CHAT] Échec de l'enregistrement de l'historique : {e}")


# Mots-clés SQL / actions d'écriture : une « question » qui en contient un
# n'est jamais une relance contextuelle légitime (garde-fou sécurité).
_MOTS_INTERDITS_RELANCE = re.compile(
    r"\b(select|insert|update|delete|drop|alter|create|truncate|grant|revoke"
    r"|exec|execute|merge|replace|copy|vacuum"
    r"|supprim\w*|effac\w*|modifi\w*|ajout\w*|inser\w*)\b"
)


def _est_relance(question: str) -> bool:
    """True si la question ressemble à une relance contextuelle courte
    (« Et pour l'été ? », « Et lesquels ? »...) qui doit être résolue en
    s'appuyant sur la question prédictive précédente.

    Les questions contenant un mot-clé SQL ou une action d'écriture
    (« supprime », « drop table »...) ne sont JAMAIS des relances : elles
    suivent le circuit normal (génération SQL puis validation stricte).
    """

    texte = _normaliser(question)
    if not texte:
        return False
    if _MOTS_INTERDITS_RELANCE.search(texte):
        return False
    return len(texte.split()) <= 4 or texte.startswith("et ")


def ask(question: str, contexte_question: str = None, utilisateur_id=None):
    """Pipeline complet avec validation des messages.

    `contexte_question` : dernière question prédictive posée (relance
    contextuelle résolue par le routeur Prediction, facultatif).
    `utilisateur_id` : id de l'utilisateur connecté (traçabilité de
    l'historique ; à défaut, le premier pharmacien est utilisé).

    - Message non métier (salutation, bavardage, bruit) : réponse d'information
      immédiate, aucun appel au LLM, aucun SQL, aucune requête PostgreSQL,
      aucun enregistrement dans l'historique.
    - Rupture ACTUELLE (« quels produits sont en rupture ? ») : réponse
      déterministe (stock <= 0, noms uniquement), aucun appel au LLM.
    - Question de prédiction (Étape 8) : réponse calculée par les services
      de prévision (chatbot_prediction), historique enregistré (marqueur
      "PREDICTION").
    - Question hors du domaine de la pharmacie ou SQL invalide : message
      d'erreur, aucun enregistrement dans l'historique.
    - Question métier valide : SQL -> exécution -> réponse -> historique.
    """
    question = (question or "").strip()

    # --- [PERF] mesure temporaire du pipeline ---
    _perf_total0 = time.perf_counter()
    _perf = {}

    def _perf_log(label, t):
        print(f"[PERF] {label} : {t:.2f}s")

    # 1. Validation locale : messages qui ne sont pas de vraies questions métier
    if not _est_message_valide(question):
        print(f"[CHAT] Message non métier ignoré : {question!r}")
        return {
            "question": question,
            "answer": MESSAGE_QUESTION_ATTENDUE,
            "results": [],
            "sql": None,
        }

    # 1bis. Rupture ACTUELLE (état du stock maintenant) : réponse
    # déterministe — produits dont le stock est à 0, noms uniquement.
    # Les formes futures (« risquent d'être en rupture ») restent Prediction.
    if est_question_rupture_actuelle(question):
        print(f"[CHAT] Rupture actuelle : {question!r}")
        try:
            # Une seule requête : les mêmes lignes servent au texte de
            # réponse et au tableau structuré (aucun comportement changé).
            results = produits_en_rupture()
            answer = reponse_rupture_actuelle(question, lignes=results)
        except Exception as e:
            print(f"[CHAT] Échec de la réponse rupture : {e}")
            return {"question": question, "error": MESSAGE_SQL_INVALIDE}
        _save_history(question, "RUPTURE", "validee", answer, results,
                      utilisateur_id=utilisateur_id)
        return {
            "question": question,
            "answer": answer,
            "results": results,
            "sql": "RUPTURE",
        }

    # 1ter. Prédictions (Étape 8) : routage vers les services de prévision
    # existants — aucune génération SQL. Une relance contextuelle courte
    # (« Et pour l'été ? ») est résolue avec la question prédictive
    # précédente. L'historique est enregistré comme une réponse normale
    # (marqueur "PREDICTION" dans sql_genere).
    if est_question_prediction(question) or (contexte_question and _est_relance(question)):
        print(f"[CHAT] Question prédiction : {question!r}")
        result = traiter_question_prediction(question, contexte_question)
        if "error" not in result:
            # Le tableau affiché dans le chat est conservé en historique :
            # même circuit que les requêtes SQL ({colonnes, lignes} en JSONB).
            _save_history(question, "PREDICTION", "validee", result["answer"],
                          result.get("results") or None,
                          utilisateur_id=utilisateur_id)
        return result

    # 2. Génération du SQL par le LLM. Le modèle de repli (quota du
    #    principal épuisé) peut produire ponctuellement une sortie non SQL
    #    ou rencontrer une erreur API transitoire : une régénération est
    #    tentée avant d'afficher l'échec à l'utilisateur. Chaque candidat
    #    subit la même validation ; hors domaine et quota restent immédiats.
    sql = None
    _perf_sql0 = time.perf_counter()
    for tentative in range(2):
        try:
            candidat = generate_sql(question)
        except RuntimeError as e:
            if "QUOTA_IA_EPUISE" in str(e):
                print("[CHAT] Quota IA épuisé (tous modèles)")
                return {"question": question, "error": MESSAGE_REPONSE_ECHEC, "sql": None}
            print(f"[CHAT] Erreur API transitoire ({type(e).__name__}) "
                  f"-> nouvelle tentative")
            continue
        except Exception as e:
            print(f"[CHAT] Échec de la génération SQL : {type(e).__name__}: {e}")
            continue

        verdict = _analyser_sql(candidat)
        # --- DEBUG temporaire (diagnostic quota) ---
        print(f"[VALIDATION][DEBUG] Verdict SQL ({len(candidat)} car.) : {verdict}")
        if verdict == "ok":
            sql = candidat
            break
        if verdict == "hors_domaine":
            print(f"[CHAT] Question hors domaine : {question!r}")
            return {"question": question, "error": MESSAGE_HORS_DOMAINE, "sql": candidat}
        print(f"[CHAT] SQL invalide généré (tentative {tentative + 1}/2) : {candidat!r}")

    if sql is None:
        return {"question": question, "error": MESSAGE_SQL_INVALIDE, "sql": None}

    _perf["Génération SQL"] = time.perf_counter() - _perf_sql0
    _perf_log("Génération SQL", _perf["Génération SQL"])

    # 4. Exécution contrôlée (SELECT uniquement, lecture seule)
    _perf_db0 = time.perf_counter()
    try:
        results = execute_select(sql)
        # --- DEBUG temporaire (diagnostic quota) ---
        print(f"[DATABASE][DEBUG] PostgreSQL OK : {len(results)} ligne(s) -> "
              f"{results[:3]}")
        print(f"[CHAT] Exécution OK, lignes retournées : {len(results)}")
    except ValueError as e:
        print(f"[CHAT] Requête refusée : {e}")
        return {"question": question, "error": MESSAGE_SQL_INVALIDE, "sql": sql}
    except Exception as e:
        # SQL incohérent (colonne inconnue, JOIN manquant...) : jusqu'à
        # 2 régénérations avec le message d'erreur et les colonnes réelles
        # en retour — le modèle corrige (ou bien un autre modèle).
        erreur = str(e)
        for _ in range(2):
            print(f"[CHAT] Erreur d'exécution SQL : {erreur}")
            try:
                sql = generate_sql(
                    f"{question} — La requête précédente a échoué en base : {erreur}. "
                    "Corrige-la. Rappel des colonnes : ventes(id, produit_id, "
                    "date_vente, quantite, prix_unitaire_vente) ; le nom du "
                    "produit s'obtient UNIQUEMENT via JOIN produits ON "
                    "produits.id = ventes.produit_id."
                )
            except RuntimeError as e2:
                if "QUOTA_IA_EPUISE" in str(e2):
                    return {"question": question, "error": MESSAGE_REPONSE_ECHEC, "sql": sql}
                return {"question": question, "error": MESSAGE_SQL_INVALIDE, "sql": sql}
            except Exception as e2:
                return {"question": question, "error": MESSAGE_SQL_INVALIDE, "sql": sql}
            if _analyser_sql(sql) != "ok":
                return {"question": question, "error": MESSAGE_SQL_INVALIDE, "sql": sql}
            try:
                results = execute_select(sql)
                print(f"[CHAT] Exécution OK (régénérée), lignes retournées : {len(results)}")
                break
            except Exception as e2:
                erreur = str(e2)
        else:
            return {"question": question, "error": MESSAGE_SQL_INVALIDE, "sql": sql}

    _perf["PostgreSQL"] = time.perf_counter() - _perf_db0
    _perf_log("PostgreSQL", _perf["PostgreSQL"])

    # 5. Réponse naturelle + sauvegarde dans l'historique
    _perf_resp0 = time.perf_counter()
    try:
        answer = generate_response(question, sql, results)
        # --- DEBUG temporaire (diagnostic quota) ---
        print(f"[RESPONSE][DEBUG] Reponse finale ({len(answer)} car.) : {answer[:200]!r}")
        print(f"[CHAT] Réponse naturelle : {answer[:120]}...")
    except RuntimeError as e:
        if "QUOTA_IA_EPUISE" in str(e):
            print(f"[CHAT] Quota IA épuisé (réponse naturelle)")
            return {"question": question, "error": MESSAGE_REPONSE_ECHEC, "sql": sql}
        print(f"[CHAT] Échec de la génération de la réponse : {e}")
        return {"question": question, "error": MESSAGE_SQL_INVALIDE, "sql": sql}
    except Exception as e:
        if "réponse vide" in str(e):
            # SQL valide + exécuté, mais réponse non rédigée (quota ou
            # modèle de repli) : message honnête, pas « SQL invalide ».
            print(f"[CHAT] Réponse naturelle vide : {e}")
            return {"question": question, "error": MESSAGE_REPONSE_ECHEC, "sql": sql}
        print(f"[CHAT] Échec de la génération de la réponse : {e}")
        return {"question": question, "error": MESSAGE_SQL_INVALIDE, "sql": sql}

    _perf["Réponse LLM"] = time.perf_counter() - _perf_resp0
    _perf_log("Réponse LLM", _perf["Réponse LLM"])

    _perf_hist0 = time.perf_counter()
    _save_history(question, sql, "validee", answer, results,
                  utilisateur_id=utilisateur_id)
    _perf_log("Historique (INSERT)", time.perf_counter() - _perf_hist0)

    # --- [PERF] total du pipeline ---
    print("[PERF] ---- Récapitulatif ----")
    for k in ("Génération SQL", "PostgreSQL", "Réponse LLM"):
        _perf_log(k, _perf.get(k, 0.0))
    _perf_log("TOTAL (ask)", time.perf_counter() - _perf_total0)

    # "sql" est conservé pour le debug côté serveur, mais n'est plus affiché dans l'interface
    return {
        "question": question,
        "answer": answer,
        "results": results,
        "sql": sql,
    }


if __name__ == "__main__":
    question = "Quels produits sont en rupture de stock ?"
    result = ask(question)
    print(result)