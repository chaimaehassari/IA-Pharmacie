import os
from dotenv import load_dotenv

load_dotenv(override=True)

import pandas as pd
from flask import Flask, render_template, request, jsonify, send_file, session, redirect, url_for
from io import BytesIO
from llm import ask
from prediction_service import PredictionService, PredictionServiceError, get_service
from predictions_overview import overview
from product_forecasting import obtenir_previsions_produits
from seasonal_analysis import analyser as analyser_saisonnalite
from stock_prediction import analyser as analyser_stock
from split_dataset import charger_dataset
from database import (
    get_dashboard_stats,
    get_revenue_trend,
    get_category_distribution,
    get_low_stock_products,
    get_expiring_products,
    get_recent_orders,
    get_mini_stats,
    get_sales_evolution,
    get_sales_comparison,
    get_sales_by_category_evolution,
    get_sales_comparison_by_period,
    get_top_sold_products,
    get_top_revenue_products,
    get_sales_by_category,
    get_stock_levels,
    get_top_suppliers,
    get_orders_analysis,
    get_all_alert_products,
    get_expiring_products_all,
    get_all_orders,
    get_notifications,
    mark_all_notifications_read,
    mark_notification_read,
    get_sale_details,
    get_historique,
    get_historique_by_id,
    delete_historique,
    export_historique_csv,
    export_historique_pdf,
    generer_nom_fichier_export,
    authentifier_utilisateur,
    get_utilisateur_profil,
    email_utilise_par_autre,
    mettre_a_jour_profil,
    verifier_mot_de_passe,
    changer_mot_de_passe,
    photo_disponible,
    mettre_a_jour_photo,
)
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, ".env"))

app = Flask(__name__)

# Session sécurisée : clé depuis l'environnement (sinon clé de repli pour dev)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-cle-de-repli-a-changer")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_NAME"] = "ia_pharmacie_session"

# Fichiers statiques : toujours revalider (aucune copie périmée en cache navigateur)
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0


@app.before_request
def require_login():
    """Garde d'authentification : toute page ou API exige une session active,
    sauf la page de connexion et les fichiers statiques."""

    public_paths = ("/login", "/static/")

    if request.path.startswith(public_paths):
        return None

    if session.get("user_id"):
        return None

    if request.path.startswith("/api/"):
        return jsonify({"error": "Authentification requise."}), 401

    return redirect(url_for("login"))


# Pages HTML : jamais mises en cache (cache heuristique du navigateur responsable
# de pages /chatbot vides avec une ancienne version des assets)
@app.after_request
def no_cache(response):
    if response.mimetype == "text/html":
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response


@app.context_processor
def inject_utilisateur():
    """Met le nom et l'email de l'utilisateur connecté à disposition de tous
    les gabarits (affichés dans la carte profil de la sidebar)."""

    return {
        "user": {
            "nom": session.get("user_nom", ""),
            "email": session.get("user_email", ""),
        }
    }


# ==========================
# Authentification
# ==========================

@app.route("/login", methods=["GET"])
def login():
    """Page de connexion (déjà connecté → redirection vers l'application)."""

    if session.get("user_id"):
        return redirect(url_for("home"))

    return render_template("login.html")


@app.route("/login", methods=["POST"])
def login_submit():
    """Vérifie les identifiants (email + mot de passe) dans PostgreSQL."""

    data = request.get_json(silent=True) or {}

    email = data.get("email", "")
    mot_de_passe = data.get("mot_de_passe", "")

    utilisateur = authentifier_utilisateur(email, mot_de_passe)

    if utilisateur is None:
        return jsonify({"error": "Adresse email ou mot de passe incorrect."}), 401

    session.clear()
    session["user_id"] = utilisateur["id"]
    session["user_nom"] = utilisateur["nom"]
    session["user_email"] = utilisateur["email"]
    session.permanent = True

    return jsonify({
        "ok": True,
        "utilisateur": {
            "nom": utilisateur["nom"],
            "email": utilisateur["email"],
        },
    })


