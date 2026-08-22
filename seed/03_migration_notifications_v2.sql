-- =====================================================================
-- MIGRATION : NOTIFICATIONS GLOBALES -> NOTIFICATIONS PAR DESTINATAIRE
-- Assistant IA Pharmacie -- PostgreSQL 12+
-- Fichier : seed/03_migration_notifications_v2.sql
--
-- Sans perte de donnees : l'ancienne table est ARCHIVEE
-- (notifications_archive), jamais supprimee.
-- Les declencheurs remplacent la synchronisation applicative Python :
-- la generation devient evenementielle (triggers) et temporelle
-- (balayage planifie).
-- =====================================================================
BEGIN;

-- ---------------------------------------------------------------------
-- 0) ARCHIVAGE de l'ancienne table
--    Les objets attaches conservent leurs noms apres RENAME TABLE :
--    sequence, contrainte PK et anciens index doivent etre traites
--    AVANT de recreer une table homonyme (sinon collision de noms).
-- ---------------------------------------------------------------------
ALTER TABLE notifications RENAME TO notifications_archive;
ALTER SEQUENCE notifications_id_seq RENAME TO notifications_archive_id_seq;
ALTER TABLE notifications_archive
    RENAME CONSTRAINT notifications_pkey TO notifications_archive_pkey;

DROP INDEX IF EXISTS idx_notifications_created;
DROP INDEX IF EXISTS idx_notifications_read;

REVOKE ALL ON notifications_archive FROM chatbot_readonly;

-- ---------------------------------------------------------------------
-- 1) NOUVELLE TABLE : une ligne = un evenement pour UN destinataire
-- ---------------------------------------------------------------------
CREATE TABLE notifications (
    id            SERIAL PRIMARY KEY,

    utilisateur_id INTEGER NOT NULL REFERENCES utilisateurs(id) ON DELETE CASCADE,
    produit_id     INTEGER         REFERENCES produits(id)     ON DELETE CASCADE,
    commande_id    INTEGER         REFERENCES commandes(id)    ON DELETE CASCADE,
    vente_id       INTEGER         REFERENCES ventes(id)       ON DELETE CASCADE,
    prediction_id  INTEGER         REFERENCES predictions(id)  ON DELETE CASCADE,

    type        VARCHAR(50) NOT NULL
                CHECK (type IN ('peremption','stock_faible','commande_attente',
                                'vente_enregistree','rupture_predite')),
    titre       VARCHAR(255) NOT NULL,
    description TEXT,
    is_read     BOOLEAN NOT NULL DEFAULT FALSE,
    created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    -- Au moins une source renseignee
    CONSTRAINT chk_source CHECK (
        produit_id IS NOT NULL OR commande_id IS NOT NULL
        OR vente_id IS NOT NULL OR prediction_id IS NOT NULL
    ),

    -- Coherence type <-> source
    CONSTRAINT chk_type_source CHECK (
        (type = 'peremption'          AND produit_id  IS NOT NULL AND prediction_id IS NULL)
     OR (type = 'stock_faible'        AND produit_id  IS NOT NULL AND prediction_id IS NULL)
     OR (type = 'commande_attente'    AND commande_id IS NOT NULL)
     OR (type = 'vente_enregistree'   AND vente_id    IS NOT NULL)
     OR (type = 'rupture_predite'     AND produit_id  IS NOT NULL AND prediction_id IS NOT NULL)
    )
);

-- ---------------------------------------------------------------------
-- 2) INDEX : toutes les FK + colonnes de requetage du panneau
-- ---------------------------------------------------------------------
CREATE INDEX idx_notifications_utilisateur  ON notifications(utilisateur_id);
CREATE INDEX idx_notifications_produit      ON notifications(produit_id);
CREATE INDEX idx_notifications_commande     ON notifications(commande_id);
CREATE INDEX idx_notifications_vente        ON notifications(vente_id);
CREATE INDEX idx_notifications_prediction   ON notifications(prediction_id);
CREATE INDEX idx_notifications_read         ON notifications(is_read);
CREATE INDEX idx_notifications_created      ON notifications(created_at DESC);
CREATE INDEX idx_notifications_type         ON notifications(type);

-- Accelerateur du badge "non lues" par utilisateur
CREATE INDEX idx_notifications_unread_user
    ON notifications(utilisateur_id) WHERE is_read = FALSE;

-- ---------------------------------------------------------------------
-- 3) FONCTIONS UTILITAIRES
-- ---------------------------------------------------------------------

