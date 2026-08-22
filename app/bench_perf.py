"""Benchmark [PERF] temporaire : mesure du pipeline complet sur 5 questions.

Usage :
    python bench_perf.py AVANT    (ou APRÈS)

Une question d'échauffement (non comptée) est passée d'abord pour peupler
les caches Python (liste des produits) — l'application réelle tourne en
processus long, les caches y sont donc déjà chauds.
"""
import sys
import time

from llm import ask


QUESTIONS = [
    "Quel est le stock de Doliprane ?",
    "Quel est le chiffre d'affaires d'aujourd'hui ?",
    "Quels sont les produits en rupture ?",
    "Quels sont les 10 produits les plus vendus ?",
    "Quels produits expirent ce mois-ci ?",
]


def main():
    etiquette = sys.argv[1] if len(sys.argv) > 1 else "BENCH"

    # Échauffement (caches Python + DNS/connexions), non compté
    t0 = time.perf_counter()
    ask("Quel est le stock de Doliprane ?")
    print(f"### Échauffement terminé en {time.perf_counter() - t0:.2f}s "
          f"(non compté) ###\n")

    totaux = []
    for i, q in enumerate(QUESTIONS, 1):
        print(f"\n{'=' * 70}\n### [{etiquette}] Question {i}/5 : {q}\n{'=' * 70}")
        t = time.perf_counter()
        resultat = ask(q)
        duree = time.perf_counter() - t
        totaux.append((q, duree))
        reponse = resultat.get("answer") or resultat.get("error") or "?"
        erreur = "ERROR" in resultat
        print(f">>> [{etiquette}] Temps total question {i} : {duree:.2f}s"
              f"{' (ERREUR)' if erreur else ''}")
        print(f">>> Réponse : {reponse[:150]}...")

    print(f"\n{'=' * 70}\n### [{etiquette}] RÉCAPITULATIF ###")
    for q, d in totaux:
        print(f"{d:6.2f}s  {q}")
    print(f"{sum(d for _, d in totaux):6.2f}s  TOTAL cumulé")


if __name__ == "__main__":
    main()