@app.route("/logout", methods=["POST"])
def logout():
    """Déconnexion : détruit la session et retourne à la page de connexion."""

    session.clear()
    return jsonify({"ok": True})


# ==========================
# Profil utilisateur
# ==========================

PHOTO_DOSSIER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "uploads")
PHOTO_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
PHOTO_TAILLE_MAX = 2 * 1024 * 1024  # 2 Mo


def enregistrer_photo(user_id, fichier):
    """Enregistre la photo de profil sous un nom unique et sécurisé.

    Retourne le chemin relatif du dossier statique (ex. "uploads/profil_3_....png"),
    jamais le nom d'origine fourni par le client.
    """

    import time

    os.makedirs(PHOTO_DOSSIER, exist_ok=True)

    ext = os.path.splitext(fichier.filename or "")[1].lower()
    nom = f"profil_{user_id}_{int(time.time())}{ext}"
    chemin = os.path.join(PHOTO_DOSSIER, nom)

    fichier.save(chemin)
    return f"uploads/{nom}"


def supprimer_photo_existante(user_id, nouvelle_photo):
    """Supprime l'ancienne photo de profil du disque (si elle est dans uploads/)."""

    utilisateur = get_utilisateur_profil(user_id) or {}
    ancienne = utilisateur.get("photo")

    if not ancienne or ancienne == nouvelle_photo:
        return

    chemin = os.path.join(PHOTO_DOSSIER, os.path.basename(ancienne))
    if os.path.isfile(chemin):
        try:
            os.remove(chemin)
        except OSError:
            pass


@app.route("/api/profile", methods=["GET"])
def api_profile():
    """Informations personnelles de l'utilisateur connecté (sans mot de passe)."""

    utilisateur = get_utilisateur_profil(session["user_id"])

    if utilisateur is None:
        return jsonify({"error": "Utilisateur introuvable."}), 404

    return jsonify({
        "ok": True,
        "utilisateur": {
            "nom": utilisateur["nom"],
            "email": utilisateur["email"],
            "role": utilisateur["role"],
            "telephone": utilisateur["telephone"],
            "photo": (
                url_for("static", filename=utilisateur["photo"])
                if utilisateur.get("photo")
                else None
            ),
        },
    })


@app.route("/api/profile", methods=["POST"])
def api_profile_update():
    """Met à jour le nom, l'email, le téléphone (si disponible) et la photo.

    Accepte du JSON (nom / email / telephone) comme du multipart
    (ajout de la photo de profil).
    """

    data = request.get_json(silent=True)
    if data is None:
        data = request.form

    nom = (data.get("nom") or "").strip()
    email = (data.get("email") or "").strip().lower()
    telephone = (data.get("telephone") or "").strip()

    if not nom:
        return jsonify({"error": "Le nom est obligatoire."}), 400

    if "@" not in email or len(email) < 3:
        return jsonify({"error": "Adresse email invalide."}), 400

    if email_utilise_par_autre(email, session["user_id"]):
        return jsonify({"error": "Cette adresse email est déjà utilisée par un autre compte."}), 400

    photo = None
    fichier = request.files.get("photo")

    if fichier and fichier.filename:
        if not photo_disponible():
            return jsonify({"error": "Le changement de photo nécessite la mise à jour de la base (migration non appliquée)."}), 400

        ext = os.path.splitext(fichier.filename)[1].lower()
        if ext not in PHOTO_EXTENSIONS:
            return jsonify({"error": "Format de photo non accepté (JPG, PNG, WEBP ou GIF)."}), 400

        fichier.stream.seek(0, os.SEEK_END)
        taille = fichier.stream.tell()
        fichier.stream.seek(0)

        if taille > PHOTO_TAILLE_MAX:
            return jsonify({"error": "La photo dépasse 2 Mo."}), 400

        photo = enregistrer_photo(session["user_id"], fichier)
        supprimer_photo_existante(session["user_id"], photo)
        mettre_a_jour_photo(session["user_id"], photo)

    mettre_a_jour_profil(session["user_id"], nom, email, telephone)

    # La sidebar et le menu profil affichent nom / email : session à jour
    session["user_nom"] = nom
    session["user_email"] = email

    return jsonify({"ok": True, "message": "Informations mises à jour."})


