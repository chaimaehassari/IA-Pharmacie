import csv
import io
import json
import os
import re
import threading
import time
import unicodedata
from datetime import date, datetime, timedelta
from decimal import Decimal
import psycopg2
from psycopg2.extras import RealDictCursor
from psycopg2.pool import PoolError, ThreadedConnectionPool
import bcrypt
from fpdf import FPDF
from fpdf.enums import MethodReturnValue
from dotenv import load_dotenv

load_dotenv()

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": os.getenv("DB_PORT", "5432"),
    "dbname": os.getenv("DB_NAME", "pharmacie_db"),
    "user": os.getenv("DB_USER", "chatbot_readonly"),
    "password": os.getenv("DB_PASSWORD"),
    "client_encoding": "UTF8",
}


class _PoolLectureSeule(ThreadedConnectionPool):
    """Pool dont chaque connexion physique est configurée lecture seule
    dès sa création (set_session appliqué une seule fois par connexion)."""

    def _connect(self, *args, **kwargs):
        conn = super()._connect(*args, **kwargs)
        conn.set_session(readonly=True)
        return conn


_pool = None
_pool_lock = threading.Lock()

# Suivi des connexions appartenant au pool : les objets psycopg2
# n'acceptent pas d'attributs arbitraires. Les id() suivis restent valides
# car une connexion du pool est toujours référencée par le pool tant que
# son id figure dans cet ensemble.
_conns_pool = set()

_TAILLE_POOL_LECTURE = 8


def _get_pool():
    """Pool créé paresseusement au premier accès (une seule fois)."""
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                _pool = _PoolLectureSeule(1, _TAILLE_POOL_LECTURE, **DB_CONFIG)
    return _pool


def get_connection():
    """Emprunte une connexion lecture seule (pool, sinon connexion isolée).

    La restitution doit passer par _restituer_connexion().
    """
    try:
        conn = _get_pool().getconn()
        _conns_pool.add(id(conn))
        return conn
    except PoolError:
        # Pool épuisé : connexion isolée (comportement historique),
        # fermée par l'appelant sans repasser par le pool.
        conn = psycopg2.connect(**DB_CONFIG)
        conn.set_session(readonly=True)
        return conn


def _restituer_connexion(conn):
    """Restitue une connexion empruntée via get_connection()."""
    if id(conn) not in _conns_pool:
        # Connexion isolée : simple fermeture (comportement historique).
        try:
            conn.close()
        except Exception:
            pass
        return

    _conns_pool.discard(id(conn))

    # ROLLBACK avant restitution : sans lui, une transaction avortée
    # (requête en erreur) resterait collée à la connexion réutilisée.
    try:
        conn.rollback()
    except Exception:
        pass

    # Connexion cassée : retirée définitivement du pool.
    cassee = conn.closed != 0
    try:
        _get_pool().putconn(conn, close=cassee)
    except Exception:
        try:
            conn.close()
        except Exception:
            pass


# Mots-clés d'écriture / d'administration : testés en mots ENTIERS
# (\b...\b) pour éviter les faux positifs sur les identifiants qui les
# contiennent (ex. une colonne « last_update » ou « created_at »).
_MOTS_INTERDITS_SELECT = re.compile(
    r"\b(insert|update|delete|drop|alter|create|truncate|grant|revoke"
    r"|exec|execute|merge|vacuum|copy|call|do|set|reset|replace|into)\b"
)


def _preparer_select(query):
    """Validations de sécurité communes à tous les SELECT.

    Applique les mêmes garde-fous que execute_select (une seule
    instruction, aucun commentaire SQL, aucun mot-clé d'écriture même
    imbriqué) et retourne la requête prête à être exécutée (point-virgule
    final retiré).
    """
    requete = (query or "").strip()

    # Un unique point-virgule final est toléré ; tout autre ';' signifie
    # une tentative de multi-instructions.
    corps = requete[:-1].rstrip() if requete.endswith(";") else requete
    nettoye = re.sub(r"\s+", " ", corps.lower())

    if not nettoye.startswith("select"):
        raise ValueError("Seules les requêtes SELECT sont autorisées.")

    # Commentaires SQL : vecteur classique d'obfuscation
    if "--" in corps or "/*" in corps:
        raise ValueError("Requête refusée : commentaires non autorisés.")

    if ";" in corps:
        raise ValueError("Requête refusée : une seule instruction autorisée.")

    if _MOTS_INTERDITS_SELECT.search(nettoye):
        raise ValueError("Requête refusée.")

    return corps


def execute_select(query, params=None):
    """Exécute un SELECT en lecture seule, plafonné à 200 lignes.

    Destiné aux requêtes conversationnelles (SQL généré par le LLM) :
    sans LIMIT explicite, un plafond de 200 lignes est ajouté pour éviter
    une réponse illisible ou une charge inutile. Les fonctions analytiques
    internes qui ont besoin de l'intégralité des données doivent utiliser
    execute_select_complet.
    """
    corps = _preparer_select(query)
    nettoye = re.sub(r"\s+", " ", corps.lower())

    # Garde-fou volumétrie : sans LIMIT explicite (littéral ou paramètre
    # %s des requêtes internes), la requête générée par l'IA peut renvoyer
    # des milliers de lignes (réponse illisible, charge inutile). Plafond
    # raisonnable pour une réponse conversationnelle.
    execution = corps
    if not re.search(r"\blimit\s+(?:\d+|%s)\b", nettoye):
        execution = corps + "\nLIMIT 200"

    return _executer(execution, params)


def execute_select_complet(query, params=None):
    """Exécute un SELECT interne SANS plafond de lignes.

    Réservé aux requêtes analytiques écrites dans le code (séries
    quotidiennes, moyennes saisonnières, prévisions...) qui doivent
    porter sur TOUTES les données. Les validations de sécurité restent
    appliquées ; seul le plafond volumétrie est levé. Ne jamais l'utiliser
    pour exécuter du SQL provenant du LLM : ces requêtes doivent continuer
    de passer par execute_select (plafonnées à 200 lignes).
    """
    execution = _preparer_select(query)
    return _executer(execution, params)


def _executer(execution, params):
    """Exécute la requête préparée sur une connexion lecture seule."""
    # --- [PERF] mesure temporaire : connexion vs exécution ---
    t0 = time.perf_counter()
    conn = get_connection()
    t_conn = time.perf_counter() - t0

    try:
        t1 = time.perf_counter()
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(execution, params)
            rows = cur.fetchall()
        t_exec = time.perf_counter() - t1
        print(f"[PERF] DB connexion : {t_conn:.3f}s | exécution : {t_exec:.3f}s "
              f"| {len(rows)} ligne(s)")
        return rows

    except (psycopg2.OperationalError, psycopg2.InterfaceError):
        # Connexion morte (redémarrage PostgreSQL, timeout réseau...) :
        # retirée du pool ; l'exception remonte comme avant le pool.
        try:
            conn.close()
        except Exception:
            pass
        raise

    finally:
        _restituer_connexion(conn)


# ==========================
# Dashboard
# ==========================

def get_dashboard_stats():

    total_products = execute_select("""
        SELECT COUNT(*) AS total
        FROM produits;
    """)[0]["total"]

    low_stock = execute_select("""
        SELECT COUNT(*) AS total
        FROM produits
        WHERE quantite_stock <= seuil_alerte;
    """)[0]["total"]

    revenue = execute_select("""
        SELECT COALESCE(
            SUM(quantite * prix_unitaire_vente),
            0
        ) AS total
        FROM ventes;
    """)[0]["total"]

    expiring = execute_select("""
        SELECT COUNT(*) AS total
        FROM produits
        WHERE date_peremption
              BETWEEN CURRENT_DATE
              AND CURRENT_DATE + INTERVAL '30 days';
    """)[0]["total"]

    return {
        "total_products": total_products,
        "low_stock": low_stock,
        "revenue": float(revenue),
        "expiring": expiring
    }