-- Destinataires : les pharmaciens.
-- NB : 1 evenement x N pharmaciens = N lignes (modele par destinataire).
CREATE OR REPLACE FUNCTION destinataires_pharmaciens()
RETURNS SETOF INTEGER AS $$
    SELECT id FROM utilisateurs WHERE role = 'pharmacien';
$$ LANGUAGE sql STABLE;

-- Garde anti-doublon : pas de 2e notification NON LUE identique pour un
-- meme (type, source, destinataire). Une fois lue, une recurrence peut
-- legitimement recreeer une notification.
CREATE OR REPLACE FUNCTION notification_non_lue_existe(
    p_user INTEGER, p_type VARCHAR, p_produit INTEGER,
    p_commande INTEGER, p_vente INTEGER, p_prediction INTEGER)
RETURNS BOOLEAN AS $$
    SELECT EXISTS (
        SELECT 1 FROM notifications
        WHERE utilisateur_id = p_user AND type = p_type AND is_read = FALSE
          AND produit_id    IS NOT DISTINCT FROM p_produit
          AND commande_id   IS NOT DISTINCT FROM p_commande
          AND vente_id      IS NOT DISTINCT FROM p_vente
          AND prediction_id IS NOT DISTINCT FROM p_prediction
    );
$$ LANGUAGE sql STABLE;

-- =====================================================================
-- 4) DECLANCHEURS DE GENERATION AUTOMATIQUE (5 regles)
-- =====================================================================