@app.route("/api/profile/password", methods=["POST"])
def api_profile_password():
    """Change le mot de passe après vérification du mot de passe actuel.

    Le mot de passe actuel n'est jamais renvoyé au client : seule une
    vérification bcrypt côté serveur est effectuée.
    """

    data = request.get_json(silent=True) or {}

    actuel = data.get("mot_de_passe_actuel", "")
    nouveau = data.get("nouveau_mot_de_passe", "")
    confirmation = data.get("confirmation", "")

    if not verifier_mot_de_passe(session["user_id"], actuel):
        return jsonify({"error": "Le mot de passe actuel est incorrect."}), 400

    if len(nouveau) < 6:
        return jsonify({"error": "Le nouveau mot de passe doit contenir au moins 6 caractères."}), 400

    if nouveau != confirmation:
        return jsonify({"error": "Les nouveaux mots de passe ne correspondent pas."}), 400

    if verifier_mot_de_passe(session["user_id"], nouveau):
        return jsonify({"error": "Le nouveau mot de passe doit être différent du mot de passe actuel."}), 400

    changer_mot_de_passe(session["user_id"], nouveau)

    return jsonify({"ok": True, "message": "Mot de passe modifié avec succès."})


# ==========================
# Pages
# ==========================

@app.route("/")
def home():
    return render_template("dashboard.html")


@app.route("/chatbot")
def chatbot():
    return render_template("chat.html")


@app.route("/analytics")
def analytics():
    return render_template("analytics.html")


@app.route("/predictions")
def predictions():
    return render_template("predictions.html")


@app.route("/predictions/stock-risk")
def predictions_stock_risk():
    return render_template("stock_risk.html")


@app.route("/predictions/saison")
def predictions_saison():
    return render_template("saison.html")


@app.route("/history")
def history():
    return render_template("history.html")


@app.route("/alerts")
def alerts():
    return render_template("alerts.html")


@app.route("/expiration")
def expiration():
    return render_template("expiration.html")


@app.route("/commandes")
def commandes():
    return render_template("commandes.html")


# ==========================
# API Dashboard
# ==========================

@app.route("/dashboard", methods=["GET"])
def dashboard():

    try:
        return jsonify(get_dashboard_stats())

    except Exception as e:
        return jsonify({
            "error": "Données indisponibles. Réessayez plus tard."
        }), 500


@app.route("/api/dashboard/trend", methods=["GET"])
def dashboard_trend():

    try:
        return jsonify(get_revenue_trend())

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


@app.route("/api/dashboard/categories", methods=["GET"])
def dashboard_categories():

    try:
        return jsonify(get_category_distribution())

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


@app.route("/api/dashboard/low-stock", methods=["GET"])
def dashboard_low_stock():

    try:
        return jsonify(get_low_stock_products())

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


@app.route("/api/dashboard/expiring", methods=["GET"])
def dashboard_expiring():

    try:
        return jsonify(get_expiring_products())

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


@app.route("/api/dashboard/orders", methods=["GET"])
def dashboard_orders():

    try:
        return jsonify(get_recent_orders())

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


@app.route("/api/dashboard/mini-stats", methods=["GET"])
def dashboard_mini_stats():

    try:
        return jsonify(get_mini_stats())

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


# ==========================
# API Listes détaillées
# ==========================

@app.route("/api/alerts", methods=["GET"])
def api_alerts():
    """Produits en alerte de stock (recherche, tri, pagination)."""

    try:
        return jsonify(get_all_alert_products(
            search=request.args.get("search", ""),
            sort=request.args.get("sort", "urgence"),
            page=request.args.get("page", 1),
            per_page=request.args.get("per_page", 10),
        ))

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