# ==========================
# Dashboard - Graphique : évolution du chiffre d'affaires
# ==========================

def get_revenue_trend():
    """Chiffre d'affaires cumulé par mois (12 derniers mois, mois manquants à 0)."""

    rows = execute_select("""
        SELECT
            TO_CHAR(date_trunc('month', date_vente), 'YYYY-MM') AS mois,
            COALESCE(SUM(quantite * prix_unitaire_vente), 0) AS total
        FROM ventes
        WHERE date_vente >= DATE_TRUNC('month', CURRENT_DATE) - INTERVAL '11 months'
        GROUP BY date_trunc('month', date_vente)
        ORDER BY mois;
    """)

    totals = {r["mois"]: float(r["total"]) for r in rows}

    labels = []
    values = []

    # Construit les 12 derniers mois, mois manquants => 0
    year, month = date.today().year, date.today().month
    names = ["Jan", "Fév", "Mar", "Avr", "Mai", "Juin",
             "Juil", "Août", "Sep", "Oct", "Nov", "Déc"]

    for i in range(11, -1, -1):
        y, m = year, month - i
        while m <= 0:
            m += 12
            y -= 1
        key = f"{y:04d}-{m:02d}"
        labels.append(f"{names[m - 1]} {str(y)[2:]}")
        values.append(totals.get(key, 0.0))

    return {
        "labels": labels,
        "values": values
    }


# ==========================
# Graphique - répartition par catégorie
# ==========================

def get_category_distribution():
    """Nombre de produits par catégorie."""

    rows = execute_select("""
        SELECT categorie AS label, COUNT(*) AS value
        FROM produits
        GROUP BY categorie
        ORDER BY value DESC;
    """)

    return [{"label": r["label"], "value": r["value"]} for r in rows]


# ==========================
# Liste - alertes de stock (sous le seuil)
# ==========================

def get_low_stock_products(limit=5):
    """Produits dont le stock est <= seuil d'alerte (tri par urgence)."""

    rows = execute_select("""
        SELECT id, nom, categorie, quantite_stock, seuil_alerte
        FROM produits
        WHERE quantite_stock <= seuil_alerte
        ORDER BY (seuil_alerte - quantite_stock) DESC, nom ASC
        LIMIT %s;
    """, (limit,))

    return [
        {
            "id": r["id"],
            "nom": r["nom"],
            "categorie": r["categorie"],
            "stock": r["quantite_stock"],
            "seuil": r["seuil_alerte"]
        }
        for r in rows
    ]


# ==========================
# Liste des produits proches de péremption
# ==========================

def get_expiring_products(limit=6):
    """Produits expirant sous 30 jours, triés par date la plus proche."""

    rows = execute_select("""
        SELECT nom, date_peremption,
               (date_peremption - CURRENT_DATE) AS jours_restants
        FROM produits
        WHERE date_peremption BETWEEN CURRENT_DATE AND CURRENT_DATE + INTERVAL '30 days'
        ORDER BY date_peremption ASC
        LIMIT %s;
    """, (limit,))

    return [
        {
            "nom": r["nom"],
            "date_peremption": r["date_peremption"].strftime("%d/%m/%Y"),
            "jours_restants": r["jours_restants"]
        }
        for r in rows
    ]


# ==========================
# Dernières commandes
# ==========================

def get_recent_orders(limit=5):
    """Dernières commandes passées aux fournisseurs."""

    rows = execute_select("""
        SELECT c.id, p.nom AS produit, f.nom AS fournisseur,
               c.quantite, c.date_commande, c.statut
        FROM commandes c
        JOIN produits p ON p.id = c.produit_id
        JOIN fournisseurs f ON f.id = c.fournisseur_id
        ORDER BY c.date_commande DESC
        LIMIT %s;
    """, (limit,))

    return [
        {
            "id": r["id"],
            "produit": r["produit"],
            "fournisseur": r["fournisseur"],
            "quantite": r["quantite"],
            "date": r["date_commande"].strftime("%d/%m/%Y"),
            "statut": r["statut"]
        }
        for r in rows
    ]


# ==========================
# Page /alerts — produits en alerte de stock
# ==========================

# Ordres de tri autorisés pour les alertes
ALERT_SORTS = {
    "urgence": "urgence",   # écart (seuil - stock) le plus grand
    "nom": "nom",
    "stock": "stock",
    "seuil": "seuil",
    "fournisseur": "fournisseur",
}

def get_all_alert_products(search="", sort="urgence", page=1, per_page=10):
    """Tous les produits en alerte de stock, avec recherche, tri et pagination."""

    page = max(1, int(page))
    per_page = min(max(1, int(per_page)), 50)

    # Filtre de recherche (produit, catégorie, fournisseur)
    where = "WHERE p.quantite_stock <= p.seuil_alerte"
    params = []

    if search:
        where += """
            AND (p.nom ILIKE %s OR p.categorie ILIKE %s OR f.nom ILIKE %s)
        """
        motif = f"%{search}%"
        params += [motif, motif, motif]

    # Ordre de tri autorisé (bloqué par l'ALERT_SORTS ci-dessus)
    order = {
        "urgence":     "(p.seuil_alerte - p.quantite_stock) DESC, p.nom ASC",
        "nom":         "p.nom ASC",
        "stock":       "p.quantite_stock ASC",
        "seuil":       "p.seuil_alerte DESC",
        "fournisseur": "f.nom ASC, p.nom ASC",
    }.get(sort, "(p.seuil_alerte - p.quantite_stock) DESC, p.nom ASC")

    total = execute_select(f"""
        SELECT COUNT(*) AS n
        FROM produits p
        LEFT JOIN fournisseurs f ON f.id = p.fournisseur_id
        {where};
    """, params)[0]["n"]

    offset = (page - 1) * per_page

    rows = execute_select(f"""
        SELECT p.id, p.nom, p.categorie, p.quantite_stock, p.seuil_alerte,
               COALESCE(f.nom, '—') AS fournisseur
        FROM produits p
        LEFT JOIN fournisseurs f ON f.id = p.fournisseur_id
        {where}
        ORDER BY {order}
        LIMIT %s OFFSET %s;
    """, params + [per_page, offset])

    return {
        "total": total,
        "pages": (total + per_page - 1) // per_page,
        "page": page,
        "per_page": per_page,
        "items": [
            {
                "id": r["id"],
                "nom": r["nom"],
                "categorie": r["categorie"],
                "stock": r["quantite_stock"],
                "seuil": r["seuil_alerte"],
                "fournisseur": r["fournisseur"]
            }
            for r in rows
        ]
    }


# ==========================
# Page /expiration — produits proches de péremption
# ==========================

EXPIRING_SORTS = {
    "date": "date",     # péremption la plus proche en premier
    "nom": "nom",
    "jours": "jours",   # moins de jours restants en premier
}