-- 4.1 PEREMPTION (a l'ecriture sur produits) ---------------------------
CREATE OR REPLACE FUNCTION trg_check_peremption() RETURNS TRIGGER AS $$
BEGIN
    IF NEW.date_peremption IS NOT NULL
       AND NEW.date_peremption <= CURRENT_DATE + 30 THEN
        INSERT INTO notifications (utilisateur_id, produit_id, type, titre, description)
        SELECT d,
               NEW.id, 'peremption',
               'Produit proche de péremption',
               NEW.nom || ' expire le ' || TO_CHAR(NEW.date_peremption, 'DD/MM/YYYY')
        FROM destinataires_pharmaciens() AS d
        WHERE NOT notification_non_lue_existe(d, 'peremption', NEW.id, NULL, NULL, NULL);
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trigger_peremption
AFTER INSERT OR UPDATE OF date_peremption ON produits
FOR EACH ROW EXECUTE FUNCTION trg_check_peremption();

-- 4.2 STOCK FAIBLE (a l'ecriture sur produits) -------------------------
-- Condition alignee sur la regle applicative actuelle (<=).
CREATE OR REPLACE FUNCTION trg_check_stock_faible() RETURNS TRIGGER AS $$
BEGIN
    IF NEW.quantite_stock <= NEW.seuil_alerte THEN
        INSERT INTO notifications (utilisateur_id, produit_id, type, titre, description)
        SELECT d,
               NEW.id, 'stock_faible',
               'Stock faible',
               NEW.nom || ' : ' || NEW.quantite_stock || ' restants (seuil '
                   || NEW.seuil_alerte || ')'
        FROM destinataires_pharmaciens() AS d
        WHERE NOT notification_non_lue_existe(d, 'stock_faible', NEW.id, NULL, NULL, NULL);
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trigger_stock_faible
AFTER INSERT OR UPDATE OF quantite_stock, seuil_alerte ON produits
FOR EACH ROW EXECUTE FUNCTION trg_check_stock_faible();

-- 4.3 COMMANDE EN ATTENTE ----------------------------------------------
CREATE OR REPLACE FUNCTION trg_check_commande_attente() RETURNS TRIGGER AS $$
BEGIN
    INSERT INTO notifications (utilisateur_id, commande_id, type, titre, description)
    SELECT d,
           NEW.id, 'commande_attente',
           'Commande en attente',
           NEW.quantite || ' unité(s) — commande #' || NEW.id
    FROM destinataires_pharmaciens() AS d
    WHERE NOT notification_non_lue_existe(d, 'commande_attente', NULL, NEW.id, NULL, NULL);
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trigger_commande_attente
AFTER INSERT OR UPDATE OF statut ON commandes
FOR EACH ROW WHEN (NEW.statut = 'en_attente')
EXECUTE FUNCTION trg_check_commande_attente();

-- 4.4 VENTE ENREGISTREE -------------------------------------------------
CREATE OR REPLACE FUNCTION trg_check_vente() RETURNS TRIGGER AS $$
DECLARE v_nom TEXT;
BEGIN
    SELECT nom INTO v_nom FROM produits WHERE id = NEW.produit_id;

    INSERT INTO notifications (utilisateur_id, vente_id, produit_id,
                               type, titre, description)
    SELECT d,
           NEW.id, NEW.produit_id, 'vente_enregistree',
           'Vente enregistrée',
           COALESCE(v_nom, 'Produit #' || NEW.produit_id) || ' : '
               || NEW.quantite || ' × '
               || TO_CHAR(NEW.prix_unitaire_vente, 'FM999990.00') || ' DH'
    FROM destinataires_pharmaciens() AS d;
    -- Pas de garde anti-doublon : chaque vente est un evenement unique.
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trigger_vente_enregistree
AFTER INSERT ON ventes
FOR EACH ROW EXECUTE FUNCTION trg_check_vente();

-- 4.5 RUPTURE PREDITE ----------------------------------------------------
CREATE OR REPLACE FUNCTION trg_check_rupture_predite() RETURNS TRIGGER AS $$
DECLARE v_nom TEXT;
BEGIN
    SELECT nom INTO v_nom FROM produits WHERE id = NEW.produit_id;

    INSERT INTO notifications (utilisateur_id, produit_id, prediction_id,
                               type, titre, description)
    SELECT d,
           NEW.produit_id, NEW.id, 'rupture_predite',
           'Rupture prédite',
           COALESCE(v_nom, 'Produit #' || NEW.produit_id)
               || ' — risque détecté (' || NEW.periode_cible || ')'
    FROM destinataires_pharmaciens() AS d
    WHERE NOT notification_non_lue_existe(d, 'rupture_predite', NEW.produit_id,
                                          NULL, NULL, NEW.id);
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trigger_rupture_predite
AFTER INSERT ON predictions
FOR EACH ROW WHEN (NEW.type = 'rupture')
EXECUTE FUNCTION trg_check_rupture_predite();

-- =====================================================================
-- 4bis) DECLANCHEURS DE RETABLISSEMENT
--       Une alerte non lue disparait des que sa cause disparait
--       (equivalent du nettoyage de l'ancienne synchronisation Python).
-- =====================================================================

-- Stock retabli au-dessus du seuil -> retire les alertes non lues
CREATE OR REPLACE FUNCTION trg_stock_retabli() RETURNS TRIGGER AS $$
BEGIN
    DELETE FROM notifications
    WHERE produit_id = NEW.id
      AND type = 'stock_faible'
      AND is_read = FALSE;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trigger_stock_retabli
AFTER UPDATE OF quantite_stock, seuil_alerte ON produits
FOR EACH ROW WHEN (NEW.quantite_stock > NEW.seuil_alerte)
EXECUTE FUNCTION trg_stock_retabli();

-- Commande quitte l'attente (livree ou annulee) -> alertes non lues retirees
CREATE OR REPLACE FUNCTION trg_commande_traitee() RETURNS TRIGGER AS $$
BEGIN
    DELETE FROM notifications
    WHERE commande_id = NEW.id
      AND type = 'commande_attente'
      AND is_read = FALSE;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trigger_commande_traitee
AFTER UPDATE OF statut ON commandes
FOR EACH ROW WHEN (NEW.statut <> 'en_attente')
EXECUTE FUNCTION trg_commande_traitee();

-- ---------------------------------------------------------------------
-- 4ter) BALAYAGE PLANIFIE (compense le temps qui passe)
--       Indispensable : un produit a 31 jours de peremption devient
--       critique demain SANS aucun UPDATE sur produits -> les triggers
--       ne suffisent pas. A executer chaque jour (pg_cron, tache
--       planifiee OS, ou appel applicatif periodique).
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION generer_notifications_periodiques()
RETURNS INTEGER AS $$
DECLARE total INTEGER := 0;
BEGIN
    -- Peremptions entrant dans la fenetre des 30 jours
    WITH ins AS (
        INSERT INTO notifications (utilisateur_id, produit_id, type, titre, description)
        SELECT d, p.id, 'peremption',
               'Produit proche de péremption',
               p.nom || ' expire le ' || TO_CHAR(p.date_peremption, 'DD/MM/YYYY')
        FROM produits p, destinataires_pharmaciens() d
        WHERE p.date_peremption BETWEEN CURRENT_DATE AND CURRENT_DATE + 30
          AND NOT notification_non_lue_existe(d, 'peremption', p.id, NULL, NULL, NULL)
        RETURNING 1
    ) SELECT COUNT(*) INTO total FROM ins;

    -- Stocks passes sous le seuil entre deux ecritures
    WITH ins AS (
        INSERT INTO notifications (utilisateur_id, produit_id, type, titre, description)
        SELECT d, p.id, 'stock_faible',
               'Stock faible',
               p.nom || ' : ' || p.quantite_stock || ' restants (seuil '
                   || p.seuil_alerte || ')'
        FROM produits p, destinataires_pharmaciens() d
        WHERE p.quantite_stock <= p.seuil_alerte
          AND NOT notification_non_lue_existe(d, 'stock_faible', p.id, NULL, NULL, NULL)
        RETURNING 1
    ) SELECT total + COUNT(*) INTO total FROM ins;

    RETURN total;
END;
$$ LANGUAGE plpgsql;

-- Planification automatique si pg_cron est disponible :
-- CREATE EXTENSION IF NOT EXISTS pg_cron;
-- SELECT cron.schedule('notif-periodiques', '0 6 * * *',
--                      $$SELECT generer_notifications_periodiques();$$);

-- ---------------------------------------------------------------------
-- 5) NETTOYAGE DES NOTIFICATIONS DE PLUS DE 30 JOURS
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION nettoyer_notifications_anciennes(
    p_jours INTEGER DEFAULT 30)
