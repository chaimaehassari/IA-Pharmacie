-- Ajoute les colonnes attendues par l'application (database.py / llm.py)
-- dans historique_requetes. A executer AVANT seed_historique_requetes.sql.

ALTER TABLE historique_requetes ADD COLUMN IF NOT EXISTS reponse_nl TEXT;
ALTER TABLE historique_requetes ADD COLUMN IF NOT EXISTS resultat_json JSONB;