def get_expiring_products_all(search="", sort="date", days=90):
    """Produits expirant sous 'days' jours, avec recherche et tri."""

    where = "WHERE p.date_peremption BETWEEN CURRENT_DATE AND CURRENT_DATE + INTERVAL '%s days'"
    params = [int(days)]

    if search:
        where += " AND (p.nom ILIKE %s OR p.categorie ILIKE %s)"
        motif = f"%{search}%"
        params += [motif, motif]

    order = {
        "date":  "p.date_peremption ASC, p.nom ASC",
        "nom":   "p.nom ASC",
        "jours": "(p.date_peremption - CURRENT_DATE) ASC, p.nom ASC",
    }.get(sort, "p.date_peremption ASC, p.nom ASC")

    rows = execute_select(f"""
        SELECT p.id, p.nom, p.categorie, p.date_peremption,
               (p.date_peremption - CURRENT_DATE) AS jours_restants
        FROM produits p
        {where}
        ORDER BY {order};
    """, params)

    return [
        {
            "id": r["id"],
            "nom": r["nom"],
            "categorie": r["categorie"],
            "date_peremption": r["date_peremption"].strftime("%d/%m/%Y"),
            "jours_restants": r["jours_restants"]
        }
        for r in rows
    ]


# ==========================
# Page /commandes — toutes les commandes
# ==========================

# Statuts possibles (à filtrer dans l'interface)
ORDER_STATUTS = ("en_attente", "livree", "annulee")

def get_all_orders(search="", statut="", page=1, per_page=10):
    """Toutes les commandes, avec recherche, filtre de statut et pagination."""

    page = max(1, int(page))
    per_page = min(max(1, int(per_page)), 50)

    where = "WHERE 1 = 1"
    params = []

    if search:
        where += " AND (p.nom ILIKE %s OR f.nom ILIKE %s)"
        motif = f"%{search}%"
        params += [motif, motif]

    if statut in ORDER_STATUTS:
        where += " AND c.statut = %s"
        params.append(statut)

    total = execute_select(f"""
        SELECT COUNT(*) AS n
        FROM commandes c
        JOIN produits p ON p.id = c.produit_id
        JOIN fournisseurs f ON f.id = c.fournisseur_id
        {where};
    """, params)[0]["n"]

    offset = (page - 1) * per_page

    rows = execute_select(f"""
        SELECT c.id, p.nom AS produit, f.nom AS fournisseur,
               c.quantite, c.date_commande, c.date_livraison_prevue, c.statut
        FROM commandes c
        JOIN produits p ON p.id = c.produit_id
        JOIN fournisseurs f ON f.id = c.fournisseur_id
        {where}
        ORDER BY c.date_commande DESC
        LIMIT %s OFFSET %s;
    """, params + [per_page, offset])

    return {
        "total": total,
        "pages": (total + per_page - 1) // per_page,
        "page": page,
        "per_page": per_page,
        "items": [
            {
                "id": r["id"],
                "produit": r["produit"],
                "fournisseur": r["fournisseur"],
                "quantite": r["quantite"],
                "date_commande": r["date_commande"].strftime("%d/%m/%Y"),
                "date_livraison_prevue": (
                    r["date_livraison_prevue"].strftime("%d/%m/%Y")
                    if r["date_livraison_prevue"] else "—"
                ),
                "statut": r["statut"]
            }
            for r in rows
        ]
    }


# ==========================
# Mini statistiques
# ==========================

def get_mini_stats():
    """Compteurs : catégories, fournisseurs, commandes, clients."""

    return {
        "categories": execute_select(
            "SELECT COUNT(DISTINCT categorie) AS n FROM produits;"
        )[0]["n"],
        "fournisseurs": execute_select(
            "SELECT COUNT(*) AS n FROM fournisseurs;"
        )[0]["n"],
        "commandes": execute_select(
            "SELECT COUNT(*) AS n FROM commandes;"
        )[0]["n"],
        "clients": execute_select(
            "SELECT COUNT(*) AS n FROM utilisateurs;"
        )[0]["n"]
    }


# ==========================
# ANALYTICS
# ==========================

# ----------
# Outil : bornes d'une période
# ----------

def period_bounds(period, from_date=None, to_date=None):
    """Retourne (debut, fin) d'une période de filtrage.

    period : "today" | "week" | "month" | "year" | "custom"
    from_date / to_date : utilisés uniquement en mode "custom" (YYYY-MM-DD).
    """

    today = date.today()

    if period == "today":
        return today, today

    if period == "week":
        debut = today - timedelta(days=today.weekday())
        return debut, today

    if period == "month":
        return today.replace(day=1), today

    if period == "year":
        return today.replace(month=1, day=1), today

    # Période personnalisée
    try:
        debut = date.fromisoformat(from_date)
        fin = date.fromisoformat(to_date)
    except (TypeError, ValueError):
        return today.replace(day=1), today

    if debut > fin:
        debut, fin = fin, debut

    # Bornes raisonnables : pas avant 2000, pas à plus d'un an dans le futur
    plancher = date(2000, 1, 1)
    plafond = today + timedelta(days=366)
    return max(debut, plancher), min(fin, plafond)


def previous_period_bounds(debut, fin):
    """Borne la période précédente de même longueur que (debut, fin)."""

    duree = (fin - debut).days + 1
    return debut - timedelta(days=duree), debut - timedelta(days=1)


# ----------
# Évolution des ventes (par jour / semaine / mois / année)
# ----------

def _build_series(debut, fin, grouping):
    """Construit une série complète (ventes, quantités, CA) sur une plage de dates."""

    # Clé SQL de regroupement selon le niveau demandé
    group_expr = {
        "day":   "date_trunc('day', date_vente)::date",
        "week":  "date_trunc('week', date_vente)::date",
        "month": "date_trunc('month', date_vente)::date",
        "year":  "date_trunc('year', date_vente)::date",
    }[grouping]

    # Requête interne analytique : une ligne par période sur toute la
    # plage (peut dépasser 200 groupes en granularité jour) — sans plafond.
    rows = execute_select_complet(f"""
        SELECT {group_expr} AS groupe,
               COUNT(*) AS nb_ventes,
               COALESCE(SUM(quantite), 0) AS quantites,
               COALESCE(SUM(quantite * prix_unitaire_vente), 0) AS ca
        FROM ventes
        WHERE date_vente::date BETWEEN %s AND %s
        GROUP BY groupe
        ORDER BY groupe;
    """, (debut, fin))

    # Complète la série (périodes sans vente => 0)
    series = {r["groupe"]: r for r in rows}

    labels, ventes, quantites, ca = [], [], [], []
    current = debut

    while current <= fin:
        key = bucket_key(current, grouping)
        row = series.get(key, {})

        labels.append(label_for_group(key, grouping))
        ventes.append(row.get("nb_ventes", 0))
        quantites.append(row.get("quantites", 0))
        ca.append(float(row.get("ca", 0) or 0))

        current = advance_period(current, grouping)

    return labels, ventes, quantites, ca


def bucket_key(groupe, grouping):
    """Clé d'agrégation (date) d'une période selon le niveau demandé."""

    if grouping == "day":
        return groupe
    if grouping == "week":
        return groupe - timedelta(days=groupe.weekday())
    if grouping == "month":
        return groupe.replace(day=1)
    return groupe.replace(month=1, day=1)


def advance_period(current, grouping):
    """Avance d'une période (jour / semaine / mois / année)."""

    if grouping == "day":
        return current + timedelta(days=1)
    if grouping == "week":
        return current + timedelta(days=7)
    if grouping == "month":
        mois = current.month % 12 + 1
        annee = current.year + (1 if mois == 1 else 0)
        return current.replace(year=annee, month=mois, day=1)
    return current.replace(year=current.year + 1)


def get_sales_evolution(period, grouping, from_date=None, to_date=None):
    """Ventes groupées selon 'day' | 'week' | 'month' | 'year' sur une période.

    Retourne { labels, ventes (nb ventes), quantites, chiffre_affaires }
    avec chaque période manquante complétée à 0.
    """

    debut, fin = period_bounds(period, from_date, to_date)

    labels, ventes, quantites, ca = _build_series(debut, fin, grouping)

    return {
        "labels": labels,
        "ventes": ventes,
        "quantites": quantites,
        "chiffre_affaires": ca
    }