@app.route("/api/expiring", methods=["GET"])
def api_expiring():
    """Produits proches de la péremption (recherche, tri)."""

    try:
        return jsonify(get_expiring_products_all(
            search=request.args.get("search", ""),
            sort=request.args.get("sort", "date"),
            days=request.args.get("days", 90),
        ))

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


@app.route("/api/orders", methods=["GET"])
def api_orders():
    """Toutes les commandes (recherche, filtre statut, pagination)."""

    try:
        return jsonify(get_all_orders(
            search=request.args.get("search", ""),
            statut=request.args.get("statut", ""),
            page=request.args.get("page", 1),
            per_page=request.args.get("per_page", 10),
        ))

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


# ==========================
# API Analytics
# ==========================

# Paramètres communs : ?period=today|week|month|year|custom
# (+ &from=YYYY-MM-DD &to=YYYY-MM-DD en mode custom)

@app.route("/api/analytics/evolution", methods=["GET"])
def analytics_evolution():
    """Ventes groupées par jour / semaine / mois / année (?grouping=day)."""

    try:
        return jsonify(get_sales_evolution(
            period=request.args.get("period", "year"),
            grouping=request.args.get("grouping", "month"),
            from_date=request.args.get("from"),
            to_date=request.args.get("to"),
        ))

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


@app.route("/api/analytics/comparison", methods=["GET"])
def analytics_comparison():
    """Comparaison de la période courante avec la période précédente."""

    try:
        return jsonify(get_sales_comparison(
            period=request.args.get("period", "year"),
            from_date=request.args.get("from"),
            to_date=request.args.get("to"),
        ))

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


@app.route("/api/analytics/category-evolution", methods=["GET"])
def analytics_category_evolution():
    """Évolution du chiffre d'affaires par catégorie."""

    try:
        return jsonify(get_sales_by_category_evolution(
            period=request.args.get("period", "year"),
            grouping=request.args.get("grouping", "month"),
            from_date=request.args.get("from"),
            to_date=request.args.get("to"),
        ))

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


@app.route("/api/analytics/comparison-by-period", methods=["GET"])
def analytics_comparison_by_period():
    """Comparaison des ventes par période (actuelle vs précédente, point à point)."""

    try:
        return jsonify(get_sales_comparison_by_period(
            period=request.args.get("period", "year"),
            from_date=request.args.get("from"),
            to_date=request.args.get("to"),
        ))

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


@app.route("/api/analytics/top-products", methods=["GET"])
def analytics_top_products():
    """Top produits les plus vendus (quantité)."""

    try:
        return jsonify(get_top_sold_products(
            period=request.args.get("period", "year"),
            from_date=request.args.get("from"),
            to_date=request.args.get("to"),
        ))

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


@app.route("/api/analytics/top-revenue", methods=["GET"])
def analytics_top_revenue():
    """Produits générant le plus de chiffre d'affaires."""

    try:
        return jsonify(get_top_revenue_products(
            period=request.args.get("period", "year"),
            from_date=request.args.get("from"),
            to_date=request.args.get("to"),
        ))

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


@app.route("/api/analytics/sales-by-category", methods=["GET"])
def analytics_sales_by_category():
    """Ventes par catégorie."""

    try:
        return jsonify(get_sales_by_category(
            period=request.args.get("period", "year"),
            from_date=request.args.get("from"),
            to_date=request.args.get("to"),
        ))

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


@app.route("/api/analytics/stock", methods=["GET"])
def analytics_stock():
    """Niveaux de stock par produit."""

    try:
        return jsonify(get_stock_levels())

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


@app.route("/api/analytics/suppliers", methods=["GET"])
def analytics_suppliers():
    """Fournisseurs les plus sollicités."""

    try:
        return jsonify(get_top_suppliers())

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


@app.route("/api/analytics/orders", methods=["GET"])
def analytics_orders():
    """Analyse des commandes par statut."""

    try:
        return jsonify(get_orders_analysis())

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


