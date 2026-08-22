"""
Validation automatique — Étape 8 bis : Prediction Intelligence dans le chatbot.

Vérifie :
  1. le routage des intentions (12 questions du cahier des charges) ;
  2. le contenu de chaque réponse (produits, catégories, CA, marge,
     tendance, risque par horizon, saison SAISON -> CATÉGORIES -> PRODUITS) ;
  3. les horizons de risque strictement limités à la période demandée
     (7 / 15 / 30 / N jours — jamais élargis par défaut) ;
  4. le classement (« les N produits ») respecté ;
  5. la distinction ACTUEL vs FUTUR (questions factuelles NON interceptées) ;
  6. le contexte conversationnel (relance « Et pour l'été ? »,
     remplacement de la période) ;
  7. la non-régression du pipeline SQL et de l'Étape 8.

Exécution :
    python app/test_chatbot_prediction_intents.py
"""

import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))

from chatbot_prediction import (
    _detecter_saison,
    classifier_intention,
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


def intention(q: str):
    ci = classifier_intention(q)
    return ci["intent"] if ci else None


def test_reponses_ciblees() -> None:
    """2bis. Réponses centrées sur la question (mois demandé, pas générique)."""

    print("\n--- 2bis. Réponses centrées sur la question ---")

    r = traiter_question_prediction("Quelle quantité dois-je commander pour le mois prochain ?")
    verifier("septembre 2026" in (r.get("answer") or ""),
             "Réappro : mois prochain = septembre 2026")
    verifier("août 2026" not in (r.get("answer") or ""),
             "Réappro : pas le mois courant")

    r = traiter_question_prediction("Quelle quantité dois-je commander ce mois-ci ?")
    verifier("août 2026" in (r.get("answer") or ""),
             "Réappro : ce mois-ci = août 2026")

    r = traiter_question_prediction("Combien de boîtes de Doliprane vendra-t-on ce mois-ci ?")
    rep = r.get("answer") or ""
    verifier("août 2026" in rep, "Produit : ce mois-ci = août 2026")
    verifier("septembre 2026" not in rep,
             "Produit : pas d'autres mois hors de la question")

    r = traiter_question_prediction("Quelle sera la demande du Doliprane le mois prochain ?")
    rep = r.get("answer") or ""
    verifier("septembre 2026" in rep, "Produit : mois prochain = septembre 2026")
    verifier("août 2026" not in rep,
             "Produit : pas le mois courant")

    r = traiter_question_prediction("Quels produits se vendront le plus le mois prochain ?")
    verifier(intention("Quels produits se vendront le plus le mois prochain ?") == "product_demand",
             "Se vendront le plus : routé vers le classement produit")

    r = traiter_question_prediction("Combien de ventes dans 3 jours ?")
    rep = r.get("answer") or ""
    verifier("prochains jours" in rep, "Horizon jour : estimation hebdomadaire donnée")
    verifier("jour par jour" in rep, "Horizon jour : limite honnêtement expliquée")

    r = traiter_question_prediction("Quelles seront les ventes demain ?")
    rep = r.get("answer") or ""
    verifier("prochains jours" in rep, "Demain : estimation hebdomadaire donnée")
    verifier("jour par jour" in rep, "Demain : limite honnêtement expliquée")


def test_routage() -> None:
    """1. Les 12 questions du cahier des charges -> intentions correctes."""

    print("\n--- 1. Routage des intentions ---")

    cas = [
        ("Quels produits seront les plus demandés ?", "product_demand"),
        ("Quels produits seront les plus demandés le mois prochain ?", "product_demand"),
        ("Quels produits devraient être les plus vendus ?", "product_demand"),
        ("Quels produits risquent d'être en rupture la semaine prochaine ?", "stock_risk"),
        ("Quels produits risquent de manquer dans 15 jours ?", "stock_risk"),
        ("Quels sont les 10 produits qui risquent le plus de manquer ?", "stock_risk"),
        ("Quelle quantité dois-je commander pour le mois prochain ?", "replenishment"),
        ("Combien dois-je commander de Doliprane ?", "replenishment"),
        ("Prévois le chiffre d'affaires du mois prochain.", "revenue_forecast"),
        ("Quelle sera la marge du mois prochain ?", "margin_forecast"),
        ("Les ventes vont-elles augmenter le mois prochain ?", "sales_trend_forecast"),
        ("Quelles catégories seront les plus demandées ?", "category_demand"),
        ("Quels produits seront les plus demandés cet été ?", "seasonal_demand"),
        ("Quelle sera la demande du Doliprane le mois prochain ?", "product_forecast"),
        ("Quelles seront les ventes le mois prochain ?", "global_sales_forecast"),
    ]
    for q, attendu in cas:
        verifier(intention(q) == attendu, f"{attendu} <- {q}")


def test_reponses() -> None:
    """2. Contenu des réponses (valeurs réelles, aucun inventaire)."""

    print("\n--- 2. Contenu des réponses ---")

    r = traiter_question_prediction("Quels produits seront les plus demandés ?")
    verifier("produits" in (r.get("answer") or "").lower(), "Demande produits : contenu")
    verifier("septembre 2026" in (r.get("answer") or ""), "Demande produits : horizon par défaut")

    r = traiter_question_prediction("Quels produits seront les plus demandés cet été ?")
    rep = (r.get("answer") or "").lower()
    verifier("été" in rep, "Saison : période été")
    verifier("produit" in rep, "Saison : produits en tête")
    verifier("catégorie" not in rep,
             "Saison : pas de classement des catégories (non demandé)")

    r = traiter_question_prediction("Quelles catégories seront les plus demandées ?")
    verifier("catégorie" in (r.get("answer") or ""), "Catégories : contenu")
    verifier("unités" in (r.get("answer") or ""), "Catégories : demande estimée")

    r = traiter_question_prediction("Prévois le chiffre d'affaires du mois prochain.")
    verifier("DH" in (r.get("answer") or ""), "Chiffre d'affaires : montant en DH")
    verifier("septembre 2026" in (r.get("answer") or "") or "septembre" in (r.get("answer") or ""),
             "Chiffre d'affaires : mois prochain")

    r = traiter_question_prediction("Quelle sera la marge du mois prochain ?")
    verifier("DH" in (r.get("answer") or ""), "Marge : montant en DH")
    verifier("marge" in (r.get("answer") or ""), "Marge : mention explicite")

    r = traiter_question_prediction("Les ventes vont-elles augmenter le mois prochain ?")
    verifier("%" in (r.get("answer") or ""), "Tendance : variation en %")

    r = traiter_question_prediction("Quels produits risquent d'être en rupture la semaine prochaine ?")
    verifier("7 prochains jours" in (r.get("answer") or ""), "Risque : horizon semaine prochaine = 7 jours")
    verifier("🔴" in (r.get("answer") or "") or "risque" in (r.get("answer") or "").lower(),
             "Risque : classification")

    r = traiter_question_prediction("Quels produits risquent de manquer dans 15 jours ?")
    verifier("15 prochains jours" in (r.get("answer") or ""), "Risque : horizon 15 jours")

    r = traiter_question_prediction("Quelle quantité dois-je commander pour le mois prochain ?")
    verifier("Réapprovisionnement estimé" in (r.get("answer") or ""), "Réappro : titre")
    verifier("DH" in (r.get("answer") or ""), "Réappro : budget en DH")

    r = traiter_question_prediction("Quelle sera la demande du Doliprane le mois prochain ?")
    verifier("Doliprane" in (r.get("answer") or ""), "Produit : nom")
    verifier("septembre 2026" in (r.get("answer") or "") or "septembre" in (r.get("answer") or ""),
             "Produit : mois demandé")


def test_horizons_risque() -> None:
    """3. Horizon de risque : la période demandée limite strictement la
    sélection (7 / 15 / 30 / N jours), jamais élargie par défaut."""

    print("\n--- 3. Horizons de risque ---")

    def jours_des_lignes(texte):
        """Retourne la liste des délais annoncés (0 = aujourd'hui)."""
        delais = []
        for ligne in (texte or "").splitlines():
            if "Risque estimé aujourd'hui" in ligne:
                delais.append(0)
            else:
                m = re.search(r"Risque estimé dans environ (\d+) jour", ligne)
                if m:
                    delais.append(int(m.group(1)))
        return delais

    cas = [
        ("Quels produits risquent d'être en rupture la semaine prochaine ?",
         "dans les 7 prochains jours", 7),
        ("Quels produits risquent d'être en rupture dans les 15 prochains jours ?",
         "dans les 15 prochains jours", 15),
        ("Quels produits risquent d'être en rupture dans les 30 prochains jours ?",
         "dans les 30 prochains jours", 30),
        ("Quels produits risquent d'être en rupture dans 3 jours ?",
         "dans les 3 prochains jours", 3),
    ]
    for question, attendu_titre, limite in cas:
        r = traiter_question_prediction(question)
        reponse = r.get("answer") or ""
        verifier(f"risque de rupture {attendu_titre}" in reponse,
                 f"Horizon {limite} j : titre centré sur la question")
        delais = jours_des_lignes(reponse)
        verifier(len(delais) > 0, f"Horizon {limite} j : produits affichés")
        verifier(all(d <= limite for d in delais),
                 f"Horizon {limite} j : aucun délai > {limite} jours ({delais})")
        verifier("Classification" not in reponse,
                 f"Horizon {limite} j : pas de note de classification 30 jours")

    r = traiter_question_prediction(
        "Quels produits risquent d'être en rupture la semaine prochaine ?")
    verifier("8-15 jours" not in (r.get("answer") or ""),
             "Semaine prochaine : aucun produit au-delà de 7 jours")


def test_classement() -> None:
    """3. Classement : le nombre demandé est respecté."""

    print("\n--- 3. Classement ---")

    r = traiter_question_prediction("Donne-moi les 3 produits les plus demandés.")
    lignes = [l for l in (r.get("answer") or "").splitlines() if "— environ" in l]
    verifier(len(lignes) == 3, f"Classement : exactement 3 produits ({len(lignes)})")

    ci = classifier_intention("Donne-moi les 3 produits les plus demandés.")
    verifier((ci or {}).get("nombre") == 3, "Classement : nombre détecté = 3")


def test_actuel_futur() -> None:
    """4. ACTUEL vs FUTUR : les questions factuelles restent SQL."""

    print("\n--- 4. ACTUEL vs FUTUR ---")

    factuelles = [
        "Quels produits sont en rupture de stock ?",
        "Quels produits sont en surstock ?",
        "Quels sont les produits les plus vendus ?",
        "Quels produits se vendent le plus ?",
        "Quelles catégories sont les plus demandées ?",
        "Quel est le stock du Doliprane ?",
        "Quelle est la catégorie du Doliprane ?",
        "Quelle est la marge du Doliprane ?",
        "Quel est le chiffre d'affaires du mois dernier ?",
        "Qui a commandé du Doliprane ?",
    ]
    for q in factuelles:
        verifier(not est_question_prediction(q), f"SQL conservé : {q}")

    futures = [
        "Quels produits seront en rupture de stock ?",
        "Quels produits vont manquer ?",
        "Quels produits devraient être les plus vendus ?",
        "Quels produits seront les plus demandés ?",
        "Quelle sera la marge du mois prochain ?",
    ]
    for q in futures:
        verifier(est_question_prediction(q), f"Prediction conservée : {q}")


def test_contexte() -> None:
    """5. Contexte conversationnel : relance résolue sans nouvelle question."""

    print("\n--- 5. Contexte conversationnel ---")

    r = traiter_question_prediction("Et pour l'été ?",
        "Quels produits seront les plus demandés ?")
    verifier("été" in (r.get("answer") or "").lower(),
             "Contexte : période reprise de la relance")

    r = traiter_question_prediction(
        "Et lesquels seront les plus demandés ?",
        "Quelles seront les ventes le mois prochain ?",
    )
    verifier("produit" in (r.get("answer") or "").lower(),
             "Contexte : intention héritée de la question précédente")

    r = traiter_question_prediction(
        "Quelle quantité dois-je commander ?",
        "Quels produits seront les plus demandés ?",
    )
    verifier("Réapprovisionnement estimé" in (r.get("answer") or ""),
             "Contexte : réappro en relance")

    r = traiter_question_prediction(
        "Et dans les 15 prochains jours ?",
        "Quels produits risquent d'être en rupture la semaine prochaine ?",
    )
    verifier("15 prochains jours" in (r.get("answer") or ""),
             "Contexte : la nouvelle période remplace l'ancienne (15 j)")

    r = traiter_question_prediction(
        "Et dans 30 jours ?",
        "Quels produits risquent d'être en rupture la semaine prochaine ?",
    )
    verifier("30 prochains jours" in (r.get("answer") or ""),
             "Contexte : la nouvelle période remplace l'ancienne (30 j)")


def test_precision_reponses() -> None:
    """2ter. PRÉCISION : chaque réponse contient UNIQUEMENT ce qui est demandé.

    Les 10 questions de validation : bonne intention, bon filtre, bonne
    période, aucune donnée non demandée, aucune table SQL brute, aucune
    information hors sujet.
    """

    print("\n--- 2ter. Précision : la question, et seulement la question ---")

    from llm import ask

    # 1. Rupture de stock : uniquement les produits épuisés (noms seuls)
    r = ask("Quels produits sont en rupture de stock ?")
    rep = r.get("answer") or ""
    verifier(r.get("sql") == "RUPTURE", "Rupture : réponse déterministe (aucun LLM)")
    verifier("Les produits actuellement en rupture de stock sont" in rep,
             "Rupture : titre précis")
    lignes = [l for l in rep.splitlines() if l.strip()]
    verifier(all(l.startswith("- ") or "actuellement en rupture" in l for l in lignes),
             "Rupture : uniquement la liste des noms")
    verifier("unités" not in rep, "Rupture : aucune quantité affichée")
    verifier("seuil" not in rep, "Rupture : aucune mention du seuil d'alerte")
    verifier("tableau" not in rep.lower(), "Rupture : aucun tableau")

    # 2. Stock d'un produit précis : uniquement ce produit
    r = ask("Quel est le stock du Bain de Bouche Elgydium 500ml ?")
    rep = r.get("answer") or ""
    verifier("0" in rep, "Stock produit : valeur donnée")
    verifier("seuil" not in rep, "Stock produit : pas de seuil")
    verifier("rupture" not in rep.lower(), "Stock produit : pas de liste rupture")

    # 3. Produits les plus demandés : uniquement le classement
    r = traiter_question_prediction("Quels produits seront les plus demandés ?")
    rep = r.get("answer") or ""
    verifier("1." in rep and "— environ" in rep, "Demande : classement des produits")
    verifier("Prévisions de ventes pour les prochains mois" not in rep,
             "Demande : pas de prévisions globales mensuelles")
    verifier("stock" not in rep.lower(), "Demande : pas d'information de stock")

    # 4. Ventes du mois prochain : uniquement la prévision globale
    r = traiter_question_prediction("Quelles seront les ventes du mois prochain ?")
    rep = r.get("answer") or ""
    verifier("Ventes estimées pour septembre 2026" in rep,
             "Ventes mois prochain : prévision du mois demandé")
    verifier("Tendance" not in rep, "Ventes mois prochain : pas de tendance")
    verifier("produits" not in rep.lower(), "Ventes mois prochain : pas de produits")
    verifier("rupture" not in rep.lower(), "Ventes mois prochain : pas de rupture")
    verifier("réapprovisionnement" not in rep.lower(),
             "Ventes mois prochain : pas de réappro")

    # 5. Réapprovisionnement : uniquement les quantités à commander
    r = traiter_question_prediction("Quelle quantité dois-je commander ?")
    rep = r.get("answer") or ""
    verifier("Réapprovisionnement estimé" in rep, "Réappro : titre")
    verifier("Besoin estimé" in rep, "Réappro : quantités par produit")
    verifier("saison" not in rep.lower(), "Réappro : pas d'analyse saisonnière")

    # 6. Risque cette semaine : uniquement l'horizon 7 jours
    r = traiter_question_prediction(
        "Quels produits risquent d'être en rupture cette semaine ?")
    rep = r.get("answer") or ""
    verifier("cette semaine" in rep, "Risque semaine : titre centré sur la question")
    verifier("15 jours" not in rep, "Risque semaine : pas d'horizon 15 jours")
    verifier("30 jours" not in rep, "Risque semaine : pas d'horizon 30 jours")

    # 7. Risque dans 30 jours : uniquement la période demandée
    r = traiter_question_prediction(
        "Quels produits risquent d'être en rupture dans 30 jours ?")
    rep = r.get("answer") or ""
    verifier("30 prochains jours" in rep, "Risque 30 j : horizon demandé")
    verifier("7 prochains jours" not in rep, "Risque 30 j : pas la semaine seule")
    verifier("15 jours" not in rep, "Risque 30 j : pas l'horizon 15 jours")

    # 8. Catégories les plus demandées : uniquement le classement
    r = ask("Quelles catégories sont les plus demandées ?")
    rep = r.get("answer") or ""
    verifier(any(cat in rep for cat in (
                 "Antigrippal", "Allergie", "Digestif", "Hygiène", "Solaire",
                 "Vitamine", "Dermocosmétique", "Analgésique")),
             "Catégories : classement des catégories réelles")
    verifier("tableau" not in rep.lower(), "Catégories : pas de tableau")
    verifier(len(rep) < 400, "Catégories : réponse concise")

    # 9. Produits les plus demandés en été : uniquement les produits d'été
    r = traiter_question_prediction("Quels produits sont les plus demandés en été ?")
    rep = r.get("answer") or ""
    verifier("Pendant la saison Été" in rep, "Saison : saison identifiée")
    lignes = [l for l in rep.splitlines() if l.strip()]
    verifier(all(l.startswith("- ") or "les produits les plus demandés" in l
                 for l in lignes), "Saison : uniquement la liste des produits")
    verifier("Catégories" not in rep, "Saison : pas de classement des catégories")
    verifier("moyennes mensuelles" not in rep, "Saison : pas de stats globales")

    # 10. Stock d'un produit (combien reste-t-il) : uniquement ce produit
    r = ask("Combien reste-t-il de Vitamine C 1000mg ?")
    rep = r.get("answer") or ""
    verifier("Vitamine" in rep and "unité" in rep,
             "Stock : produit et quantité demandés")
    verifier("tableau" not in rep.lower(), "Stock : pas de tableau")


def test_ca_aujourdhui() -> None:
    """7. Régression : « chiffre d'affaires aujourd'hui / du jour » reste SQL.

    Ces questions concernent l'état ACTUEL : elles ne doivent jamais être
    routées vers la prédiction. Cas particulier corrigé : le participe
    passé « a été » ne doit pas être confondu avec la saison « été ».
    """

    print("\n--- 7. CA aujourd'hui / du jour : routage SQL ---")

    questions_actuelles = [
        "Quel est le chiffre d'affaires d'aujourd'hui ?",
        "Quel est le chiffre d'affaires du jour ?",
        "Quel est le CA aujourd'hui ?",
        "Combien avons-nous vendu aujourd'hui ?",
        "Combien de ventes avons-nous aujourd'hui ?",
        "Quel est le chiffre d'affaires de ce mois-ci ?",
        # Passé composé : verbe être, pas la saison
        "Quel a été le chiffre d'affaires aujourd'hui ?",
        "Quel a été le chiffre d'affaires du jour ?",
        "Quels produits ont été les plus vendus ce mois-ci ?",
        "Quelle a été la marge de ce mois-ci ?",
    ]
    for q in questions_actuelles:
        verifier(not est_question_prediction(q), f"SQL conservé : {q}")

    # Futur : doit toujours partir en prédiction
    verifier(est_question_prediction("Quel sera le chiffre d'affaires le mois prochain ?"),
             "Prediction conservée : CA mois prochain")
    verifier(intention("Prévois le chiffre d'affaires du mois prochain.") == "revenue_forecast",
             "Prediction conservée : revenue_forecast")

    # Détection de saison : verbe être vs saison réelle
    verifier(_detecter_saison("quel a ete le chiffre d'affaires aujourd'hui") is None,
             "Saison : « a été » (verbe) n'est pas la saison été")
    verifier(_detecter_saison("quels produits ont ete les plus vendus") is None,
             "Saison : « ont été » (verbe) n'est pas la saison été")
    verifier(_detecter_saison("quelle a-t-elle ete la demande") is None,
             "Saison : « a-t-elle été » (verbe) n'est pas la saison été")
    verifier(_detecter_saison("produits les plus demandes en ete") == "ete",
             "Saison : « en été » reste la saison")
    verifier(_detecter_saison("quels produits seront les plus demandes cet ete") == "ete",
             "Saison : « cet été » reste la saison")
    verifier(_detecter_saison("quels produits seront les plus demandes cet hiver") == "hiver",
             "Saison : « cet hiver » reste la saison")


def test_non_regression() -> None:
    """6. Non-régression : les vérifications de l'Étape 8 restent valides."""

    print("\n--- 6. Non-régression ---")

    for q in [
        "Quelles sont les prévisions de ventes ?",
        "Quelles seront les ventes le mois prochain ?",
        "Quels produits seront en rupture de stock ?",
        "Combien de Doliprane commander ?",
        "Quelle est la prévision pour le produit Bidule ?",
        "Quels produits sont en hausse cet hiver ?",
    ]:
        verifier(est_question_prediction(q), f"Étape 8 : {q}")

    r = traiter_question_prediction("Quelle est la prévision pour le produit Bidule ?")
    verifier("pas trouvé" in (r.get("answer") or "").lower(),
             "Étape 8 : produit introuvable")

    r = traiter_question_prediction("Quelle est la prévision pour le mois prochain ?")
    verifier("septembre 2026" in (r.get("answer") or ""),
             "Étape 8 : mois prochain = septembre 2026")


if __name__ == "__main__":
    test_routage()
    test_reponses_ciblees()
    test_precision_reponses()
    test_reponses()
    test_horizons_risque()
    test_classement()
    test_actuel_futur()
    test_ca_aujourdhui()
    test_contexte()
    test_non_regression()
    print("\n" + "=" * 50)
    print(f"Prediction Intelligence — Validation : {NB_PASS} PASS, {NB_ECHEC} FAIL")
    print("=" * 50)
    sys.exit(1 if NB_ECHEC else 0)