# ----------
# Évolution du chiffre d'affaires par catégorie
# ----------

def get_sales_by_category_evolution(period, grouping, from_date=None, to_date=None):
    """Évolution du CA par catégorie (top 6) sur une période.

    Retourne { labels, series: [{ categorie, values }] }.
    """

    debut, fin = period_bounds(period, from_date, to_date)

    group_expr = {
        "day":   "date_trunc('day', date_vente)::date",
        "week":  "date_trunc('week', date_vente)::date",
        "month": "date_trunc('month', date_vente)::date",
        "year":  "date_trunc('year', date_vente)::date",
    }[grouping]

    # Requête interne analytique : catégories × périodes (peut dépasser
    # 200 groupes en granularité jour) — sans plafond.
    rows = execute_select_complet(f"""
        SELECT p.categorie AS categorie,
               {group_expr} AS groupe,
               COALESCE(SUM(v.quantite * v.prix_unitaire_vente), 0) AS ca
        FROM ventes v
        JOIN produits p ON p.id = v.produit_id
        WHERE v.date_vente::date BETWEEN %s AND %s
        GROUP BY p.categorie, groupe
        ORDER BY p.categorie, groupe;
    """, (debut, fin))

    # Top 6 catégories par CA total sur la période
    totals = {}
    for r in rows:
        totals[r["categorie"]] = totals.get(r["categorie"], 0) + r["ca"]

    top_categories = sorted(totals, key=lambda c: totals[c], reverse=True)[:6]

    # Map (catégorie, groupe) -> CA
    buckets = {(r["categorie"], r["groupe"]): r["ca"] for r in rows}

    labels, series = [], []
    for cat in top_categories:
        series.append({"categorie": cat, "values": []})

    current = debut
    while current <= fin:
        key = bucket_key(current, grouping)
        labels.append(label_for_group(key, grouping))

        for s in series:
            s["values"].append(float(buckets.get((s["categorie"], key), 0) or 0))

        current = advance_period(current, grouping)

    return {
        "labels": labels,
        "series": series
    }


# ----------
# Comparaison des ventes par période (actuelle vs précédente)
# ----------

def get_sales_comparison_by_period(period, from_date=None, to_date=None):
    """Compare les ventes (par mois ou par jour) entre la période courante
    et la période précédente alignée sur le même cycle (année, mois, semaine).

    Retourne { labels, current, previous } avec des points alignés.
    """

    debut, fin = period_bounds(period, from_date, to_date)

    # Période précédente alignée sur le même cycle
    if period == "year":
        prev_debut = debut.replace(year=debut.year - 1)
        prev_fin = fin.replace(year=fin.year - 1)

    elif period == "month":
        dernier_jour_precedent = fin.replace(day=1) - timedelta(days=1)
        prev_fin = dernier_jour_precedent.replace(day=min(fin.day, dernier_jour_precedent.day))
        prev_debut = prev_fin.replace(day=1)

    elif period == "week":
        prev_debut = debut - timedelta(days=7)
        prev_fin = fin - timedelta(days=7)

    else:  # today
        prev_debut = debut - timedelta(days=1)
        prev_fin = fin - timedelta(days=1)

    # Par mois pour les longues périodes, par jour sinon
    grouping = "month" if period in ("year", "custom") else "day"

    labels, _, _, ca_current = _build_series(debut, fin, grouping)
    _, _, _, ca_previous = _build_series(prev_debut, prev_fin, grouping)

    return {
        "labels": labels,
        "current": ca_current,
        "previous": ca_previous,
        "grouping": grouping
    }


def label_for_group(groupe, grouping):
    """Libellé court pour un point du graphique."""

    mois_fr = ["Jan", "Fév", "Mar", "Avr", "Mai", "Juin",
               "Juil", "Août", "Sep", "Oct", "Nov", "Déc"]

    if grouping == "day":
        return f"{groupe.day:02d}/{groupe.month:02d}"
    if grouping == "week":
        return f"Sem {groupe.isocalendar()[1]}"
    if grouping == "month":
        return f"{mois_fr[groupe.month - 1]} {str(groupe.year)[2:]}"
    return str(groupe.year)


# ----------
# Comparaison période actuelle vs période précédente
# ----------

def get_sales_comparison(period, from_date=None, to_date=None):
    """Compare ventes, quantités et CA entre la période et la précédente."""

    debut, fin = period_bounds(period, from_date, to_date)
    prev_debut, prev_fin = previous_period_bounds(debut, fin)

    def summary(d1, d2):
        row = execute_select("""
            SELECT COUNT(*) AS nb_ventes,
                   COALESCE(SUM(quantite), 0) AS quantites,
                   COALESCE(SUM(quantite * prix_unitaire_vente), 0) AS ca
            FROM ventes
            WHERE date_vente::date BETWEEN %s AND %s;
        """, (d1, d2))[0]
        return {
            "nb_ventes": row["nb_ventes"],
            "quantites": row["quantites"],
            "ca": float(row["ca"] or 0)
        }

    current = summary(debut, fin)
    previous = summary(prev_debut, prev_fin)

    # Variation en pourcentage (None si pas de valeur précédente)
    def variation(a, b):
        if b == 0:
            return None if a == 0 else 100.0
        return round((a - b) / b * 100, 1)

    return {
        "debut": debut.strftime("%d/%m/%Y"),
        "fin": fin.strftime("%d/%m/%Y"),
        "current": current,
        "previous": previous,
        "variation": {
            "nb_ventes": variation(current["nb_ventes"], previous["nb_ventes"]),
            "quantites": variation(current["quantites"], previous["quantites"]),
            "ca": variation(current["ca"], previous["ca"])
        }
    }


# ----------
# Top produits vendus (quantité)
# ----------

def get_top_sold_products(period, limit=8, from_date=None, to_date=None):
    """Top produits par quantité vendue sur la période."""

    debut, fin = period_bounds(period, from_date, to_date)

    rows = execute_select("""
        SELECT p.nom AS nom,
               COALESCE(SUM(v.quantite), 0) AS quantite_vendue,
               COALESCE(SUM(v.quantite * v.prix_unitaire_vente), 0) AS chiffre_affaires
        FROM ventes v
        JOIN produits p ON p.id = v.produit_id
        WHERE v.date_vente::date BETWEEN %s AND %s
        GROUP BY p.id, p.nom
        ORDER BY quantite_vendue DESC
        LIMIT %s;
    """, (debut, fin, limit))

    return [
        {
            "nom": r["nom"],
            "quantite_vendue": r["quantite_vendue"],
            "chiffre_affaires": float(r["chiffre_affaires"])
        }
        for r in rows
    ]


# ----------
# Top produits par chiffre d'affaires
# ----------

def get_top_revenue_products(period, limit=8, from_date=None, to_date=None):
    """Produits générant le plus de chiffre d'affaires sur la période."""

    debut, fin = period_bounds(period, from_date, to_date)

    rows = execute_select("""
        SELECT p.nom AS nom,
               COALESCE(SUM(v.quantite), 0) AS quantite_vendue,
               COALESCE(SUM(v.quantite * v.prix_unitaire_vente), 0) AS chiffre_affaires
        FROM ventes v
        JOIN produits p ON p.id = v.produit_id
        WHERE v.date_vente::date BETWEEN %s AND %s
        GROUP BY p.id, p.nom
        ORDER BY chiffre_affaires DESC
        LIMIT %s;
    """, (debut, fin, limit))

    return [
        {
            "nom": r["nom"],
            "quantite_vendue": r["quantite_vendue"],
            "chiffre_affaires": float(r["chiffre_affaires"])
        }
        for r in rows
    ]


