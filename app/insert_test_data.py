# Insertion de donnees de test : produits + ventes (fev-juil 2026)
# Usage : $env:PG_PASSWORD="..." ; python insert_test_data.py
import os
import random
from datetime import date, timedelta
import psycopg2
from dotenv import load_dotenv

load_dotenv(r"C:\Users\hp\Documents\IA-Pharmacie\.env")

PG_PASSWORD = os.getenv("PG_PASSWORD") or os.getenv("POSTGRES_PASSWORD")
if not PG_PASSWORD:
    raise SystemExit("Set PG_PASSWORD (superuser postgres)")

conn = psycopg2.connect(
    host="localhost", port=5433, dbname="pharmacie_db",
    user="postgres", password=PG_PASSWORD,
)
random.seed(42)

NOUVEAUX_PRODUITS = [
    # (nom, categorie, fournisseur_id, prix_achat, prix_vente, stock, seuil, peremption)
    ("Doliprane 1000mg", "Antalgique", 1, 12.00, 19.00, 75, 20, "2027-07-15"),
    ("Spasfon 80mg", "Digestif", 2, 15.00, 24.00, 40, 15, "2027-08-01"),
    ("Efferalgan 500mg", "Antalgique", 3, 10.50, 17.00, 62, 18, "2027-06-20"),
]

with conn.cursor() as cur:
    # 1) Nouveaux produits
    for p in NOUVEAUX_PRODUITS:
        cur.execute(
            """INSERT INTO produits
               (nom, categorie, fournisseur_id, prix_achat, prix_vente, quantite_stock, seuil_alerte, date_peremption)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            p,
        )
    print(f"PRODUITS: {len(NOUVEAUX_PRODUITS)} inseres")

    # 2) Produits existants (pour generer les ventes)
    cur.execute("SELECT id, prix_vente FROM produits ORDER BY id")
    produits = cur.fetchall()
    # poids: produits chers vendus moins souvent
    prix_max = max(p[1] for p in produits)
    poids = [max(1, round(prix_max / float(p[1]))) for p in produits]

    # 3) Ventes : fevrier -> juillet 2026, ~14 par mois
    debut = date(2026, 2, 1)
    total = 0
    for m in range(6):
        mois = debut.month + m
        an = debut.year + (mois - 1) // 12
        mois = (mois - 1) % 12 + 1
        for _ in range(14):
            pid, prix = random.choices(produits, weights=poids)[0]
            qte = random.randint(1, 5)
            jour = random.randint(1, 28)
            cur.execute(
                """INSERT INTO ventes (produit_id, date_vente, quantite, prix_unitaire_vente)
                   VALUES (%s, %s, %s, %s)""",
                (pid, date(an, mois, jour), qte, prix),
            )
            total += 1
    print(f"VENTES: {total} inserees (fev-juil 2026)")

conn.commit()
cur = conn.cursor()
cur.execute("SELECT COUNT(*) FROM ventes")
print("TOTAL ventes en base:", cur.fetchone()[0])
conn.close()
