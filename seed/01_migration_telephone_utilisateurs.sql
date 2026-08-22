-- Ajoute les colonnes telephone et photo attendues par le panneau Profil
-- (drawer latéral droit). Facultatif : tant que cette migration n'est pas
-- exécutée, le panneau n'affiche ni le téléphone ni la photo (l'application
-- fonctionne sans). A executer avec les droits propriétaire de la table.

ALTER TABLE utilisateurs ADD COLUMN IF NOT EXISTS telephone VARCHAR(30);
ALTER TABLE utilisateurs ADD COLUMN IF NOT EXISTS photo VARCHAR(255);

-- Droit d'ecriture minimal pour le role applicatif (mise a jour du profil).
GRANT UPDATE ON utilisateurs TO chatbot_readonly;