# ----------
# Ventes par catégorie
# ----------

def get_sales_by_category(period, from_date=None, to_date=None):
    """Chiffre d'affaires et quantités vendues par catégorie."""

    debut, fin = period_bounds(period, from_date, to_date)

    rows = execute_select("""
        SELECT p.categorie AS categorie,
               COALESCE(SUM(v.quantite), 0) AS quantite,
               COALESCE(SUM(v.quantite * v.prix_unitaire_vente), 0) AS chiffre_affaires
        FROM ventes v
        JOIN produits p ON p.id = v.produit_id
        WHERE v.date_vente::date BETWEEN %s AND %s
        GROUP BY p.categorie
        ORDER BY chiffre_affaires DESC;
    """, (debut, fin))

    return [
        {
            "categorie": r["categorie"],
            "quantite": r["quantite"],
            "chiffre_affaires": float(r["chiffre_affaires"])
        }
        for r in rows
    ]


# ----------
# Évolution du stock : quantités restantes par produit
# ----------

def get_stock_levels(limit=10):
    """Quantités en stock actuelles par produit (stocks les plus bas en premier)."""

    rows = execute_select("""
        SELECT nom, quantite_stock, seuil_alerte
        FROM produits
        ORDER BY quantite_stock ASC, nom ASC
        LIMIT %s;
    """, (limit,))

    return [
        {
            "nom": r["nom"],
            "stock": r["quantite_stock"],
            "seuil": r["seuil_alerte"]
        }
        for r in rows
    ]


# ----------
# Fournisseurs les plus sollicités
# ----------

def get_top_suppliers(limit=6):
    """Fournisseurs classés par nombre de commandes et quantité totale."""

    rows = execute_select("""
        SELECT f.nom AS nom,
               COUNT(c.id) AS nb_commandes,
               COALESCE(SUM(c.quantite), 0) AS quantite_totale
        FROM fournisseurs f
        LEFT JOIN commandes c ON c.fournisseur_id = f.id
        GROUP BY f.id, f.nom
        ORDER BY nb_commandes DESC, quantite_totale DESC
        LIMIT %s;
    """, (limit,))

    return [
        {
            "nom": r["nom"],
            "nb_commandes": r["nb_commandes"],
            "quantite_totale": r["quantite_totale"]
        }
        for r in rows
    ]


# ----------
# Analyse des commandes (statuts)
# ----------

def get_orders_analysis():
    """Répartition des commandes par statut."""

    rows = execute_select("""
        SELECT statut, COUNT(*) AS nb
        FROM commandes
        GROUP BY statut;
    """)

    data = {"livree": 0, "en_attente": 0, "annulee": 0}
    for r in rows:
        data[r["statut"]] = r["nb"]

    data["total"] = sum(data.values())
    return data


# ==========================
# Notifications dynamiques
# ==========================

def execute_write(query, params=None):
    """Exécute une requête d'écriture (INSERT/UPDATE/DELETE) et COMMIT."""
    conn = psycopg2.connect(**DB_CONFIG)
    try:
        with conn.cursor() as cur:
            cur.execute(query, params)
        conn.commit()
    finally:
        conn.close()


def get_notifications(utilisateur_id):
    """Retourne les notifications du destinataire connecté
    (liste ordonnée, nombre de non lues).

    La génération est assurée côté base : déclencheurs à l'écriture sur
    produits/commandes/ventes/predictions + balayage planifié
    (cf. seed/03_migration_notifications_v2.sql). La passe de maintenance
    ci-dessous relance le balayage (péremption, dérive du stock sans
    écriture déclenchante) puis purge les notifications de plus de 30
    jours ; la garde anti-doublon SQL rend l'ensemble idempotent, et le
    panneau étant rafraîchi périodiquement par le navigateur, aucun
    ordonnanceur externe n'est requis.
    """
    execute_write(
        "SELECT generer_notifications_periodiques(); "
        "SELECT nettoyer_notifications_anciennes();"
    )

    # source_id est reconstitué depuis la colonne correspondant au type :
    # le front conserve sa logique de redirection à l'identique.
    notifications = execute_select("""
        SELECT id,
               type,
               CASE type
                   WHEN 'peremption'        THEN produit_id
                   WHEN 'stock_faible'      THEN produit_id
                   WHEN 'commande_attente'  THEN commande_id
                   WHEN 'vente_enregistree' THEN vente_id
                   ELSE prediction_id
               END AS source_id,
               titre, description, created_at, is_read
        FROM notifications
        WHERE utilisateur_id = %s
        ORDER BY created_at DESC
        LIMIT 50;
    """, (utilisateur_id,))

    unread = execute_select(
        "SELECT COUNT(*) AS n FROM notifications "
        "WHERE utilisateur_id = %s AND is_read = FALSE;",
        (utilisateur_id,),
    )[0]["n"]

    return notifications, unread


def mark_all_notifications_read(utilisateur_id):
    """Marque toutes les notifications de l'utilisateur comme lues."""
    execute_write(
        "UPDATE notifications SET is_read = TRUE "
        "WHERE utilisateur_id = %s AND is_read = FALSE;",
        (utilisateur_id,),
    )


def mark_notification_read(notif_id, utilisateur_id):
    """Marque une notification comme lue (id + destinataire) et renvoie le
    nombre de non lues restant pour cet utilisateur."""
    execute_write(
        "UPDATE notifications SET is_read = TRUE "
        "WHERE id = %s AND utilisateur_id = %s;",
        (notif_id, utilisateur_id),
    )
    return execute_select(
        "SELECT COUNT(*) AS n FROM notifications "
        "WHERE utilisateur_id = %s AND is_read = FALSE;",
        (utilisateur_id,),
    )[0]["n"]


def get_sale_details(sale_id):
    """Détails d'une vente (produit, quantité, montant, date) ou None si absente."""

    rows = execute_select("""
        SELECT v.id, p.nom AS produit, v.quantite,
               v.prix_unitaire_vente, v.date_vente
        FROM ventes v
        JOIN produits p ON p.id = v.produit_id
        WHERE v.id = %s;
    """, (sale_id,))

    if not rows:
        return None

    r = rows[0]
    return {
        "id": r["id"],
        "produit": r["produit"],
        "quantite": r["quantite"],
        "prix_unitaire": float(r["prix_unitaire_vente"]),
        "montant": round(float(r["prix_unitaire_vente"]) * r["quantite"], 2),
        "date": r["date_vente"].strftime("%d/%m/%Y"),
    }


# ==========================
# Historique des requêtes IA
# ==========================

def _json_default(obj):
    """Sérialise les types non natifs de psycopg2 (Decimal, dates, ...)."""

    if obj is None:
        return None
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, (date, datetime)):
        return obj.isoformat()
    return str(obj)


def get_default_user_id():
    """Id du premier utilisateur de rôle 'pharmacien' (ou None si aucun)."""

    rows = execute_select("""
        SELECT id
        FROM utilisateurs
        WHERE role = 'pharmacien'
        ORDER BY id ASC
        LIMIT 1;
    """)

    return rows[0]["id"] if rows else None


def authentifier_utilisateur(email, mot_de_passe):
    """Vérifie les identifiants (email + mot de passe bcrypt) en base.

    Retourne un dict utilisateur {"id", "nom", "email", "role"} si les
    identifiants sont valides, sinon None. La vérification du hash se fait
    avec bcrypt (format $2b$...) ; tout hash illisible est traité comme
    invalide (aucune exception ne remonte).
    """

    email = (email or "").strip().lower()

    if not email or not mot_de_passe:
        return None

    rows = execute_select(
        "SELECT id, nom, email, mot_de_passe_hash, role FROM utilisateurs WHERE LOWER(email) = %s;",
        (email,),
    )

    if not rows:
        return None

    row = rows[0]

    try:
        valide = bcrypt.checkpw(
            mot_de_passe.encode("utf-8"),
            row["mot_de_passe_hash"].encode("utf-8"),
        )
    except (ValueError, TypeError):
        return None

    if not valide:
        return None

    return {
        "id": row["id"],
        "nom": row["nom"],
        "email": row["email"],
        "role": row["role"],
    }


