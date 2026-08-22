-- ============================================================================
-- Securisation du role applicatif chatbot_readonly
-- ============================================================================
-- Contexte (audit) : le role chatbot_readonly disposait de INSERT, UPDATE,
-- DELETE sur TOUTES les tables, en contradiction avec le cahier des charges
-- ("connexion securisee a la base PostgreSQL en lecture seule") et avec le
-- principe de moindre privilege.
--
-- Cette migration applique les droits reels necessaires a l'application :
--   - SELECT sur toutes les tables metier (chatbot, dashboard, analytics) ;
--   - notifications        : SELECT, INSERT, UPDATE, DELETE (synchro auto) ;
--   - historique_requetes  : SELECT, INSERT, DELETE (archive des conversations) ;
--   - utilisateurs         : SELECT + UPDATE limite aux colonnes de profil
--                            (nom, email, telephone, photo, mot_de_passe_hash).
--
-- A executer avec un compte administrateur (ex. postgres) :
--   psql -U postgres -d pharmacie_db -f 02_securisation_role_applicatif.sql
-- ============================================================================

-- 1) Retrait de tous les privileges existants sur les tables publiques
REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM chatbot_readonly;
REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM chatbot_readonly;

-- 2) Lecture seule sur toutes les tables (chatbot, dashboard, analytics...)
GRANT SELECT ON ALL TABLES IN SCHEMA public TO chatbot_readonly;

-- 3) Notifications : gestion complete (synchnisation automatique)
GRANT SELECT, INSERT, UPDATE, DELETE ON notifications TO chatbot_readonly;
GRANT USAGE, SELECT ON SEQUENCE notifications_id_seq TO chatbot_readonly;

-- 4) Historique des conversations : insertion et suppression uniquement
GRANT INSERT, DELETE ON historique_requetes TO chatbot_readonly;
GRANT USAGE, SELECT ON SEQUENCE historique_requetes_id_seq TO chatbot_readonly;

-- 5) Utilisateurs : mise a jour limitee aux colonnes du profil
GRANT UPDATE (nom, email, telephone, photo, mot_de_passe_hash)
    ON utilisateurs TO chatbot_readonly;