# ==========================
# API Notifications
# ==========================

@app.route("/api/notifications", methods=["GET"])
def api_notifications():
    """Notifications générées depuis les données réelles de la base."""

    try:
        notifications, unread = get_notifications(session["user_id"])
        return jsonify({
            "notifications": notifications,
            "unread": unread,
        })

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


@app.route("/api/notifications/read-all", methods=["POST"])
def api_notifications_read_all():
    """Marque toutes les notifications comme lues."""

    try:
        mark_all_notifications_read(session["user_id"])
        return jsonify({"ok": True, "unread": 0})

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


@app.route("/api/notifications/read", methods=["POST"])
def api_notifications_read():
    """Marque une seule notification comme lue (corps JSON : {"id": <id>})."""

    try:
        data = request.get_json(silent=True) or {}
        notif_id = data.get("id")

        if not isinstance(notif_id, int) or isinstance(notif_id, bool) or notif_id < 1:
            return jsonify({"error": "Champ 'id' invalide."}), 400

        unread = mark_notification_read(notif_id, session["user_id"])
        return jsonify({"ok": True, "unread": unread})

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


@app.route("/api/vente/<int:sale_id>", methods=["GET"])
def api_vente_detail(sale_id):
    """Détails d'une vente (cible de redirection depuis une notification)."""

    try:
        sale = get_sale_details(sale_id)

        if sale is None:
            return jsonify({"error": "Vente introuvable."}), 404

        return jsonify({"sale": sale})

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


# ==========================
# API Historique des requêtes
# ==========================

@app.route("/api/history", methods=["GET"])
def api_history():
    """Historique des requêtes de l'assistant (recherche, pagination)."""

    try:
        return jsonify(get_historique(
            search=request.args.get("search", ""),
            page=request.args.get("page", 1),
            per_page=request.args.get("per_page", 10),
        ))

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


@app.route("/api/history/<int:requete_id>", methods=["GET"])
def api_history_detail(requete_id):
    """Une seule requête d'historique par son id."""

    try:
        item = get_historique_by_id(requete_id)

        if item is None:
            return jsonify({"error": "Requête introuvable."}), 404

        return jsonify(item)

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


@app.route("/api/history/<int:requete_id>", methods=["DELETE"])
def api_history_delete(requete_id):
    """Supprime une seule ligne d'historique."""

    try:
        if get_historique_by_id(requete_id) is None:
            return jsonify({"error": "Requête introuvable."}), 404

        delete_historique(requete_id)
        return jsonify({"ok": True})

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


@app.route("/api/history/<int:requete_id>/export/csv", methods=["GET"])
def api_history_export_csv(requete_id):
    """Télécharge une seule requête d'historique au format CSV."""

    try:
        item = get_historique_by_id(requete_id)

        if item is None:
            return jsonify({"error": "Requête introuvable."}), 404

        content = export_historique_csv(requete_id)
        filename = generer_nom_fichier_export(item["question"], item["date_iso"], "csv")

        return send_file(
            BytesIO(content.encode("utf-8")),
            mimetype="text/csv; charset=utf-8",
            as_attachment=True,
            download_name=filename,
        )

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


@app.route("/api/history/<int:requete_id>/export/pdf", methods=["GET"])
def api_history_export_pdf(requete_id):
    """Télécharge une seule requête d'historique au format PDF."""

    try:
        item = get_historique_by_id(requete_id)

        if item is None:
            return jsonify({"error": "Requête introuvable."}), 404

        content = export_historique_pdf(requete_id)
        filename = generer_nom_fichier_export(item["question"], item["date_iso"], "pdf")

        # send_file + BytesIO garantit une réponse de téléchargement complète
        # (Content-Length exact, octets PDF non altérés, nom de fichier propre).
        return send_file(
            BytesIO(bytes(content)),
            mimetype="application/pdf",
            as_attachment=True,
            download_name=filename,
        )

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


# ==========================
# API Predictions
# ==========================