# ==========================
# Profil utilisateur
# ==========================

def _colonnes_utilisateurs():
    """Ensemble des colonnes réellement présentes dans la table utilisateurs.

    Permet de fonctionner même si les migrations (telephone, photo) n'ont
    pas encore été exécutées : les champs absents sont simplement ignorés.
    """

    rows = execute_select(
        "SELECT column_name FROM information_schema.columns WHERE table_name = 'utilisateurs';"
    )
    return {r["column_name"] for r in rows}


def get_utilisateur_profil(user_id):
    """Informations personnelles d'un utilisateur (jamais le hash du mot de passe).

    Retourne un dict {"id", "nom", "email", "role", "telephone", "photo"} ou
    None si l'utilisateur n'existe pas. Si les colonnes telephone / photo
    n'existent pas encore en base (migration non exécutée), elles valent
    respectivement "" et None.
    """

    colonnes = _colonnes_utilisateurs()

    champs = ["id", "nom", "email", "role"]
    if "telephone" in colonnes:
        champs.append("telephone")
    if "photo" in colonnes:
        champs.append("photo")

    rows = execute_select(
        f"SELECT {', '.join(champs)} FROM utilisateurs WHERE id = %s;",
        (user_id,),
    )

    if not rows:
        return None

    r = rows[0]
    return {
        "id": r["id"],
        "nom": r["nom"],
        "email": r["email"],
        "role": r["role"],
        "telephone": r.get("telephone") or "",
        "photo": r.get("photo"),
    }


def photo_disponible():
    """True si la colonne photo existe dans la table utilisateurs."""

    return "photo" in _colonnes_utilisateurs()


def email_utilise_par_autre(email, user_id):
    """True si l'email appartient déjà à un autre utilisateur (hors soi-même)."""

    rows = execute_select(
        "SELECT 1 FROM utilisateurs WHERE LOWER(email) = %s AND id <> %s LIMIT 1;",
        (email.strip().lower(), user_id),
    )
    return bool(rows)


def mettre_a_jour_profil(user_id, nom, email, telephone=None):
    """Met à jour le nom, l'email et (si disponible) le téléphone.

    Si la colonne telephone n'existe pas encore en base (migration non
    exécutée), seul le nom et l'email sont mis à jour.
    """

    if "telephone" in _colonnes_utilisateurs():
        execute_write(
            """UPDATE utilisateurs
               SET nom = %s, email = %s, telephone = %s
               WHERE id = %s;""",
            (nom.strip(), email.strip().lower(), (telephone or "").strip(), user_id),
        )
    else:
        execute_write(
            """UPDATE utilisateurs
               SET nom = %s, email = %s
               WHERE id = %s;""",
            (nom.strip(), email.strip().lower(), user_id),
        )


def mettre_a_jour_photo(user_id, photo):
    """Enregistre le chemin de la photo de profil de l'utilisateur."""

    execute_write(
        "UPDATE utilisateurs SET photo = %s WHERE id = %s;",
        (photo, user_id),
    )


def verifier_mot_de_passe(user_id, mot_de_passe):
    """Vérifie le mot de passe actuel de l'utilisateur (bcrypt).

    Retourne True si le mot de passe correspond au hash stocké, False sinon.
    Ne retourne jamais le hash ni le mot de passe.
    """

    if not mot_de_passe:
        return False

    rows = execute_select(
        "SELECT mot_de_passe_hash FROM utilisateurs WHERE id = %s;",
        (user_id,),
    )

    if not rows:
        return False

    try:
        return bcrypt.checkpw(
            mot_de_passe.encode("utf-8"),
            rows[0]["mot_de_passe_hash"].encode("utf-8"),
        )
    except (ValueError, TypeError):
        return False


def changer_mot_de_passe(user_id, nouveau_mot_de_passe):
    """Remplace le hash bcrypt (coût 12) du mot de passe de l'utilisateur."""

    nouveau_hash = bcrypt.hashpw(
        nouveau_mot_de_passe.encode("utf-8"),
        bcrypt.gensalt(rounds=12),
    ).decode("utf-8")

    execute_write(
        "UPDATE utilisateurs SET mot_de_passe_hash = %s WHERE id = %s;",
        (nouveau_hash, user_id),
    )


def _resultat_payload(resultat):
    """Structure le résultat affiché par le chatbot pour la colonne resultat_json.

    {"colonnes": [...], "lignes": [[...], ...]} — les colonnes gardent l'ordre
    exact de la requête (JSONB ne préserve pas l'ordre des clés d'un objet).
    """

    if resultat is None:
        return None

    if not resultat:
        return {"colonnes": [], "lignes": []}

    colonnes = list(resultat[0].keys())

    lignes = [
        [_json_default(row.get(col)) for col in colonnes]
        for row in resultat
    ]

    return {"colonnes": colonnes, "lignes": lignes}


def save_historique(question_nl, sql_genere, statut_validation="validee", reponse_nl=None, resultat=None, utilisateur_id=None):
    """Enregistre une conversation de l'assistant dans historique_requetes :
    la question, le SQL (traçabilité technique), le texte de la réponse générée
    et le résultat (JSON) exactement tel qu'il a été affiché par le chatbot.

    `utilisateur_id` : id de l'utilisateur connecté ; à défaut (scripts,
    tests), le premier pharmacien est utilisé."""
    if utilisateur_id is None:
        utilisateur_id = get_default_user_id()

    resultat_json = None
    if resultat is not None:
        resultat_json = json.dumps(
            _resultat_payload(resultat),
            ensure_ascii=False,
        )

    execute_write(
        "INSERT INTO historique_requetes "
        "(utilisateur_id, question_nl, sql_genere, statut_validation, reponse_nl, resultat_json) "
        "VALUES (%s, %s, %s, %s, %s, %s);",
        (utilisateur_id, question_nl, sql_genere, statut_validation, reponse_nl, resultat_json),
    )


def _serialize_historique(row):
    """Convertit une ligne brute de historique_requetes en dictionnaire JSON.

    Le SQL reste stocké en base (traçabilité) mais n'est jamais renvoyé à
    l'interface : l'historique est une archive des conversations.
    """

    dt = row.get("date_requete")

    return {
        "id": row["id"],
        "utilisateur": row["utilisateur"],
        "question": row["question_nl"],
        "reponse": row["reponse_nl"],
        "resultat": row["resultat_json"] or None,
        "date": dt.strftime("%d/%m/%Y") if dt else "",
        "heure": dt.strftime("%H:%M") if dt else "",
        "date_iso": dt.isoformat() if dt else None,
        "statut": row["statut_validation"],
    }


