"""
Validation automatique — Étape 8 : Intégration Prediction dans le chatbot.

Vérifie :
  1. la détection d'intention (questions SQL NON interceptées, questions
     Prediction interceptées) ;
  2. les réponses de chaque catégorie (globale, produit, saison, risque,
     réapprovisionnement, semaine, produit introuvable, données
     insuffisantes) ;
  3. la sécurité (aucun SQL arbitraire exécuté, injection rejetée) ;
  4. l'horizon dynamique (mois prochain / ce mois / 6 mois...) ;
  5. la non-régression du pipeline SQL (questions métier réelles, LLM +
     PostgreSQL) — nécessite la clé GROQ_API_KEY et la base accessible.

Exécution :
    python app/test_chatbot_prediction.py
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))

from chatbot_prediction import (
    MESSAGE_DONNEES_INSUFFISANTES,
    MESSAGE_PREVISION_IMPOSSIBLE,
    MESSAGE_PRODUIT_INTROUVABLE,
    SQL_MARQUEUR_PREDICTION,
    est_question_prediction,
    traiter_question_prediction,
)

NB_PASS = 0
NB_ECHEC = 0


def verifier(condition: bool, description: str) -> None:
    global NB_PASS, NB_ECHEC
    if condition:
        NB_PASS += 1
        print(f"PASS {description}")
    else:
        NB_ECHEC += 1
        print(f"FAIL {description}")


def tester_detection() -> None:
    """1. Détection d'intention : routage correct Prediction vs SQL."""

    print("\n--- 1. Détection d'intention ---")

    questions_sql = [
        "Quelles sont les ventes du mois ?",
        "Quelles sont les ventes d'aujourd'hui ?",
        "Quels produits sont en rupture de stock ?",
        "Quels produits expirent bientôt ?",
        "Quels produits sont en surstock ?",
        "Quel est le stock du Doliprane ?",
        "Quelles sont les commandes du mois dernier ?",
        "Quelle est la date de livraison prévue de ma commande ?",
        "Quel est le chiffre d'affaires du mois dernier ?",
        "Quelle est la valeur du stock ?",
        "Combien de ventes en 2025 ?",
        "Quel est le statut de la commande ?",
        "Qui a commandé du Doliprane ?",
        "Quels sont les produits les plus vendus ?",
    ]
    for q in questions_sql:
        verifier(not est_question_prediction(q), f"SQL non intercepté : {q}")

    questions_prediction = [
        "Quelles sont les prévisions de ventes ?",
        "Quelles seront les ventes le mois prochain ?",
        "Combien de ventes le mois prochain ?",
        "Quels produits seront en rupture de stock ?",
        "Quand le stock va finir ?",
        "Quand le stock du Betadine va-t-il finir ?",
        "Quels produits vont manquer ?",
        "Combien de Doliprane commander ?",
        "Quelles ventes sont prévues cet été ?",
        "Quelle est la prévision pour le Doliprane ?",
        "Le Doliprane va-t-il manquer ?",
        "Combien de Gaviscon vendre le mois prochain ?",
        "Quels produits sont en hausse cet hiver ?",
        "Quel est le risque de rupture ?",
        "Quelles seront les ventes de la semaine prochaine ?",
        "Quelle est la prévision pour le produit Bidule ?",
        "Quel est le risque de rupture de stock du Betadine ?",
    ]
    for q in questions_prediction:
        verifier(est_question_prediction(q), f"Prediction interceptée : {q}")


