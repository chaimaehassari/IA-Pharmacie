-- =====================================================================
-- CORRECTION : DEDOUBLONNAGE TEMPOREL DES NOTIFICATIONS
-- Assistant IA Pharmacie -- PostgreSQL 12+
-- Fichier : seed/04_notification_dedup_temporel.sql
--
-- Problème corrigé :
--   La garde initiale (notification_non_lue_existe) ne bloquait la
--   recréation que tant qu'un EXEMPLAIRE NON LU existait. Dès qu'une
--   alerte était marquée lue, le balayage planifié en régénérait une
--   copie identique au rafraîchissement suivant : le marquage "lu"
--   semblait sans effet sur le badge.
--
-- Correction :
--   La garde devient temporelle : une alerte identique (destinataire,
--   type, source) créée il y a moins de 7 jours bloque toute recréation,
--   QU'ELLE SOIT LUE OU NON. Une récurrence légitime réapparaît donc
--   au plus tard une semaine plus tard si la cause persiste.
--
-- À exécuter APRÈS seed/03_migration_notifications_v2.sql.
-- =====================================================================
BEGIN;

-- Nouvelle garde temporelle (remplace notification_non_lue_existe)
CREATE OR REPLACE FUNCTION notification_recente_existe(
    p_user INTEGER, p_type VARCHAR, p_produit INTEGER,
    p_commande INTEGER, p_vente INTEGER, p_prediction INTEGER,
    p_jours INTEGER DEFAULT 7)
RETURNS BOOLEAN AS $$
    SELECT EXISTS (
        SELECT 1 FROM notifications
        WHERE utilisateur_id = p_user AND type = p_type
          AND created_at > CURRENT_TIMESTAMP - (p_jours || ' days')::interval
          AND produit_id    IS NOT DISTINCT FROM p_produit
          AND commande_id   IS NOT DISTINCT FROM p_commande
          AND vente_id      IS NOT DISTINCT FROM p_vente
          AND prediction_id IS NOT DISTINCT FROM p_prediction
    );
$$ LANGUAGE sql STABLE;

GRANT EXECUTE ON FUNCTION
    notification_recente_existe(INTEGER, VARCHAR, INTEGER, INTEGER, INTEGER, INTEGER, INTEGER)
    TO chatbot_readonly;

-- ---------------------------------------------------------------------
-- Les fonctions déclencheuses sont recréées à l'identique, seuls les
-- appels à la garde changent. CREATE OR REPLACE conserve les triggers.
-- ---------------------------------------------------------------------

-- Péremption -----------------------------------------------------------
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
        WHERE NOT notification_recente_existe(d, 'peremption', NEW.id, NULL, NULL, NULL);
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Stock faible ----------------------------------------------------------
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
        WHERE NOT notification_recente_existe(d, 'stock_faible', NEW.id, NULL, NULL, NULL);
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Commande en attente ----------------------------------------------------
CREATE OR REPLACE FUNCTION trg_check_commande_attente() RETURNS TRIGGER AS $$
BEGIN
    INSERT INTO notifications (utilisateur_id, commande_id, type, titre, description)
    SELECT d,
           NEW.id, 'commande_attente',
           'Commande en attente',
           NEW.quantite || ' unité(s) — commande #' || NEW.id
    FROM destinataires_pharmaciens() AS d
    WHERE NOT notification_recente_existe(d, 'commande_attente', NULL, NEW.id, NULL, NULL);
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Rupture prédite ---------------------------------------------------------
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
    WHERE NOT notification_recente_existe(d, 'rupture_predite', NEW.produit_id,
                                          NULL, NULL, NEW.id);
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Balayage planifié --------------------------------------------------------
CREATE OR REPLACE FUNCTION generer_notifications_periodiques()
RETURNS INTEGER AS $$
DECLARE total INTEGER := 0;
BEGIN
    WITH ins AS (
        INSERT INTO notifications (utilisateur_id, produit_id, type, titre, description)
        SELECT d, p.id, 'peremption',
               'Produit proche de péremption',
               p.nom || ' expire le ' || TO_CHAR(p.date_peremption, 'DD/MM/YYYY')
        FROM produits p, destinataires_pharmaciens() d
        WHERE p.date_peremption BETWEEN CURRENT_DATE AND CURRENT_DATE + 30
          AND NOT notification_recente_existe(d, 'peremption', p.id, NULL, NULL, NULL)
        RETURNING 1
    ) SELECT COUNT(*) INTO total FROM ins;

    WITH ins AS (
        INSERT INTO notifications (utilisateur_id, produit_id, type, titre, description)
        SELECT d, p.id, 'stock_faible',
               'Stock faible',
               p.nom || ' : ' || p.quantite_stock || ' restants (seuil '
                   || p.seuil_alerte || ')'
        FROM produits p, destinataires_pharmaciens() d
        WHERE p.quantite_stock <= p.seuil_alerte
          AND NOT notification_recente_existe(d, 'stock_faible', p.id, NULL, NULL, NULL)
        RETURNING 1
    ) SELECT total + COUNT(*) INTO total FROM ins;

    RETURN total;
END;
$$ LANGUAGE plpgsql;

-- Ancienne garde devenue inutilisée
DROP FUNCTION IF EXISTS
    notification_non_lue_existe(INTEGER, VARCHAR, INTEGER, INTEGER, INTEGER, INTEGER);

COMMIT;