def get_historique(search="", page=1, per_page=10):
    """Toutes les requêtes de l'assistant, avec recherche et pagination."""

    page = max(1, int(page))
    per_page = min(max(1, int(per_page)), 50)

    where = "WHERE 1 = 1"
    params = []

    if search:
        where += " AND (h.question_nl ILIKE %s OR h.reponse_nl ILIKE %s)"
        params.append(f"%{search}%")
        params.append(f"%{search}%")

    total = execute_select(f"""
        SELECT COUNT(*) AS n
        FROM historique_requetes h
        {where};
    """, params)[0]["n"]

    offset = (page - 1) * per_page

    rows = execute_select(f"""
        SELECT h.id, h.question_nl, h.reponse_nl, h.sql_genere, h.resultat_json,
               h.date_requete, h.statut_validation,
               COALESCE(u.nom, '—') AS utilisateur
        FROM historique_requetes h
        LEFT JOIN utilisateurs u ON u.id = h.utilisateur_id
        {where}
        ORDER BY h.date_requete DESC, h.id DESC
        LIMIT %s OFFSET %s;
    """, params + [per_page, offset])

    return {
        "total": total,
        "pages": (total + per_page - 1) // per_page,
        "page": page,
        "per_page": per_page,
        "items": [_serialize_historique(r) for r in rows],
    }


def get_historique_by_id(requete_id):
    """Une requête d'historique par son id, ou None si absente."""

    rows = execute_select("""
        SELECT h.id, h.question_nl, h.reponse_nl, h.sql_genere, h.resultat_json,
               h.date_requete, h.statut_validation,
               COALESCE(u.nom, '—') AS utilisateur
        FROM historique_requetes h
        LEFT JOIN utilisateurs u ON u.id = h.utilisateur_id
        WHERE h.id = %s;
    """, (requete_id,))

    if not rows:
        return None

    return _serialize_historique(rows[0])


def delete_historique(requete_id):
    """Supprime une ligne d'historique."""

    execute_write(
        "DELETE FROM historique_requetes WHERE id = %s;",
        (requete_id,),
    )


# ----------
# Valeurs d'export : mêmes règles d'affichage que le chatbot
# (null → vide, dates ISO → JJ/MM/AAAA)
# ----------

def _format_export_value(value):
    """Met en forme une valeur comme le chatbot l'affiche dans son tableau."""

    if value is None:
        return ""

    text = str(value)

    match = re.match(r"^(\d{4})-(\d{2})-(\d{2})", text)
    if match:
        return f"{match.group(3)}/{match.group(2)}/{match.group(1)}"

    return text


def _export_table(resultat):
    """Convertit le résultat enregistré en (en-têtes, lignes) prêtes pour l'export,
    en appliquant le même format d'affichage que le chatbot.

    Formats acceptés :
    - liste de dictionnaires (format natif renvoyé par le chatbot) ;
    - dictionnaire {"colonnes": [...], "lignes": [...]}."""

    if isinstance(resultat, dict) and resultat.get("colonnes"):
        en_tetes = resultat["colonnes"]
        lignes = [
            [_format_export_value(valeur) for valeur in ligne]
            for ligne in resultat.get("lignes", [])
        ]
        return en_tetes, lignes

    if isinstance(resultat, list) and resultat and isinstance(resultat[0], dict):
        en_tetes = list(resultat[0].keys())
        lignes = [
            [_format_export_value(row.get(col)) for col in en_tetes]
            for row in resultat
        ]
        return en_tetes, lignes

    return None, []


# ----------
# Exports (une seule ligne, jamais tout l'historique)
# ----------

# Mots français sans intérêt pour un nom de fichier : interrogatifs,
# articles et prépositions courants (retirés de la question avant export).
MOTS_VIDES_EXPORT = frozenset({
    "quel", "quelle", "quels", "quelles", "qui", "que", "quoi",
    "comment", "combien", "quand", "pourquoi", "ou", "est", "sont",
    "etait", "etre", "le", "la", "les", "un", "une", "des",
    "de", "du", "au", "aux", "en", "a", "avec", "sans", "pour", "sur",
    "sous", "dans", "par", "ci", "d", "l", "c", "n", "s", "t", "j",
    "m", "q", "y",
})


def generer_nom_fichier_export(question, date_iso, extension):
    """Construit un nom de fichier lisible à partir de la question posée.

    Exemples :
        « Quels produits expirent ce mois-ci ? » → produits_expirent_ce_mois_2026-08-04.pdf
        « Quel est le stock de doliprane ? »    → stock_doliprane_2026-08-04.csv

    Nettoyage : accents et caractères spéciaux supprimés, mots vides retirés,
    espaces remplacés par des tirets bas — le résultat ne contient que
    [a-z0-9_-] (compatible Windows, Linux et macOS).
    """

    if not question:
        base = "requete"
    else:
        # 1. Accents supprimés (NFKD) puis on ne garde que l'ASCII de base
        texte = unicodedata.normalize("NFKD", question)
        texte = texte.encode("ascii", "ignore").decode("ascii").lower()

        # 2. Tout sauf lettres/chiffres devient un espace (mots séparés)
        texte = re.sub(r"[^a-z0-9]+", " ", texte)

        # 3. Mots vides retirés, le reste est assemblé par des tirets bas
        base = "_".join(
            mot for mot in texte.split() if mot not in MOTS_VIDES_EXPORT
        )

    base = base.strip("_") or "requete"

    # 4. Limite de longueur (noms Windows limités à 255 caractères)
    if len(base) > 70:
        coupe = base[:70].rsplit("_", 1)[0]
        base = coupe.rstrip("_") if len(coupe) >= 10 else base[:70]

    date_part = (date_iso or "")[:10] or date.today().isoformat()

    return f"{base}_{date_part}.{extension}"


def export_historique_csv(requete_id):
    """Contenu CSV du tableau de résultats affiché par le chatbot (ou None)."""

    item = get_historique_by_id(requete_id)

    if item is None:
        return None

    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", quoting=csv.QUOTE_MINIMAL)

    en_tetes, lignes = _export_table(item["resultat"])

    if not en_tetes:
        writer.writerow(["info"])
        writer.writerow(["Aucun résultat enregistré pour cette requête."])
        return "\ufeff" + buffer.getvalue()

    writer.writerow(en_tetes)
    for ligne in lignes:
        writer.writerow(ligne)

    return "\ufeff" + buffer.getvalue()


# ----------
# Export PDF épuré : copie fidèle de la réponse du chatbot
# ----------

# Marges et palette sobre (inspiration Stripe / Notion / Linear)
_PDF_MARGE = 20
_PDF_PIED = 15
_PDF_TEXTE      = (46, 58, 82)       # corps
_PDF_MUTED      = (122, 134, 154)    # secondaire
_PDF_EN_TETE    = (35, 47, 78)       # en-tête de tableau
_PDF_LIGNE_ALT  = (245, 248, 252)    # lignes alternées
_PDF_BORDURE    = (216, 224, 238)    # bordures fines