RETURNS INTEGER AS $$
DECLARE supprimees INTEGER;
BEGIN
    WITH del AS (
        DELETE FROM notifications
        WHERE created_at < CURRENT_TIMESTAMP - (p_jours || ' days')::interval
        RETURNING 1
    )
    SELECT COUNT(*) INTO supprimees FROM del;
    RETURN supprimees;
END;
$$ LANGUAGE plpgsql;

-- ---------------------------------------------------------------------
-- 6) PRIVILEGES : le backend se connecte en chatbot_readonly
-- ---------------------------------------------------------------------
GRANT SELECT, INSERT, UPDATE, DELETE ON notifications TO chatbot_readonly;
GRANT USAGE, SELECT ON SEQUENCE notifications_id_seq TO chatbot_readonly;

GRANT EXECUTE ON FUNCTION destinataires_pharmaciens() TO chatbot_readonly;
GRANT EXECUTE ON FUNCTION
    notification_non_lue_existe(INTEGER, VARCHAR, INTEGER, INTEGER, INTEGER, INTEGER)
    TO chatbot_readonly;
GRANT EXECUTE ON FUNCTION generer_notifications_periodiques() TO chatbot_readonly;
GRANT EXECUTE ON FUNCTION nettoyer_notifications_anciennes(INTEGER) TO chatbot_readonly;

COMMIT;

-- =====================================================================
-- 7) RAPATRIEMENT de l'historique (ancienne table -> nouvelle)
--    L'ancien modele etait global : les lignes sont attribuees au
--    PREMIER pharmacien. Les sources orphelines sont ecartees.
-- =====================================================================
BEGIN;
INSERT INTO notifications
    (utilisateur_id, produit_id, commande_id, vente_id,
     type, titre, description, is_read, created_at)
SELECT d.id,
       CASE WHEN a.type IN ('stock','peremption') THEN a.source_id END,
       CASE WHEN a.type =  'commande'             THEN a.source_id END,
       CASE WHEN a.type =  'vente'                THEN a.source_id END,
       CASE a.type WHEN 'stock'      THEN 'stock_faible'
                   WHEN 'peremption' THEN 'peremption'
                   WHEN 'vente'      THEN 'vente_enregistree'
                   WHEN 'commande'   THEN 'commande_attente' END,
       a.titre, a.description,
       COALESCE(a.is_read, FALSE),
       COALESCE(a.created_at, CURRENT_TIMESTAMP)
FROM notifications_archive a
CROSS JOIN LATERAL (
    SELECT id FROM utilisateurs WHERE role = 'pharmacien' ORDER BY id LIMIT 1
) d
WHERE a.type IN ('stock','peremption','vente','commande')
  AND a.source_id IS NOT NULL
  AND (
        (a.type IN ('stock','peremption')
         AND EXISTS (SELECT 1 FROM produits  WHERE id = a.source_id))
     OR (a.type = 'commande'
         AND EXISTS (SELECT 1 FROM commandes WHERE id = a.source_id))
     OR (a.type = 'vente'
         AND EXISTS (SELECT 1 FROM ventes    WHERE id = a.source_id))
  );
COMMIT;

-- =====================================================================
-- 8) VERIFICATION / PURGE FINALE (manuelles, apres controle)
-- =====================================================================
-- SELECT type, COUNT(*) FROM notifications GROUP BY type ORDER BY 2 DESC;
-- SELECT COUNT(*) AS archive FROM notifications_archive;
-- Une fois les comptes faits :
-- DROP TABLE notifications_archive;
