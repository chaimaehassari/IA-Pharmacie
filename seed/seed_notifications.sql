-- Insertion de notifications de démonstration : OBSOLÈTE depuis la
-- migration seed/03_migration_notifications_v2.sql.
--
-- La génération est désormais automatique côté base :
--   - déclencheurs à l'écriture sur produits, commandes, ventes et
--     predictions (une notification par destinataire pharmacien) ;
--   - balayage planifié generer_notifications_periodiques() pour les
--     alertes dépendant du temps (péremption, dérive du stock), relancé
--     à chaque consultation du panneau par l'application Flask.
--
-- Ce fichier n'a donc plus rien à insérer manuellement. Les anciennes
-- lignes globales sont conservées dans notifications_archive.

SELECT 0;