# Polices Unicode : Segoe UI (Windows) puis DejaVu / Liberation (Linux) ;
# repli automatique sur Helvetica (latin-1) si aucune n'est disponible.
_PDF_FONTS = [
    ("Segoe", "C:\\Windows\\Fonts\\segoeui.ttf", "C:\\Windows\\Fonts\\segoeuib.ttf"),
    ("DejaVu", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
               "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ("Liberation", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
                   "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
]

def _pdf_fonts():
    """(nom, chemin, chemin gras) de la première police Unicode disponible."""
    for nom, regular, bold in _PDF_FONTS:
        if os.path.exists(regular) and os.path.exists(bold):
            return nom, regular, bold
    return None, None, None


def _pdf_texte(value, unicode_ok):
    """Texte propre : accents conservés si une police riche est chargée,
    sinon compatible latin-1 (police de base Helvetica)."""
    texte = str(value)
    if unicode_ok:
        return texte
    return texte.encode("latin-1", errors="replace").decode("latin-1")


# Détection des colonnes numériques pour l'alignement du tableau
def _pdf_nombre(value):
    """Nombre (float) si la valeur est numérique, sinon None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float, Decimal)):
        return float(value)
    if isinstance(value, str):
        nu = value.strip().replace("\u202f", "").replace(" ", "")
        if re.fullmatch(r"-?\d+(?:[.,]\d+)?", nu):
            try:
                return float(nu.replace(",", "."))
            except ValueError:
                return None
    return None


class _RapportPDF(FPDF):
    """Document A4 sobre : pas d'en-tête (ni logo, ni nom d'application),
    pied de page discret avec la date de génération et la page."""

    def __init__(self, font_name, date_generation, heure_generation):
        super().__init__(format="A4")
        self.compress = False  # contenu lisible/vérifiable, taille négligeable
        self._font = font_name
        self._pied = f"Document généré automatiquement — {date_generation} à {heure_generation}"

    def footer(self):
        y = self.h - _PDF_PIED
        self.set_draw_color(*_PDF_BORDURE)
        self.set_line_width(0.25)
        self.line(_PDF_MARGE, y, self.w - _PDF_MARGE, y)
        self.set_y(y + 2.2)
        self.set_font(self._font, "", 7.5)
        self.set_text_color(*_PDF_MUTED)
        largeur = self.w - 2 * _PDF_MARGE
        self.cell(largeur / 2, 4, self._pied, align="L")
        self.cell(largeur / 2, 4, f"Page {self.page_no()} / {{nb}}", align="R")


def _pdf_table(pdf, font, unicode_ok, en_tetes, lignes):
    """Tableau de résultats : en-tête sombre, lignes alternées, bordures fines,
    colonnes dimensionnées au contenu, nombres alignés à droite.
    Les valeurs sont affichées telles qu'elles apparaissent dans le chatbot
    (dates déjà converties, nombres bruts, cellules vides pour NULL)."""

    largeur = pdf.w - 2 * _PDF_MARGE
    nb_colonnes = len(en_tetes)

    def largeurs_colonnes():
        max_lens = [max(len(_pdf_texte(h, unicode_ok)), 1) for h in en_tetes]
        for ligne in lignes:
            for i in range(nb_colonnes):
                if i < len(ligne):
                    max_lens[i] = max(max_lens[i], len(_pdf_texte(ligne[i], unicode_ok)))
        poids = [14 + min(m * 1.6, 44) for m in max_lens]
        total = sum(poids)
        i_max = max(range(nb_colonnes), key=lambda i: poids[i])
        if total <= largeur:
            poids[i_max] += largeur - total
        else:
            facteur = largeur / total
            poids = [max(10, p * facteur) for p in poids]
            poids[i_max] += largeur - sum(poids)
        return poids

    col_w = largeurs_colonnes()

    # Colonnes entièrement numériques → alignées à droite
    numeriques = [True] * nb_colonnes
    for ligne in lignes:
        for i in range(nb_colonnes):
            v = ligne[i] if i < len(ligne) else ""
            if str(v).strip() and _pdf_nombre(v) is None:
                numeriques[i] = False

    def hauteur_ligne(cellules):
        pdf.set_font(font, "", 8.5)
        hauteurs = [
            pdf.multi_cell(col_w[i] - 3.2, 4.6,
                           _pdf_texte(cellules[i], unicode_ok),
                           dry_run=True, output=MethodReturnValue.HEIGHT) + 2.4
            for i in range(min(len(cellules), nb_colonnes))
        ]
        return max(hauteurs) if hauteurs else 6

    def en_tetes_du_tableau(y):
        pdf.set_font(font, "B", 8.5)
        h = max(hauteur_ligne(en_tetes), 7.5)
        pdf.set_fill_color(*_PDF_EN_TETE)
        pdf.set_draw_color(*_PDF_EN_TETE)
        pdf.rect(_PDF_MARGE, y, largeur, h, "DF")
        pdf.set_text_color(255, 255, 255)
        x = _PDF_MARGE
        for i, txt in enumerate(en_tetes):
            pdf.set_xy(x + 1.6, y + 1)
            pdf.multi_cell(col_w[i] - 3.2, 4.6, _pdf_texte(txt, unicode_ok),
                           align="C", new_x="RIGHT", new_y="TOP")
            x += col_w[i]
        return y + h

    y = en_tetes_du_tableau(pdf.get_y())
    pdf.set_font(font, "", 8.5)
    pdf.set_text_color(*_PDF_TEXTE)

    fill = False
    for ligne in lignes:
        h = hauteur_ligne(ligne)

        # Nouvelle page : l'en-tête du tableau est redessiné
        if y + h > pdf.page_break_trigger:
            pdf.add_page()
            y = en_tetes_du_tableau(pdf.get_y())

        pdf.set_fill_color(*(_PDF_LIGNE_ALT if fill else (255, 255, 255)))
        pdf.set_draw_color(*_PDF_BORDURE)
        pdf.rect(_PDF_MARGE, y, largeur, h, "DF")

        x = _PDF_MARGE
        for i in range(nb_colonnes):
            txt = ligne[i] if i < len(ligne) else ""
            pdf.set_xy(x + 1.6, y + 1.1)
            pdf.multi_cell(col_w[i] - 3.2, 4.6, _pdf_texte(txt, unicode_ok),
                           align="R" if numeriques[i] else "L",
                           new_x="RIGHT", new_y="TOP")
            x += col_w[i]

        y += h
        fill = not fill


def export_historique_pdf(requete_id):
    """PDF épuré : copie fidèle de la réponse affichée dans le chatbot.

    Contenu unique :
    - la réponse de l'assistant (texte tel qu'affiché dans le chat) ;
    - le tableau de résultats tel qu'il apparaît dans le chatbot (seulement
      s'il contient au moins 2 colonnes et 1 ligne — comme dans le chat) ;
    - la date et l'heure de génération en pied de page.

    Aucun titre, identifiant, question, résumé ou recommandation.
    Retourne les octets PDF, ou None si la requête n'existe pas."""

    item = get_historique_by_id(requete_id)

    if item is None:
        return None

    font_name, font_regular, font_bold = _pdf_fonts()
    unicode_ok = font_name is not None

    maintenant = datetime.now()
    pdf = _RapportPDF(font_name or "Helvetica",
                      maintenant.strftime("%d/%m/%Y"),
                      maintenant.strftime("%H:%M"))
    pdf.set_auto_page_break(auto=True, margin=24)
    pdf.set_left_margin(_PDF_MARGE)
    pdf.set_right_margin(_PDF_MARGE)
    if unicode_ok:
        pdf.add_font(font_name, "", font_regular)
        pdf.add_font(font_name, "B", font_bold)
    font = font_name or "Helvetica"
    pdf.add_page()

    # --- Réponse de l'assistant (même texte que la bulle du chatbot) ---
    reponse = (item.get("reponse") or "").strip()
    if reponse:
        pdf.set_font(font, "", 10.5)
        pdf.set_text_color(*_PDF_TEXTE)
        pdf.multi_cell(0, 5.6, _pdf_texte(reponse, unicode_ok),
                       new_x="LMARGIN", new_y="NEXT")
        pdf.ln(5)

    # --- Tableau de résultats (comme dans le chat : ≥ 2 colonnes) ---
    en_tetes, lignes = _export_table(item["resultat"])
    if en_tetes and len(en_tetes) >= 2 and lignes:
        _pdf_table(pdf, font, unicode_ok, en_tetes, lignes)

    pdf.alias_nb_pages("{nb}")
    return pdf.output(dest="S")


def test_connection():
    try:

        result = execute_select(
            "SELECT COUNT(*) AS nb_produits FROM produits;"
        )

        print("Connexion réussie :", result)

        print(get_dashboard_stats())

    except Exception as e:

        print("Erreur :", e)


if __name__ == "__main__":
    test_connection()