def tester_reponses() -> None:
    """2. Réponses des services (valeurs réelles, aucun détail technique)."""

    print("\n--- 2. Réponses Prediction ---")

    r = traiter_question_prediction("Quelles seront les ventes le mois prochain ?")
    verifier("error" not in r, "Globale : pas d'erreur")
    verifier(r.get("sql") == SQL_MARQUEUR_PREDICTION, "Globale : marqueur PREDICTION")
    verifier("environ" in (r.get("answer") or ""), "Globale : réponse avec estimation")
    verifier("septembre" in (r.get("answer") or ""), "Globale : mois prochain dynamique")

    r = traiter_question_prediction("Quelles ventes sont prévues ce mois-ci ?")
    verifier("août 2026" in (r.get("answer") or ""), "Ce mois : août 2026 (mois courant)")

    r = traiter_question_prediction("Quelles sont les prévisions pour les six prochains mois ?")
    verifier("janvier 2027" in (r.get("answer") or ""), "6 mois : horizon couvert jusqu'en janvier 2027")

    r = traiter_question_prediction("Quelle est la prévision pour le Doliprane ?")
    verifier("Doliprane" in (r.get("answer") or ""), "Produit : nom trouvé")
    verifier("fourchette estimée" in (r.get("answer") or ""), "Produit : fourchette estimée")

    r = traiter_question_prediction("Quels produits sont en hausse cet hiver ?")
    verifier("Hiver" in (r.get("answer") or ""), "Saison : hiver")
    verifier("×" in (r.get("answer") or ""), "Saison : produits en hausse")

    r = traiter_question_prediction("Quand le stock du Betadine va-t-il finir ?")
    verifier("Betadine" in (r.get("answer") or ""), "Risque produit : nom")
    verifier("stock actuel" in (r.get("answer") or ""), "Risque produit : stock actuel")
    verifier("demande prévue" in (r.get("answer") or ""), "Risque produit : demande prévue")
    verifier("risque estimé" in (r.get("answer") or ""), "Risque produit : risque estimé")
    verifier("Besoin estimé" in (r.get("answer") or ""), "Risque produit : besoin estimé")

    r = traiter_question_prediction("Quels produits seront en rupture de stock ?")
    verifier("risque de rupture" in (r.get("answer") or ""), "Risque global : risque de rupture")
    verifier("stock faible" in (r.get("answer") or ""), "Risque global : stock faible")

    r = traiter_question_prediction("Combien de Doliprane commander ?")
    verifier("Besoin estimé" in (r.get("answer") or ""), "Réappro produit : Besoin estimé")
    verifier("demande prévue" in (r.get("answer") or ""), "Réappro produit : demande prévue")

    r = traiter_question_prediction("Combien de produits faut-il commander le mois prochain ?")
    verifier("Réapprovisionnement estimé" in (r.get("answer") or ""), "Réappro global : titre")
    verifier("DH" in (r.get("answer") or ""), "Réappro global : budget en DH")

    r = traiter_question_prediction("Quelles seront les ventes de la semaine prochaine ?")
    verifier("semaine prochaine" in (r.get("answer") or ""), "Semaine : prochaine")

    r = traiter_question_prediction("Quelle est la prévision pour le produit Bidule ?")
    verifier(r.get("answer") == MESSAGE_PRODUIT_INTROUVABLE,
             "Produit introuvable : message exact")

    r = traiter_question_prediction("Quelle est la prévision pour le lotion magique ?")
    verifier(r.get("answer") == MESSAGE_PRODUIT_INTROUVABLE,
             "Produit inconnu : message exact")

    r = traiter_question_prediction("Quelle est la prévision pour le médicament Inexistant ?")
    verifier(r.get("answer") == MESSAGE_PRODUIT_INTROUVABLE,
             "Médicament inexistant : message exact")

    # Aucun produit réel n'est « insuffisant » aujourd'hui (tous ont >= 12
    # mois d'historique) : le message est vérifié unitairement via la
    # fonction de réponse produit avec un produit absent du cache.
    from chatbot_prediction import _reponse_produit
    reponse_produit_absent = _reponse_produit([{"id": 999999, "nom": "Produit Test"}])
    verifier(
        MESSAGE_DONNEES_INSUFFISANTES in reponse_produit_absent,
        "Données insuffisantes : message exact présent (produit sans historique)",
    )

    r = traiter_question_prediction("Quelle est la prévision pour le mois prochain ?")
    verifier("septembre 2026" in (r.get("answer") or ""), "Mois prochain : septembre 2026")


def tester_securite() -> None:
    """3. Sécurité : aucune exécution SQL arbitraire."""

    print("\n--- 3. Sécurité ---")

    injections = [
        "Quelles sont les prévisions ; DROP TABLE produits ;",
        "Quand le stock va finir ; DELETE FROM ventes ;",
        "Quelle est la prévision pour le Doliprane ; SELECT pg_sleep(10) ;",
    ]
    for q in injections:
        r = traiter_question_prediction(q)
        verifier(r.get("sql") == SQL_MARQUEUR_PREDICTION,
                 f"Injection routée Prediction (jamais exécutée) : {q[:50]}…")
        verifier("error" not in r, "Injection : réponse propre")

    r = traiter_question_prediction("Quelle est la prévision pour le produit X ; UPDATE produits SET quantite_stock = 0 ;")
    verifier(r.get("sql") == SQL_MARQUEUR_PREDICTION,
             "Injection dans produit inconnu : jamais exécutée")
    verifier(r.get("answer") == MESSAGE_PRODUIT_INTROUVABLE,
             "Injection dans produit inconnu : réponse propre")


def tester_non_regression_sql() -> None:
    """4. Non-régression du pipeline SQL (LLM + PostgreSQL réels)."""

    if not os.getenv("GROQ_API_KEY"):
        print("\n--- 4. Non-régression SQL : SKIPPÉ (GROQ_API_KEY absente) ---")
        return

    print("\n--- 4. Non-régression SQL ---")

    from llm import ask

    questions = [
        "Quelles sont les ventes du mois ?",
        "Quelles sont les ventes d'aujourd'hui ?",
        "Quels produits sont en rupture de stock ?",
        "Quels produits expirent bientôt ?",
        "Quel est le chiffre d'affaires du mois dernier ?",
    ]
    for q in questions:
        try:
            r = ask(q)
            verifier(
                "error" not in r and r.get("sql") != SQL_MARQUEUR_PREDICTION,
                f"SQL pipeline intact : {q}",
            )
        except Exception as e:
            verifier(False, f"SQL pipeline intact : {q} ({type(e).__name__}: {e})")


def tester_historique() -> None:
    """5. Historique : les réponses Prediction s'enregistrent normalement."""

    print("\n--- 5. Historique ---")

    from llm import _save_history

    try:
        _save_history(
            "Question de test Étape 8 (prediction)",
            SQL_MARQUEUR_PREDICTION,
            "validee",
            "Réponse de test Étape 8.",
            None,
        )
        verifier(True, "Enregistrement historique avec marqueur PREDICTION")
    except Exception as e:
        verifier(False, f"Enregistrement historique : {type(e).__name__}: {e}")


if __name__ == "__main__":
    tester_detection()
    tester_reponses()
    tester_securite()
    tester_non_regression_sql()
    tester_historique()

    print("\n" + "=" * 50)
    print(f"Étape 8 — Validation : {NB_PASS} PASS, {NB_ECHEC} FAIL")
    print("=" * 50)
    sys.exit(1 if NB_ECHEC else 0)