@app.route("/api/predictions", methods=["GET"])
def api_predictions():
    """Prévisions futures des ventes mensuelles via le PredictionService.

    La page /predictions ne touche ni à Prophet ni à PostgreSQL : elle
    interroge uniquement ce service (architecture Application → Prediction
    Service → Prophet).
    """

    try:
        periods = request.args.get("periods", 3)
        periods = int(periods) if isinstance(periods, str) else periods
        if not isinstance(periods, int) or isinstance(periods, bool) \
                or not (1 <= periods <= 12):
            raise ValueError("`periods` doit être un entier entre 1 et 12.")

        service = PredictionService()

        ref = request.args.get("ref")
        if ref:
            service.mois_reference = ref

        resultat = service.predict(periods=periods)

        return jsonify(resultat)

    except (ValueError, TypeError) as e:
        return jsonify({"error": f"Paramètre invalide : {e}"}), 400

    except PredictionServiceError as e:
        return jsonify({"error": "Prévisions indisponibles pour le moment. Réessayez plus tard."}), 503

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


@app.route("/api/predictions/data", methods=["GET"])
def api_predictions_data():
    """Module complet d'aide à la décision de la page Predictions.

    Assemble :
      - la prévision globale des ventes mensuelles (PredictionService) ;
      - l'évolution historique ;
      - les prévisions par produit (product_forecasting, cache persistant) ;
      - l'analyse saisonnière (seasonal_analysis) ;
      - l'état du stock et le risque de rupture (stock_prediction).

    Paramètres :
      - periods : 1 à 12 mois par défaut (3) ;
      - ref : mois de référence YYYY-MM (tests uniquement).
    """

    try:
        periods = request.args.get("periods", 3)
        periods = int(periods) if isinstance(periods, str) else periods
        if not isinstance(periods, int) or isinstance(periods, bool) \
                or not (1 <= periods <= 12):
            raise ValueError("`periods` doit être un entier entre 1 et 12.")

        service = PredictionService()
        ref = request.args.get("ref")
        if ref:
            service.mois_reference = ref

        # 1. Prévision globale
        prevision_globale = service.predict(periods=periods)

        # 2. Évolution historique (mêmes données que le forecast global)
        df = charger_dataset()
        df["ds"] = pd.to_datetime(df["ds"], errors="coerce")
        df = df.dropna(subset=["ds"]).sort_values("ds")
        mois_courant = str(service.mois_reference
                           if service.mois_reference is not None
                           else pd.Timestamp.now().to_period("M"))
        if str(df["ds"].max().to_period("M")) == mois_courant:
            df = df[df["ds"].dt.to_period("M").astype(str) < mois_courant]
        evolution = {
            "historique": [
                {"date": r.ds.strftime("%Y-%m"), "valeur": float(r.y)}
                for r in df.itertuples(index=False)
            ],
            "previsions": prevision_globale["forecast"],
        }

        # 3. Prévisions par produit (cache persistant)
        prevs_produits = obtenir_previsions_produits(periods, ref)

        # 4. Saisonnalité (mois complets uniquement)
        saisons = analyser_saisonnalite(ref)

        # 5. Stock et risque de rupture
        stock = analyser_stock(prevs_produits, ref)

        # Fusion produit = prévisions + stock
        stock_by_id = {p["id"]: p for p in stock["produits"]}
        produits = []
        for p in prevs_produits["produits"]:
            s = stock_by_id.get(p["id"], {})
            produits.append({**p, "stock_info": s})

        # 6. Résumé (calculé côté backend, jamais codé en dur)
        fc = prevision_globale["forecast"]
        tendance = ((fc[-1]["prediction"] - fc[0]["prediction"])
                    / fc[0]["prediction"] * 100) if fc[0]["prediction"] else 0.0
        rapides = [p for p in prevs_produits["produits"]
                   if p.get("forecast")]
        produit_prevu_top = max(
            rapides,
            key=lambda p: p["forecast"][0]["prediction"],
            default=None,
        )
        produit_historique_top = max(
            rapides,
            key=lambda p: p["historique"]["total"],
            default=None,
        )
        surveiller = [p for p in stock["produits"]
                      if p["niveau"] in ("rupture", "faible")][:6]

        resume = {
            "tendance_pct": round(tendance, 1),
            "saison_la_plus_active": saisons["saison_la_plus_active"],
            "produit_prevu_top": {
                "nom": produit_prevu_top["nom"],
                "demande": round(produit_prevu_top["forecast"][0]["prediction"]),
            } if produit_prevu_top else None,
            "produit_historique_top": {
                "nom": produit_historique_top["nom"],
                "total": int(produit_historique_top["historique"]["total"]),
            } if produit_historique_top else None,
            "a_surveiller": [
                {"nom": p["nom"], "niveau": p["niveau"],
                 "stock": p["stock"], "besoin": p["besoin_reappro"]}
                for p in surveiller
            ],
        }

        return jsonify({
            "generated_at": prevs_produits["generated_at"],
            "mois_reference": prevs_produits["mois_reference"],
            "dernier_mois_complet": prevs_produits["dernier_mois_complet"],
            "periods": periods,
            "prevision_globale": prevision_globale,
            "tendance_pct": resume["tendance_pct"],
            "evolution": evolution,
            "saisons": saisons,
            "produits": produits,
            "stock": stock,
            "resume": resume,
        })

    except (ValueError, TypeError) as e:
        return jsonify({"error": f"Paramètre invalide : {e}"}), 400

    except PredictionServiceError as e:
        return jsonify({"error": "Prévisions indisponibles pour le moment. Réessayez plus tard."}), 503

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


@app.route("/api/predictions/overview", methods=["GET"])
def api_predictions_overview():
    """Vue rapide de la page Prédictions (version décision).

    Assemble : semaine courante, estimation hebdomadaire (moyenne des
    dernières semaines complètes réelles), mois courant (PredictionService),
    saison actuelle + demande saisonnière, produits à risque cette
    semaine (stock réel vs demande hebdomadaire estimée), prochaines
    prévisions et évolution historique.

    Paramètre de test : `ref=YYYY-MM-DD` simule la date système (le mois
    du PredictionService est dérivé de la même date).
    """

    try:
        ref = request.args.get("ref")

        # Service partagé : le mois de référence est simulable pour les
        # tests (règle « ref ») puis réinitialisé à la date réelle.
        service = get_service()
        if ref:
            pd.Timestamp(ref)  # valide le format de date
            service.mois_reference = ref[:7]
        else:
            service.mois_reference = None

        return jsonify(overview(ref))

    except (ValueError, TypeError) as e:
        return jsonify({"error": f"Paramètre invalide : {e}"}), 400

    except PredictionServiceError as e:
        return jsonify({"error": "Prévisions indisponibles pour le moment. Réessayez plus tard."}), 503

    except Exception as e:
        return jsonify({"error": "Données indisponibles. Réessayez plus tard."}), 500


# ==========================
# API Chatbot
# ==========================

@app.route("/chat", methods=["POST"])
def chat():

    data = request.get_json(silent=True) or {}

    question = data.get("question", "")

    if not question:
        return jsonify({
            "error": "Veuillez saisir une question."
        }), 400

    try:

        # Contexte prédictif : la dernière question Prediction est conservée
        # en session pour résoudre les relances courtes (« Et pour l'été ? »).
        contexte = session.get("chat_derniere_question") if session else None
        result = ask(question,
                     contexte_question=contexte,
                     utilisateur_id=session.get("user_id"))

        if result.get("sql") == "PREDICTION" and "error" not in result:
            session["chat_derniere_question"] = question

        return jsonify(result)

    except Exception as e:
        print(f"[CHAT] Erreur interne : {type(e).__name__}: {e}")  # log développeur
        return jsonify({
            "error": "Une erreur est survenue. Veuillez reformuler votre demande."
        }), 500


# ==========================
# Main
# ==========================

if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG", "0") == "1")