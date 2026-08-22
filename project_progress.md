# Journal d'avancement — Assistant IA Pharmacie

> Document technique d'avancement du projet **Assistant IA Pharmacie**, servant de base
> à la rédaction du rapport de stage.
>
> **État :** version provisoire — reflète le travail réalisé à la date du document.

---

## Table des matières

1. [Présentation du projet](#1-présentation-du-projet)
2. [Architecture générale](#2-architecture-générale)
3. [Technologies utilisées](#3-technologies-utilisées)
4. [Base de données](#4-base-de-données)
5. [Fonctionnalités développées](#5-fonctionnalités-développées)
6. [Organisation du projet](#6-organisation-du-projet)
7. [API Flask](#7-api-flask)
8. [Difficultés rencontrées](#8-difficultés-rencontrées)
9. [État d'avancement](#9-état-davancement)
10. [Prochaines étapes](#10-prochaines-étapes)

---

## 1. Présentation du projet

### Nom du projet

**Assistant IA Pharmacie** — Application web de gestion et d'analyse pour une pharmacie,
intégrant un assistant conversationnel basé sur un modèle de langage (LLM).

### Objectif

Fournir aux pharmaciens un outil unique qui :

- présente en temps réel un **tableau de bord** des activités de la pharmacie
  (ventes, stock, chiffre d'affaires, péremption, commandes) ;
- permet de **questionner la base de données en langage naturel** grâce à un assistant IA
  (ex. : « Quels produits sont en rupture de stock ? ») ;
- offre une **analyse détaillée** des ventes, des produits, du stock, des fournisseurs
  et des commandes sur différentes périodes ;
- alerte le pharmacien via des **notifications dynamiques** (stock faible, péremption,
  nouvelles ventes, commandes en attente).

### Problématique

Les outils de gestion classiques d'une pharmacie exigent une connaissance du SQL ou des
interfaces complexes pour extraire la moindre information. Le pharmacien ne connaît ni
la structure de la base ni le langage SQL, ce qui limite fortement l'exploitation des
données déjà collectées (ventes, stocks, commandes). Il faut donc :

- rendre l'information accessible **sans aucune compétence technique** ;
- générer automatiquement des requêtes SQL **correctes et sûres** à partir de questions
  en français ;
- garantir la **sécurité des données** (lecture seule, pas d'altération possible).

### Solution proposée

Une application web complète reposant sur :

1. un **frontend HTML/CSS/JavaScript** (Bootstrap 5, Chart.js) avec une interface
   moderne en thème sombre, entièrement en français ;
2. une **API Flask** en Python qui expose les pages et les endpoints JSON ;
3. une **base PostgreSQL** (`pharmacie_db`) interrogée exclusivement en lecture seule
   par un rôle dédié ;
4. un **assistant IA** qui transforme une question en langage naturel en requête SQL
   (`NL → SQL`), exécute la requête de façon contrôlée, puis rédige une réponse
   naturelle en français, avec affichage des résultats sous forme de tableau ;
5. un système de **notifications dynamiques** générées à partir des données réelles
   de la base, et non pas écrites en dur dans le code.

---

## 2. Architecture générale

### 2.1 Description des couches

| Couche | Composant | Rôle |
|---|---|---|
| Frontend | Pages HTML (Jinja2) + JavaScript (`static/*.js`) + CSS (`static/*.css`) | Interface utilisateur, appels API via `fetch()`, graphiques Chart.js |
| Backend | `app/app.py` (Flask) | Serveur web : sert les pages et l'API REST JSON |
| Couche d'accès aux données | `app/database.py` (psycopg2) | Toutes les requêtes SQL (dashboard, analytics, notifications…), connexion **lecture seule** |
| Assistant IA | `app/llm.py` (Groq API) | Génération du SQL à partir de la question, génération de la réponse naturelle française |
| Base de données | PostgreSQL (`pharmacie_db`) | Persistance des données métier (produits, ventes, commandes, fournisseurs…) |
| API alternative | `app/main.py` (FastAPI + Uvicorn) | Variante de l'API d'assistant (`POST /chat`) avec CORS ouvert, utile pour des tests hors Flask |

### 2.2 Communication API

- Le frontend communique avec Flask exclusivement en **JSON** via `fetch()`.
- Les données du dashboard sont chargées en **parallèle** (`Promise.all`) pour un
  affichage rapide.
- L'assistant envoie sa question par `POST /chat` (`{"question": "..."}`) et reçoit
  la réponse naturelle, les résultats SQL et le SQL généré (le SQL n'est plus affiché
  dans l'interface, il sert au débogage serveur).
- Les notifications sont rafraîchies à l'ouverture du menu, au retour sur l'onglet
  et toutes les 60 secondes.

### 2.3 Schéma d'architecture

```mermaid
flowchart TB
    subgraph Navigateur["Navigateur (client)"]
        UI["Interface HTML/CSS/JS<br/>Bootstrap 5 · Chart.js"]
        JS["Scripts JS<br/>dashboard.js · chat.js · analytics.js<br/>alerts.js · expiration.js · commandes.js · notifications.js"]
    end

    subgraph Serveur["Serveur Flask"]
        APP["app.py — routes<br/>pages HTML + API JSON"]
        DB_LAYER["database.py — accès données<br/>psycopg2 · connexion lecture seule"]
        LLM["llm.py — assistant IA<br/>NL → SQL → réponse naturelle"]
    end

    PG[("PostgreSQL<br/>pharmacie_db")]
    GROQ[("Groq API<br/>Llama 3.3 70B (LLM)")]

    UI --> JS
    JS -->|"fetch() JSON<br/>(GET/POST)"| APP
    APP -->|"rendu Jinja2"| UI
    APP --> DB_LAYER
    DB_LAYER -->|"SQL SELECT"| PG
    PG -->|"résultats"| DB_LAYER
    DB_LAYER -->|"JSON"| APP
    APP -->|"POST /chat"| LLM
    LLM -->|"prompt + question"| GROQ
    GROQ -->|"SQL généré"| LLM
    LLM -->|"exécution contrôlée"| DB_LAYER
    DB_LAYER -->|"résultats JSON"| LLM
    LLM -->|"réponse naturelle"| APP
```

> **Note :** une API FastAPI alternative (`app/main.py`) expose également `POST /chat`
> avec CORS ouvert et `GET /` (health check), en réutilisant le même module `llm.py`.

---

## 3. Technologies utilisées

### Python

Langage principal du projet. Choix motivé par :

- sa grande lisibilité et sa rapidité de développement ;
- son écosystème riche pour le web (Flask, FastAPI) et les bases de données (psycopg2) ;
- sa parfaite intégration avec les SDK des fournisseurs de LLM (Groq) ;
- les scripts utilitaires (insertion de données de test, connexion de test).

### Flask

Framework web retenu pour le serveur :

- **léger et simple** : suffisant pour servir des pages et une API JSON ;
- **templating Jinja2** intégré pour les pages HTML ;
- flexible : le même processus gère les routes de pages (`/`, `/chatbot`…) et les
  endpoints API (`/dashboard`, `/api/...`).

### PostgreSQL

Système de gestion de base de données relationnelle :

- **robuste et fiable**, adapté à des données métier critiques (pharmacie) ;
- **SQL riche** : `ILIKE`, `date_trunc`, intervalles de dates, fenêtres de dates —
  largement exploitées pour les graphiques ;
- **gestion fine des droits** : création d'un rôle applicatif en **lecture seule**
  (`chatbot_readonly`) pour sécuriser l'exécution des requêtes générées par l'IA ;
- fonctions d'agrégation puissantes pour les statistiques (CA, quantités, tops).

### HTML

Structure des interfaces (templates Jinja2). Chaque page suit un layout commun :
sidebar fixe, topbar (recherche, date, notifications), fil d'Ariane et zone de contenu.

### CSS

Mise en forme de l'application :

- `dashboard.css` (~31 Ko) : thème sombre complet, layout, cartes KPI, chat, listes ;
- `analytics.css` : styles spécifiques à la page Analytics ;
- `lists.css` : styles des pages de listes (alertes, péremption, commandes) ;
- Bootstrap 5.3.3 et Bootstrap Icons via CDN pour la base du composant UI ;
- police **Inter** (Google Fonts).

### JavaScript

Côté client :

- **appels API en `fetch()`** avec gestion d'erreurs centralisée (`fetchJSON`) ;
- **graphiques Chart.js 4.4.1** (courbes, donuts, barres) ;
- **navigation SPA** côté dashboard (changement de vue sans rechargement) ;
- fonctionnalités interactives : recherche avec débounce (300 ms), tri, pagination,
  filtres par statut, suggestions de questions, indicateur « l'assistant écrit… » ;
- **échappement HTML systématique** des données serveur (anti-XSS) ;
- formatage français des montants (« 581,00 DH ») et des dates (« 28/07/2026 »).

### psycopg2

Connecteur PostgreSQL pour Python :

- piloté par `RealDictCursor` : les résultats sont retournés comme des dictionnaires
  directement sérialisables en JSON ;
- sessions en **lecture seule** (`conn.set_session(readonly=True)`) ;
- requêtes paramétrées (`%s`) pour éviter les injections SQL.

### Groq API (LLM)

Service d'inférence LLM utilisé par l'assistant (modèle **`llama-3.3-70b-versatile`**) :

- **deux appels par question** :
  1. génération du SQL à partir d'un prompt système détaillé (schéma, règles métier,
     règles techniques strictes : `SELECT` uniquement, français, sans markdown) ;
  2. rédaction de la réponse naturelle en français à partir des résultats JSON
     (format des prix en DH, dates en français, aucun jargon technique).
- `temperature=0` pour la génération SQL (déterminisme), `0.2` pour la réponse naturelle ;
- API gratuite utilisée en phase de développement ;
- le SQL généré n'est **jamais exécuté tel quel** : il passe par la validation de
  `execute_select()` (voir section 5 — Sécurité).

### Git

- Outil de **gestion de versions** prévu pour le suivi du projet et la collaboration.
- **Point d'attention :** le dossier de travail n'est **pas encore initialisé** en
  dépôt Git (aucun dossier `.git` détecté). L'initialisation fait partie des prochaines
  étapes afin de tracer l'historique des modifications du code.

---

## 4. Base de données

Base : **`pharmacie_db`** (PostgreSQL). Rôle applicatif : **`chatbot_readonly`**
(lecture seule, droits restreints sur la table `notifications` pour l'écriture du
statut de lecture).

### 4.1 Tables

#### `fournisseurs`

- **Rôle :** référentiel des fournisseurs de la pharmacie.
- **Colonnes :** `id`, `nom`, `telephone`, `email`.
- **Relations :** un fournisseur fournit plusieurs produits ; reçoit plusieurs commandes.

#### `produits`

- **Rôle :** catalogue des médicaments et articles en vente.
- **Colonnes :** `id`, `nom`, `categorie`, `fournisseur_id`, `prix_achat`,
  `prix_vente`, `quantite_stock`, `seuil_alerte`, `date_peremption`.
- **Relations :** appartient à un fournisseur (`fournisseur_id → fournisseurs.id`) ;
  vendu via plusieurs ventes ; concerné par plusieurs commandes et prédictions.

#### `ventes`

- **Rôle :** enregistrement des ventes réalisées (source du chiffre d'affaires).
- **Colonnes :** `id`, `produit_id`, `date_vente`, `quantite`, `prix_unitaire_vente`.
- **Relations :** chaque vente concerne un produit (`produit_id → produits.id`).
- **Note :** le CA est calculé par `SUM(quantite * prix_unitaire_vente)`.

#### `commandes`

- **Rôle :** commandes passées aux fournisseurs pour réapprovisionner le stock.
- **Colonnes :** `id`, `fournisseur_id`, `produit_id`, `quantite`, `date_commande`,
  `date_livraison_prevue`, `statut`.
- **Statuts utilisés :** `en_attente`, `livree`, `annulee`.
- **Relations :** concerne un fournisseur et un produit.

#### `predictions`

- **Rôle :** table prévue pour stocker les prévisions de ventes / besoins en stock.
- **Colonnes :** `id`, `produit_id`, `type`, `valeur_predite`, `date_prediction`,
  `periode_cible`.
- **Relations :** chaque prédiction concerne un produit (`produit_id → produits.id`).
- **État actuel :** table présente dans le schéma de référence fourni à l'IA, mais
  **non encore exploitée** par l'application (module à développer).

#### `utilisateurs`

- **Rôle :** comptes des utilisateurs de l'application.
- **Colonnes :** `id`, `nom`, `email`, `mot_de_passe_hash`, `role`.
- **Relations :** un utilisateur émet plusieurs requêtes (voir `historique_requetes`).
- **État actuel :** utilisée uniquement comme compteur (« Clients ») dans les
  mini-statistiques ; pas d'authentification implémentée.

#### `historique_requetes`

- **Rôle :** archive des conversations avec l'assistant IA : la question, le SQL
  généré (traçabilité technique, jamais affiché), **le texte de la réponse
  naturelle**, le tableau de résultats affiché par le chatbot.
- **Colonnes :** `id`, `utilisateur_id`, `question_nl`, `sql_genere`,
  `reponse_nl` (TEXT), `resultat_json` (JSONB), `date_requete`,
  `statut_validation`.
- **`resultat_json`** : contient `{"colonnes": [...], "lignes": [[...], ...]}` —
  l'ordre des colonnes y est préservé (JSONB ne garantit pas l'ordre des clés d'un
  objet), ce qui permet de **reproduire exactement le tableau affiché** par le chatbot
  lors des exports CSV / PDF et de l'archive.
- **`reponse_nl`** : texte de la réponse générée par le LLM ; pour les requêtes
  refusées, le message d'erreur affiché dans le chat. Les conversations
  antérieures à l'ajout de la colonne affichent « Réponse non enregistrée ».
- **Relations :** rattachée à un utilisateur.
- **État actuel :** alimentée automatiquement à chaque question métier **valide**
  posée à l'assistant (statut `validee`) ; les messages non métier, hors domaine
  ou sans SQL valide ne sont **pas** enregistrés. Consultable sur la page `/history` sous forme
  **d'archive de conversations** (bulles question / réponse + tableau de résultats),
  avec suppression unitaire / totale et exports CSV / PDF par conversation. Le SQL
  n'apparaît **jamais** dans l'interface.

#### `notifications`

- **Rôle :** notifications affichées dans la topbar (stock faible, péremption, ventes,
  commandes en attente). Alimentée par une **synchronisation automatique** avec les
  données réelles.
- **Colonnes :**
  - `id` — SERIAL, clé primaire ;
  - `type` — VARCHAR(50) NOT NULL (`stock`, `peremption`, `vente`, `commande`) ;
  - `source_id` — INTEGER, id de la ligne d'origine (produit / vente / commande) ;
  - `titre` — VARCHAR(255) NOT NULL ;
  - `description` — TEXT ;
  - `is_read` — BOOLEAN NOT NULL DEFAULT FALSE ;
  - `created_at` — TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP.
- **Index :** `idx_notifications_read` (sur `is_read`), `idx_notifications_created`
  (sur `created_at DESC`).
- **Relations :** `source_id` est une référence *polymorphe* vers l'une des tables
  `produits`, `ventes` ou `commandes` (pas de contrainte de clé étrangère).

### 4.2 Droits d'accès

- Rôle `chatbot_readonly` : **SELECT** sur les tables métier (lecture seule).
- Sur `notifications` (créée après le rôle) : `GRANT SELECT, INSERT, UPDATE, DELETE`
  + `USAGE, SELECT` sur la séquence — nécessaire pour que l'application puisse
  synchroniser et marquer les notifications (voir script `setup_notifications.sql`).

### 4.3 Diagramme de la base de données

```mermaid
erDiagram
    fournisseurs ||--o{ produits : "fournit"
    fournisseurs ||--o{ commandes : "reçoit"
    produits ||--o{ ventes : "est vendu"
    produits ||--o{ commandes : "est commandé"
    produits ||--o{ predictions : "fait l'objet de"
    utilisateurs ||--o{ historique_requetes : "émet"

    fournisseurs {
        int id PK
        varchar nom
        varchar telephone
        varchar email
    }
    produits {
        int id PK
        varchar nom
        varchar categorie
        int fournisseur_id FK
        numeric prix_achat
        numeric prix_vente
        int quantite_stock
        int seuil_alerte
        date date_peremption
    }
    ventes {
        int id PK
        int produit_id FK
        date date_vente
        int quantite
        numeric prix_unitaire_vente
    }
    commandes {
        int id PK
        int fournisseur_id FK
        int produit_id FK
        int quantite
        date date_commande
        date date_livraison_prevue
        varchar statut
    }
    predictions {
        int id PK
        int produit_id FK
        varchar type
        numeric valeur_predite
        date date_prediction
        varchar periode_cible
    }
    utilisateurs {
        int id PK
        varchar nom
        varchar email
        varchar mot_de_passe_hash
        varchar role
    }
    historique_requetes {
        int id PK
        int utilisateur_id FK
        text question_nl
        text sql_genere
        timestamp date_requete
        varchar statut_validation
    }
    notifications {
        int id PK
        varchar type
        int source_id
        varchar titre
        text description
        boolean is_read
        timestamp created_at
    }
```

---

## 5. Fonctionnalités développées

### 5.1 Dashboard dynamique connecté à PostgreSQL

- **Objectif :** donner au pharmacien un aperçu immédiat de l'activité de la pharmacie.
- **Fonctionnement :** au chargement, `dashboard.js` appelle **7 endpoints en
  parallèle** (`Promise.all`) et remplit :
  - 4 **cartes KPI** : nombre total de produits, produits en alerte (stock ≤ seuil),
    chiffre d'affaires (DH), produits proches de péremption (30 jours) ;
  - 2 **graphiques Chart.js** : évolution du CA sur 12 mois (les mois sans vente sont
    complétés à 0) et répartition des produits par catégorie (donut) ;
  - 3 **listes** : alertes récentes, produits proches de péremption (badge de jours
    restants coloré), dernières commandes ;
  - 4 **mini-statistiques** : catégories, fournisseurs, commandes, clients.
  - Un bouton « Actualiser » recharge l'ensemble.
- **Fichiers :** `app/static/dashboard.js`, `app/templates/dashboard.html`,
  `app/static/dashboard.css`, fonctions `get_dashboard_stats()`, `get_revenue_trend()`,
  `get_category_distribution()`, `get_low_stock_products()`, `get_expiring_products()`,
  `get_recent_orders()`, `get_mini_stats()` dans `app/database.py`.

### 5.2 Assistant IA générant du SQL

- **Objectif :** permettre d'interroger la base en français, sans connaissance du SQL.
- **Fonctionnement :** pipeline en 4 étapes dans `llm.py` :
   0. **Validation du message** (avant tout appel au LLM) — les messages qui ne
      ressemblent pas à une question métier (vide, ponctuation seule « ??? »,
      chiffres seuls « 123 », salutations « salut », « cc », remerciements « merci »,
      bavardage « comment ça va ? », « qui es-tu ? ») reçoivent immédiatement le
      message d'information *« Je suis l'Assistant IA Pharmacie… »* : **aucun appel
      au LLM, aucun SQL, aucune requête PostgreSQL, aucun enregistrement en
      historique** ;
   1. **Génération SQL** — le prompt système contient le schéma complet de la base et
      des règles métier (rupture de stock = `quantite_stock <= seuil_alerte`,
      « expire bientôt » = 30 jours, CA = `SUM(quantite * prix_unitaire_vente)`,
      recherche produit avec `ILIKE '%...%'`, etc.) et des règles strictes (SELECT
      uniquement, noms de colonnes exacts, français, pas de markdown) ; si la question
      ne concerne pas la pharmacie (culture générale, politique, bavardage), le
      modèle doit répondre `HORS_DOMAINE` — cette réponse n'est jamais exécutée ;
   2. **Exécution contrôlée** — la requête passe par `execute_select()` (validation
      « SELECT uniquement », mots interdits, connexion en lecture seule) ;
   3. **Réponse naturelle** — un second appel au LLM rédige une réponse professionnelle
      en français à partir des résultats (prix en DH, dates en français, liste concise).
   Une question **hors domaine** ou dont le SQL est invalide / refusé / en échec
   d'exécution produit un message d'erreur approprié et **n'est jamais enregistrée**
   dans l'historique ; seule une question valide, exécutée avec succès, est sauvegardée
   (statut `validee`).
- **Interface :** chat conversationnel avec bulles utilisateur / assistant, indicateur
  « l'assistant écrit… », **suggestions cliquables** (« Quels produits sont en rupture
  de stock ? »…), envoi par Entrée ou bouton, `Maj+Entrée` pour une nouvelle ligne,
  tableau HTML généré dynamiquement quand le résultat a plusieurs colonnes.
- **Fichiers :** `app/llm.py` (fonctions `_est_message_valide`, `_analyser_sql`,
  `generate_sql`, `generate_response`, `ask`),
  `app/static/chat.js`, `app/static/dashboard.js` (chat intégré), `app/templates/chat.html`.

### 5.3 Historique des conversations

- **Objectif :** conserver une archive des conversations avec l'assistant IA —
  et non des requêtes SQL.
- **Fonctionnement :**
  - à chaque question, `llm.py` enregistre **automatiquement** dans
    `historique_requetes` : l'utilisateur (premier rôle `pharmacien`), la question,
    **le texte de la réponse générée** (`reponse_nl` ; message d'erreur si la
    requête a été refusée), le tableau de résultats affiché (`resultat_json` au
    format `{"colonnes", "lignes"}`) et le statut (`validee` / `rejetee`) — aucune
    saisie manuelle ;
  - la page `/history` affiche chaque échange sous forme de **conversation** :
    bulle utilisateur (question) puis bulle assistant (réponse + tableau de
    résultats), avec le **même rendu que le chat** (`msg-user` / `msg-bot`) ;
    en-tête date / heure et boutons **Export CSV**, **Export PDF**, **Supprimer** ;
  - recherche (debounce 300 ms) sur la question **ou la réponse**, pagination ;
  - bouton **Supprimer** : suppression unitaire avec confirmation ;
  - pas de suppression globale de l'historique : seule la suppression unitaire
    est proposée, pour éviter toute suppression accidentelle ;
  - boutons **CSV / PDF** par conversation : exportent **uniquement le tableau de
    résultats** de la conversation (voir 5.6 et 5.7), jamais le SQL ;
  - le SQL généré reste stocké en base pour la traçabilité technique mais n'est
    **jamais renvoyé à l'interface** (ni modal, ni colonne, ni champ JSON).
- **Fichiers :** `app/templates/history.html`, `app/static/history.js`,
  `app/static/history.css` ; fonctions de `app/database.py` (`get_default_user_id`,
  `save_historique`, `_resultat_payload`, `get_historique`, `get_historique_by_id`,
  `delete_historique`) et `_save_history` dans `app/llm.py`.

### 5.4 Analytics

- **Objectif :** analyse approfondie des performances sur une période choisie.
- **Fonctionnement :**
  - **Filtres de période** : aujourd'hui / cette semaine / ce mois / cette année
    (le mode période personnalisée est supporté côté API via `?from=&to=`) ;
  - **Comparaison vs période précédente** : nombre de ventes, quantités vendues, CA,
    avec variation en pourcentage (▲/▼) et plage analysée ;
  - **Graphique d'évolution des ventes** avec regroupement jour / semaine / mois /
    année (onglets) et sous-titre dynamique ;
  - **Répartition du CA par catégorie** (donut) ;
  - **Évolution du CA par catégorie** (top 6, courbes) ;
  - **Comparaison par mois** de la période actuelle vs précédente (points alignés) ;
  - **Produits les plus rentables** (CA) et **niveaux de stock** (barres colorées,
    rouge sous le seuil) ;
  - **Tableaux** : top produits les plus vendus (quantité + CA) et fournisseurs les
    plus sollicités (nb de commandes, quantité totale) ;
  - **Analyse des commandes** par statut (donut : livrées / en attente / annulées).
  - Tous les endpoints Analytics sont appelés en parallèle ; le changement de période
    recharge uniquement les widgets dépendants du filtre.
- **Fichiers :** `app/templates/analytics.html`, `app/static/analytics.js`,
  `app/static/analytics.css` ; fonctions Analytics de `app/database.py`
  (`get_sales_evolution`, `get_sales_comparison`, `get_sales_by_category_evolution`,
  `get_sales_comparison_by_period`, `get_top_sold_products`, `get_top_revenue_products`,
  `get_sales_by_category`, `get_stock_levels`, `get_top_suppliers`,
  `get_orders_analysis`) et l'outil de périodes `period_bounds` / `previous_period_bounds`.

### 5.5 Notifications dynamiques

- **Objectif :** alerter le pharmacien en temps réel sur les points d'attention.
- **Fonctionnement :**
  - à chaque chargement, `get_notifications()` **recalcule les notifications attendues**
    depuis les données réelles : stock faible, produits proches de péremption
    (30 jours), 5 dernières ventes, commandes en attente ;
  - **synchronisation** avec la table `notifications` : insertion si absente, mise à
    jour si le contenu a changé, suppression si la source a disparu (la date de
    création existante est conservée pour un temps relatif stable) ;
  - l'API renvoie la liste (max 50, triée par date) et le **nombre de non lues** ;
  - **badge** clignotant avec compteur (« 99+ » au-delà), **temps relatif** en français
    (« À l'instant », « Il y a 2 h », « Hier »…), icône et couleur par type ;
  - clic sur une notification : marquage « lu » immédiat (via `sendBeacon` pour
    survivre à la navigation), puis **redirection ciblée** avec surlignage de la ligne
    (`?t=stock&id=…` → `/alerts`, `?t=peremption` → `/expiration`, `?t=commande` →
    `/commandes`, `?t=vente` → `/analytics` avec bandeau du détail de la vente) ;
  - « Tout marquer lu » ; rafraîchissement à l'ouverture du menu, au retour sur
    l'onglet et toutes les 60 s.
- **Fichiers :** `app/static/notifications.js`, endpoints `/api/notifications`,
  `/api/notifications/read-all`, `/api/notifications/read`, `/api/vente/<id>` ;
  fonctions `_notifications_sources()`, `get_notifications()`,
  `mark_all_notifications_read()`, `mark_notification_read()`, `get_sale_details()`
  dans `app/database.py`.

### 5.6 Export CSV

- **Objectif :** télécharger le tableau de résultats d'une requête de l'historique.
- **Fonctionnement :** chaque ligne de `/history` possède son propre bouton CSV ;
  l'export utilise **uniquement le `resultat_json` enregistré** (jamais le SQL), avec
  les mêmes règles d'affichage que le chatbot (valeurs `null` → vide, dates ISO →
  `JJ/MM/AAAA`), en-têtes = colonnes de la requête, séparateur `;`, BOM UTF-8 pour
  Excel. Résultat vide → ligne « Aucun résultat enregistré pour cette requête. ».
- **Fichiers :** `app/database.py` (`export_historique_csv`, `_export_table`,
  `_format_export_value`), route `GET /api/history/<id>/export/csv` dans `app/app.py`.

### 5.7 Export PDF

- **Objectif :** télécharger un PDF d'une requête de l'historique **identique à ce
  que le chatbot a affiché** : la réponse de l'assistant puis le tableau de résultats.
- **Fonctionnement :** génération via **fpdf2** (aucune dépendance lourde) : la
  **réponse de l'assistant** (même texte que la bulle du chat, police 10,5, 11,2 mm
  d'interligne) puis le **tableau de résultats exactement comme dans le chatbot** —
  valeurs brutes (dates JJ/MM/AAAA, nombres non reformatés, cellules NULL vides),
  en-tête `#232F4E`, lignes alternées, en-tête répété à chaque nouvelle page ;
  tableau rendu uniquement si **≥ 2 colonnes et ≥ 1 ligne** (même règle que `chat.js`).
  Le SQL n'est **jamais** exporté. Résultat vide → seule la réponse est imprimée.
- **Fichiers :** `app/database.py` (`export_historique_pdf`, `_pdf_table`,
  `_pdf_texte`, `_pdf_fonts`), route `GET /api/history/<id>/export/pdf` dans `app/app.py`.
- **Pied de page discret :** « Document généré automatiquement — date à heure » +
  « Page X / Y » (`alias_nb_pages`) ; saut de page corrigé (`y + h > page_break_trigger`,
  le curseur étant figé par `new_y="TOP"`) — 45 lignes → 2 pages au lieu de 109.
- **Nom de fichier dynamique :** généré à partir de la question posée (accents et
  caractères spéciaux supprimés, mots vides retirés, espaces → `_`, uniquement
  `[a-z0-9_-]`, compatible Windows/Linux/macOS) suivi de la date — ex. :
  « Quels produits expirent ce mois-ci ? » → `produits_expirent_ce_mois_2026-08-04.pdf`.
- **Détail technique :** la réponse est servie via `send_file()` + `BytesIO`
  (`as_attachment=True`), ce qui garantit un `Content-Length` exact et élimine les
  réponses tronquées (le `bytearray` de fpdf2 est converti en `bytes`).

### 5.8 Gestion des erreurs

- **Objectif :** ne jamais afficher de page blanche ni de crash non contrôlé.
- **Fonctionnement :**
  - côté API : chaque endpoint est encapsulé dans un `try/except` et renvoie
    `{"error": "..."}` avec un code HTTP adapté (400 paramètre manquant, 404 ressource
    introuvable, 500 erreur interne) ;
  - côté client : `fetchJSON()` vérifie `response.ok` et la présence de `error`, puis
    affiche un **toast** (« Impossible de charger les données ») et un état vide
    dans le tableau — la page reste fonctionnelle ;
  - l'assistant IA distingue : question vide (400), **message non métier** (message
    d'information, sans appel LLM ni historique), **question hors domaine** ou **SQL
    refusé / invalide** (message d'erreur, sans historique), erreur réseau
    (« Erreur : impossible de contacter le serveur »).
- **Fichiers :** `app/app.py`, `app/llm.py` (gestion des `ValueError` dans `ask`),
  `app/static/*.js` (fonctions `fetchJSON`, `showToast`, blocs `catch`).

### 5.9 Navigation

- **Objectif :** une navigation cohérente et moderne entre toutes les sections.
- **Fonctionnement :**
  - **layout commun** sur toutes les pages : sidebar fixe (logo, menu, profil +
    bouton déconnexion), topbar (menu mobile, recherche `Ctrl+K`, date du jour,
    notifications, avatar), fil d'Ariane ;
  - **navigation SPA** sur la page d'accueil : le passage Dashboard ⇄ Assistant IA se
    fait sans rechargement (seule la zone principale change, le breadcrumb et le titre
    de l'onglet sont mis à jour) ; les autres sections (Analytics, Prédictions,
    Historique) sont des pages réelles ;
  - **responsive** : sidebar en tiroir sur mobile avec overlay de fermeture ;
  - bouton déconnexion présent mais **inactif** (aucune session en place —
    message explicite affiché en toast).
- **Fichiers :** layout dans chaque template (`app/templates/*.html`), logique dans
  `app/static/dashboard.js` (fonction `navigateTo`) et `app/static/*.js`
  (sidebar mobile).

### 5.10 Interface utilisateur

- **Objectif :** une interface professionnelle, cohérente et agréable en français.
- **Fonctionnement :**
  - **thème sombre** unifié, police Inter, cartes KPI colorées (bleu / rouge / vert /
    orange), icônes Bootstrap Icons ;
  - **badges et pastilles** de couleur selon la gravité (danger / warning / success)
    pour les stocks, péremptions et statuts de commande ;
  - formatage **français** des montants (« 581,00 DH ») et des dates (« 28/07/2026 ») ;
  - toasts Bootstrap pour les retours d'action ; états vides informatifs
    (« Aucun produit en alerte de stock. ») ;
  - **échappement HTML** de toutes les données serveur (protection XSS) ;
  - **anti-cache** : en-têtes `no-store` sur les pages HTML et revalidation
    systématique des fichiers statiques (corrige des pages /chatbot vides).
- **Fichiers :** `app/static/dashboard.css`, `app/static/lists.css`,
  `app/static/analytics.css`, `app/templates/*.html`.

### 5.11 Sécurité des requêtes SQL

- **Objectif :** garantir qu'une requête générée par l'IA ne peut jamais modifier la
  base ni accéder à d'autres données.
- **Fonctionnement (défense en profondeur) :**
  1. le prompt système interdit tout sauf `SELECT` ;
  2. `execute_select()` rejette toute requête ne commençant pas par `select` et tout
     mot-clé dangereux (`insert`, `update`, `delete`, `drop`, `alter`, `truncate`,
     `grant`, `revoke`) ;
  3. la session PostgreSQL est ouverte en **lecture seule** (`readonly=True`) ;
  4. le rôle `chatbot_readonly` n'a que des droits `SELECT` sur les tables métier.
- **Fichiers :** `app/database.py` (`execute_select`), `app/llm.py` (prompt système).

### 5.12 Données de test

- **Objectif :** disposer d'un jeu de données réaliste pour développer et démontrer
  l'application.
- **Fonctionnement :** `insert_test_data.py` insère (compte `postgres`, port 5433) :
  - 3 produits exemples (Doliprane 1000 mg, Spasfon 80 mg, Efferalgan 500 mg) ;
  - ~84 ventes réparties de février à juillet 2026 (≈14/mois, quantités 1 à 5, poids
    de tirage inversement proportionnel au prix).
- **Fichiers :** `app/insert_test_data.py`.

### 5.13 Gestion globale du thème (Theme Manager)

- **Objectif :** permettre de basculer toute l'application entre mode sombre et
  mode clair, de façon instantanée et persistante.
- **Fonctionnement :**
  - **2 modes** : 🌙 Mode sombre, ☀️ Mode clair ;
  - **persistance** : le choix est enregistré dans `localStorage`
    (`ia-pharmacie-theme`) et restauré au chargement — `theme.js` est chargé dans
    le `<head>` pour appliquer le thème **avant** le premier rendu (aucun flash) ;
  - **application instantanée** : l'attribut `data-theme` posé sur `<html>` +
    `color-scheme` (les contrôles natifs suivent aussi le thème) — **aucun
    rechargement de page** ;
  - **sélecteur centralisé** : `theme.js` injecte lui-même le bouton et le menu
    (🌙 / ☀️ avec coche sur le mode actif) dans `.topbar-right`, juste avant
    les notifications — **aucun code dupliqué dans les templates**, toutes les
    pages actuelles et futures en bénéficient automatiquement ;
  - **mode clair** : `theme.css` surcharge la palette de variables de
    `dashboard.css` (fonds, surfaces, bordures, textes, ombres) et adapte les
    composants codés en dur (pastilles, badges, bulles du chat, tableaux, modales,
    toasts, sélecteur de tri…) ;
  - **graphiques Chart.js** : plugin global enregistré par le Theme Manager
    (`beforeUpdate`) — axes, grilles, légendes, tooltips et bordures des donuts
    sont recolorés automatiquement ; l'événement `themechange` est disponible pour
    le reste de l'application ;
  - les styles du sélecteur et les messages d'erreur du chat (`.chat-error`)
    s'adaptent eux aussi aux deux thèmes.
- **Fichiers :** `app/static/theme.js` (Theme Manager : `setMode`, `getMode`,
  `getTheme`, `getPalette`, injection du sélecteur, plugin Chart),
  `app/static/theme.css` (**source unique des design
  tokens** : palette sombre + claire, composants, sélecteur), `app/static/dashboard.css`
  (layout + composants uniquement, plus de palette) et tous les templates
  (balisage `theme.css` / `theme.js`).

### 5.14 Authentification (session unique pharmacien)

- **Objectif :** protéger toute l'application derrière une connexion par email et
  mot de passe — un seul utilisateur (le pharmacien), aucune gestion de rôles.
- **Fonctionnement :**
  - **page `/login`** : design premium et sobre (glassmorphism, grille fine,
    champs avec icônes, animations d'entrée, erreur compacte animée sous le
    mot de passe), entièrement
    responsive, carte aux proportions compactes et cohérente avec le reste de
    l'application (source unique des tokens : `theme.css`) ;
  - **vérification des identifiants** : `authentifier_utilisateur()` dans
    `database.py` — `bcrypt.checkpw` sur `utilisateurs.mot_de_passe_hash`
    (email insensible à la casse, hashes illisibles traités comme invalides) ;
  - **session sécurisée** : cookie Flask `ia_pharmacie_session`
    (`HttpOnly`, `SameSite=Lax`, 30 jours), `SECRET_KEY` dans `.env` ;
  - **protection globale** : garde `before_request` — toute page ou toute API
    (`/api/*`) exige une session active (redirection `/login` ou `401` JSON) ;
    `/login` et `/static/` restent publics ;
  - **Déconnexion** : `POST /logout` (détruit la session), bouton branché sur les
    7 pages (le toast « aucune session active » a été supprimé).
- **Utilisateur de démonstration :** `pharmacien@pharmacie.ma` / `Pharma123!`
  (hash bcrypt coût 12), inséré par `app/insert_utilisateur_demo.sql`.
- **Fichiers :** `app/app.py` (routes `/login` GET/POST, `/logout`, garde
  `require_login`), `app/database.py` (`authentifier_utilisateur`),
  `app/templates/login.html`, `app/static/login.css`, `app/static/login.js`,
  `app/insert_utilisateur_demo.sql`, `.env` (`SECRET_KEY`), `requirements.txt`
  (`bcrypt`), les 7 fichiers JS des pages (bouton Déconnexion).

### 5.15 Refonte visuelle unifiée (design tokens + carte de connexion compacte)

- **Objectif :** faire adopter à **toute l'application** l'identité graphique de
  la page de connexion (glassmorphism, couleurs, ombres, champs, animations), en
  mode sombre comme en mode clair, et compacter la carte de connexion aux
  proportions Notion / Linear / Vercel / Stripe.
- **Design tokens — source unique dans `theme.css` :**
  - la palette complète (couleurs, verre, ombres, champs, grille) est
    désormais définie **uniquement dans `theme.css`** (sombre sur `:root`, clair
    sous `html[data-theme="light"]`) — chargé par toutes les pages, y compris
    `/login` (ce qui corrige une dépendance de variables non résolue) ;
  - `dashboard.css` ne garde que les variables de layout (`--sidebar-w`) ;
  - nouveaux tokens : `--glass-blur` (22 px), `--glass-saturate` (140 %),
    `--card-highlight` (liseré lumineux `inset`), `--surface-glass` (dégradé de
    vitre à 3 paliers), `--input-bg` / `--input-bg-focus` / `--input-ring`
    (champs type connexion), `--grid-line` (grille fine masquée).
- **Application aux composants :**
  - cartes KPI, panneaux, mini-cartes, cartes d'historique : verre
    `backdrop-filter: blur(22px) saturate(140%)` + ombre `0 40px 90px` +
    liseré lumineux supérieur ;
  - sidebar et topbar : même flou de vitre, liseré discret ;
  - champs (recherche topbar, recherche listes, tri, zone de chat) : fond
    `--input-bg`, bordure forte, survol bleuté, anneau de focus `--input-ring` ;
  - bouton d'envoi du chat : dégradé + liseré interne (traitement du bouton
    de connexion) ;
  - fond de toutes les pages : **plat et sobre** (`--bg` uni) + grille fine
    masquée au centre (`body::before`) — style Linear / GitHub / Vercel / Notion.
- **Retrait des éléments décoratifs envahissants :**
- les **halos lumineux colorés** (`--glow-*`, blobs 420-640 px) sont supprimés
  de `theme.css`, du fond `body` et de la page de connexion (`.login-backdrop`,
  `.bg-glow`, animations `glow-drift-*`) — plus aucune sphère derrière les
  cartes ;
- le halo interne des cartes KPI (`.kpi-card::before`) est supprimé (les
  ombres colorées des icônes sont conservées) ;
- les **particules flottantes sont retirées partout** : conteneur `.particles`
  et ses 8 points lumineux (login.html), styles + `particle-rise`
  (login.css / dashboard.css) et injection JavaScript (theme.js) — plus aucun
  point lumineux bleu/violet/vert/orange qui monte dans l'écran ;
- tous les **halos colorés en ombre portée** (`box-shadow` bleu/violet/vert/
  orange) sont retirés : logo et bouton de connexion, logo sidebar, lien actif,
  icônes KPI, avatars du chat, pastille non lue, point "en ligne", messages
  utilisateur, bouton d'envoi, puces de filtre actives, boutons de période et
  bouton danger des modales — seuls restent les ombres sombres neutres, les
  liserés `inset`, les anneaux de focus/erreur fonctionnels et les teintes de
  fond des badges ;
- l'anneau pulsant autour du logo (`ring-pulse`) et le reflet lumineux qui
  traversait le bouton (`.login-submit::before`) sont également supprimés ;
- seuls restent comme ambiances discrètes : fond uni `--bg` + grille fine
  masquée au centre.
- **Carte de connexion compacte (sans toucher aux animations) :**
  - `max-width` 460 px, padding réduit (34/32/26), rayon 20 px ;
  - logo 74 → 60 px (anneau resserré), marque 1.4 rem, tagline resserrée ;
  - champs 12 px de hauteur (rayon 13 px), bouton 12 px 20 px, espacement du
    formulaire 15 px ;
  - centrage parfait conservé (`place-items: center`), le fond (grille fine)
    reste bien visible ; toutes les animations conservées (`card-in`,
    `logo-pop`, `fade-up`, `shake`), ainsi que le mode clair et
    `prefers-reduced-motion`.
- **Message d'erreur de connexion redessiné (compact et animé) :**
  - l'ancien bloc d'alerte (`.login-alert`) laissait un grand espace rouge
    visible en permanence (`display:flex` écrasait l'attribut `hidden`) ;
  - désormais : **aucun espace réservé** quand il n'y a pas d'erreur
    (`display:none` + garde `[hidden]{display:none !important}`), le formulaire
    reste compact ;
  - en cas d'erreur : **petit message élégant juste sous le champ Mot de passe**
    (icône + texte rouge discret, fond rosé léger), entrée animée
    (`error-in`, fade + slide), sortie animée (`error-out`) puis disparition
    totale sans espace vide — style GitHub / Stripe / Notion / Vercel ;
  - le champ Mot de passe est légèrement surligné en rouge
    (`.has-error`), l'erreur se masque automatiquement après 5 s **et dès la
    reprise de la saisie** ; la secousse de la carte est conservée.
- **Fichiers :** `app/static/theme.css` (source unique des tokens),
  `app/static/dashboard.css` (fond sobre + grille, glass des composants),
  `app/static/lists.css` / `history.css` / `analytics.css` (champs
  et cartes alignés), `app/static/theme.js` (Theme Manager, sélecteur),
  `app/static/login.css` (carte compacte + erreur animée),
  `app/static/login.js` (show/hide animés), `app/templates/login.html`.

### 5.16 Sidebar premium : repli en rail d'icônes + nom de l'utilisateur

- **Objectif :** une sidebar moderne et fluide (style Linear / Discord / Notion) :
  ouverture/fermeture douce, contenu principal repositionné sans à-coup, et
  remplacement du profil « Pharmacien » codé en dur par le nom réel du
  pharmacien connecté.
- **Repli en rail d'icônes (desktop ≥ 992 px) :**
  - le bouton menu de la topbar est désormais visible sur **toutes** les tailles
    d'écran ; au clic, la sidebar passe de 272 px à un rail de 76 px
    (`--sidebar-w-collapsed`) ;
  - la largeur (`width`) et le décalage du contenu (`margin-left` du `.main`)
    sont animés sur **0,3 s** avec une courbe premium
    `cubic-bezier(0.22, 1, 0.36, 1)` — aucun saut brutal ;
  - les libellés (`brand-text`, `nav-section-label`, `nav-link span`,
    `user-info`) disparaissent en **fade + slide** (translateX −14 px) à la
    fermeture avec un **stagger inversé** (les derniers libellés s'effacent
    d'abord), et réapparaissent en cascade à l'ouverture (délais 0,05 s → 0,4 s) ;
  - en mode rail : logo, icônes de navigation et avatar centrés ; la carte
    utilisateur passe en colonne (avatar + bouton de déconnexion) ;
  - des `title` sont ajoutés automatiquement aux liens (infobulles en mode rail).
- **Tiroir mobile (≤ 991 px) :** conservation du tiroir + overlay, avec **entrée
  en cascade** (`side-item-in`, chaque élément glisse + fond un par un,
  délais 0,03 s → 0,37 s) ; fermeture au clic sur un lien, l'overlay ou le
  bouton ; repli desktop automatiquement annulé au passage en mobile.
- **Contrôleur centralisé :** la logique (ouverture/fermeture) est déplacée dans
  `theme.js` (`initSidebar`), chargé par toutes les pages — ce qui répare le
  bouton menu **jusque-là inactif sur Analytics, Alertes, Péremption,
  Commandes, Historique et Prédictions** (seul `dashboard.js` le gérait) ;
  `dashboard.js` ne garde que la fermeture du tiroir lors de la navigation SPA.
- **Nom de l'utilisateur :** `app.py` expose `user` (nom + email) à tous les
  gabarits via un `context_processor` (source : session `user_nom` /
  `user_email`) ; la carte profil de la sidebar affiche l'**initiale** (avatar),
  le **nom complet** et l'**email** du pharmacien ; le titre « Bienvenue, … »
  du dashboard est lui aussi personnalisé.
- **Accessibilité :** `prefers-reduced-motion` désactive toutes les transitions
  et animations de la sidebar.
- **Fichiers :** `app/static/dashboard.css` (rail + cascades), `app/static/theme.js`
  (`initSidebar`), `app/static/dashboard.js` (nettoyage), `app/app.py`
  (contexte `user`), les 8 gabarits (carte profil dynamique).

---

## 6. Organisation du projet

### 6.1 Arborescence

```
IA-Pharmacie/
├── .env                        # Variables d'environnement (non versionnées)
│                               #   DB_HOST, DB_PORT, DB_NAME, DB_PASSWORD,
│                               #   GROQ_API_KEY, SECRET_KEY
├── requirements.txt            # Dépendances Python
├── venv/                       # Environnement virtuel Python (à ne pas versionner)
├── app/
│   ├── __init__.py             # Marqueur de paquet (vide)
│   ├── app.py                  # Application Flask : pages + API (toutes les routes)
│   ├── database.py             # Couche d'accès PostgreSQL (psycopg2) : dashboard,
│   │                           #   analytics, alertes, péremption, commandes,
│   │                           #   notifications, sécurité des requêtes
│   ├── llm.py                  # Assistant IA : génération SQL + réponse naturelle
│   │                           #   (Groq API, modèle llama-3.3-70b-versatile)
│   ├── main.py                 # API FastAPI alternative (POST /chat + CORS)
│   ├── insert_test_data.py     # Script d'insertion des données de test
│   ├── insert_donnees_demo.sql # INSERT de données de démonstration (toutes tables)
│   ├── insert_utilisateur_demo.sql # INSERT de l'utilisateur démo (hash bcrypt)
│   ├── setup_notifications.sql # DDL de référence + GRANT sur la table notifications
│   ├── templates/              # Pages HTML (Jinja2)
│   │   ├── login.html          #   Page de connexion (premium, glassmorphism)
│   │   ├── dashboard.html      #   Page d'accueil : dashboard + chat intégré (SPA)
│   │   ├── chat.html           #   Page Assistant IA (standalone)
│   │   ├── analytics.html      #   Page d'analyse
│   │   ├── alerts.html         #   Alertes de stock (recherche/tri/pagination)
│   │   ├── expiration.html     #   Produits proches de péremption
│   │   ├── commandes.html      #   Commandes fournisseurs
│   │   ├── history.html        #   Historique des conversations IA
│   │   └── predictions.html    #   Prédictions (PLACEHOLDER vide)
│   └── static/                 # Ressources statiques
│       ├── theme.css           #   SOURCE UNIQUE des design tokens (sombre + clair)
│       │                       #   + composants du mode clair + sélecteur de thème
│       ├── dashboard.css       #   Layout global + composants (KPI, chat, listes,
│       │                       #   fond sobre + grille, sidebar rail d'icônes) — pas de palette
│       ├── theme.js            #   Theme Manager : 2 modes (sombre/clair), persistance,
│       │                       #   sélecteur de thème, plugin Chart.js, sidebar (initSidebar)
│       ├── login.css           #   Styles page de connexion (compacte, premium)
│       ├── login.js            #   Logique connexion (fetch, spinner, erreurs)
│       ├── dashboard.js        #   Logique dashboard + SPA + chat intégré
│       ├── analytics.css       #   Styles Analytics
│       ├── analytics.js        #   Logique Analytics (graphiques, filtres)
│       ├── alerts.js           #   Logique alertes de stock
│       ├── expiration.js       #   Logique péremption
│       ├── commandes.js        #   Logique commandes
│       ├── chat.js             #   Logique chatbot standalone
│       ├── notifications.js    #   Panneau de notifications (toutes les pages)
│       ├── lists.css           #   Styles des pages de listes
│       ├── history.js          #   Logique Historique (accordéon, exports)
│       ├── history.css         #   Styles Historique (modales, boutons d'action)
│       ├── script.js           #   (héritage) ancien script chat, non référencé
│       └── style.css           #   (héritage) ancien style, non référencé
└── project_progress.md         # Ce document
```

### 6.2 Rôle des fichiers importants

| Fichier | Rôle |
|---|---|
| `app/app.py` | Cœur du serveur Flask : routes de pages (dont `/login`, `/logout`) + endpoints API. Configure l'anti-cache, la session (cookie `HttpOnly`/`SameSite=Lax`) et la garde d'authentification `require_login`. |
| `app/database.py` | Toute la logique SQL applicative (plus de 1 500 lignes) : connexion, validation SELECT, dashboard, analytics, listes, notifications, historique (sauvegarde, lecture, suppression, exports CSV/PDF avec fpdf2), outils de périodes, authentification (`authentifier_utilisateur`, bcrypt). |
| `app/llm.py` | Pipeline NL → SQL → réponse naturelle. Contient le schéma et les règles métier transmis au modèle, le nettoyage du SQL (suppression des balises markdown) et la sérialisation des résultats. |
| `app/main.py` | Variante FastAPI de l'API d'assistant (utile pour tester la génération SQL hors du navigateur). |
| `app/setup_notifications.sql` | Documente la structure réelle de la table `notifications` et le `GRANT` nécessaire au rôle applicatif. |
| `app/insert_utilisateur_demo.sql` | Insertion de l'utilisateur de démonstration (`pharmacien@pharmacie.ma` / `Pharma123!`, hash bcrypt coût 12). |
| `app/templates/login.html` + `app/static/login.css` / `login.js` | Page de connexion premium et sobre (glassmorphism, grille fine, animations), carte compacte, soumission JSON via fetch. |
| `app/static/theme.css` + `theme.js` | **Source unique des design tokens** (palette sombre + claire, verre, ombres, champs, grille) + Theme Manager (2 modes, persistance, sélecteur injecté, plugin Chart.js, contrôleur sidebar `initSidebar`). |
| `.env` | Configuration sensible (connexion DB, clé API Groq, `SECRET_KEY`) — chargée via `python-dotenv`. |
| `requirements.txt` | Dépendances : `flask`, `groq`, `psycopg2-binary`, `python-dotenv`, `fpdf2`, `bcrypt`. |

> **Note :** `requirements.txt` est aligné sur les dépendances réelles du projet
> (`anthropic`/`pandas` inutilisés ont été retirés ; `bcrypt` ajouté pour l'auth).

---

## 7. API Flask

### 7.1 Routes de pages (HTML)

| Méthode | Route | Page servie |
|---|---|---|
| GET | `/login` | Connexion (email + mot de passe) — publique |
| POST | `/login` | Vérification des identifiants (JSON) — publique |
| POST | `/logout` | Déconnexion (détruit la session) — authentifié |
| GET | `/` | Dashboard (avec assistant intégré, navigation SPA) |
| GET | `/chatbot` | Assistant IA (page dédiée) |
| GET | `/analytics` | Analytics |
| GET | `/predictions` | Prédictions (placeholder) |
| GET | `/history` | Historique des conversations IA |
| GET | `/alerts` | Alertes de stock |
| GET | `/expiration` | Produits proches de péremption |
| GET | `/commandes` | Commandes fournisseurs |

### 7.2 API Dashboard (JSON)

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/dashboard` | Indicateurs principaux : total produits, produits en alerte, CA, produits proches de péremption |
| GET | `/api/dashboard/trend` | CA cumulé des 12 derniers mois (labels + valeurs, mois manquants à 0) |
| GET | `/api/dashboard/categories` | Nombre de produits par catégorie |
| GET | `/api/dashboard/low-stock` | Produits sous le seuil d'alerte (top 5, tri par urgence) |
| GET | `/api/dashboard/expiring` | Produits expirant sous 30 jours (top 6) |
| GET | `/api/dashboard/orders` | 5 dernières commandes (produit, fournisseur, statut) |
| GET | `/api/dashboard/mini-stats` | Compteurs : catégories, fournisseurs, commandes, clients |

### 7.3 API Listes détaillées (JSON)

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/api/alerts` | Tous les produits en alerte : recherche (`search`), tri (`sort` : urgence, nom, stock, seuil, fournisseur), pagination (`page`, `per_page`) |
| GET | `/api/expiring` | Produits expirant dans les 90 prochains jours (`days` ajustable) : recherche + tri (`date`, `nom`, `jours`) |
| GET | `/api/orders` | Toutes les commandes : recherche, filtre par statut (`statut`), pagination |

### 7.4 API Analytics (JSON)

Paramètres communs : `period=today|week|month|year` (+ `from` / `to` pour une période
personnalisée) et `grouping=day|week|month|year` pour les évolutions.

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/api/analytics/evolution` | Ventes groupées (nb ventes, quantités, CA) sur une période, séries complétées à 0 |
| GET | `/api/analytics/comparison` | Récapitulatif de la période vs la précédente + variations en % |
| GET | `/api/analytics/category-evolution` | Évolution du CA par catégorie (top 6) |
| GET | `/api/analytics/comparison-by-period` | Comparaison point à point (mois ou jour) période courante vs précédente alignée |
| GET | `/api/analytics/top-products` | Top produits par quantité vendue |
| GET | `/api/analytics/top-revenue` | Top produits par chiffre d'affaires |
| GET | `/api/analytics/sales-by-category` | CA et quantités par catégorie |
| GET | `/api/analytics/stock` | Niveaux de stock par produit (plus bas d'abord) |
| GET | `/api/analytics/suppliers` | Fournisseurs les plus sollicités (nb commandes, quantité totale) |
| GET | `/api/analytics/orders` | Répartition des commandes par statut |

### 7.5 API Notifications (JSON)

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/api/notifications` | Synchronise la table avec les données réelles puis renvoie la liste (max 50) et le nombre de non lues |
| POST | `/api/notifications/read-all` | Marque toutes les notifications comme lues (renvoie `unread: 0`) |
| POST | `/api/notifications/read` | Marque une notification comme lue — corps JSON `{"id": <id>}` (400 si champ manquant) ; renvoie le nombre de non lues restant |
| GET | `/api/vente/<sale_id>` | Détails d'une vente (produit, quantité, montant, date) — 404 si introuvable ; utilisé par le bandeau Analytics lors d'une redirection de notification |

### 7.6 API Historique (JSON + téléchargements)

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/api/history` | Historique des conversations : recherche (`search`) sur la question ou la réponse, pagination (`page`, `per_page`) ; chaque item contient `question`, `reponse`, `resultat` (`{colonnes, lignes}`), date/heure et statut — jamais le SQL |
| GET | `/api/history/<id>` | Une seule conversation par son id — 404 si introuvable |
| DELETE | `/api/history/<id>` | Supprime une seule ligne — 404 si introuvable |
| GET | `/api/history/<id>/export/csv` | Télécharge le **tableau de résultats** de la requête en CSV (BOM UTF-8, séparateur `;`) — jamais le SQL. Nom de fichier généré depuis la question + date |
| GET | `/api/history/<id>/export/pdf` | Télécharge un PDF avec la question, la date/heure et le **tableau de résultats** — jamais le SQL. Nom de fichier généré depuis la question + date |

### 7.7 API Assistant IA

| Méthode | Route | Rôle |
|---|---|---|
| POST | `/chat` | Reçoit `{"question": "..."}` (400 si vide), exécute le pipeline NL → SQL → réponse naturelle, **enregistre automatiquement la requête dans l'historique** (question, SQL, résultat affiché, statut) et renvoie `{question, answer, results, sql}` ou `{error}` |

### 7.8 API FastAPI alternative (`app/main.py`)

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/` | Health check (`{"status": "ok", ...}`) |
| POST | `/chat` | Même logique que Flask (`ask()`), avec CORS ouvert |

---

## 8. Difficultés rencontrées

| # | Difficulté | Détail | Solution apportée |
|---|---|---|---|
| 1 | **Erreurs de droits PostgreSQL sur `notifications`** | La table `notifications` a été créée *après* le rôle applicatif `chatbot_readonly`, qui n'y avait donc aucun droit → l'API renvoyait 500 « droit refusé pour la table notifications ». | Script `setup_notifications.sql` : `GRANT SELECT, INSERT, UPDATE, DELETE` sur la table + `USAGE, SELECT` sur la séquence d'id. |
| 2 | **Protection contre le SQL malveillant ou erroné** | Le LLM peut générer du SQL incorrect ou dangereux ; le rôle de l'API doit rester en lecture seule. | Triple défense : validation « SELECT uniquement » + blocage des mots-clés de modification dans `execute_select()`, session psycopg2 en `readonly=True`, rôle DB dédié sans droits d'écriture. |
| 3 | **Pages HTML vides / assets périmés dans le cache navigateur** | Le cache heuristique du navigateur servait d'anciennes versions des fichiers statiques, donnant des pages `/chatbot` vides. | En-têtes `Cache-Control: no-store` sur toutes les pages HTML (`@app.after_request`) + `SEND_FILE_MAX_AGE_DEFAULT = 0` pour forcer la revalidation des assets. |
| 4 | **Fermetures de code markdown dans le SQL généré** | Le modèle ajoutait parfois des balises ```` ```sql ```` autour de la requête, ce qui cassait l'exécution. | Nettoyage systématique du SQL après génération (`replace("```sql", "").replace("```", "")`) et consigne stricte dans le prompt. |
| 5 | **Requêtes SQL non conformes au schéma** | Le modèle pouvait inventer des colonnes ou utiliser des égalités strictes sur les noms de produits. | Prompt système contenant le schéma complet + règles métier explicites (rupture = stock ≤ seuil, recherche `ILIKE '%...%'`, CA = `SUM(qté × prix)`, dates via `date_trunc`) et consigne d'utiliser uniquement les noms exacts. |
| 6 | **Formats de dates hétérogènes dans le frontend** | Flask sérialise les dates en RFC 822 (« Tue, 28 Jul 2026 … ») alors que FastAPI renvoie de l'ISO 8601 (« 2026-07-28 »). | Fonction `formatDate()` en JavaScript qui détecte les deux formats et affiche toujours le format français `JJ/MM/AAAA`. |
| 7 | **Sérialisation JSON des types PostgreSQL** | `Decimal`, `date` et `datetime` ne sont pas sérialisables en JSON natif. | Sérialiseur `_json_default()` (Decimal → float, dates → ISO) passé à `json.dumps` lors de l'envoi des résultats au LLM. |
| 8 | **Synchronisation des notifications sans contrainte UNIQUE** | `ON CONFLICT` n'est pas utilisable car il n'existe pas de contrainte `UNIQUE (type, source_id)` sur la table. | Synchronisation manuelle ligne par ligne : insertion si absente, `UPDATE` si le contenu change, suppression si la source n'existe plus. |
| 9 | **Mois sans vente absents des graphiques** | `GROUP BY` omet les mois sans activité, faussant l'axe du graphique. | Complétion côté Python : construction des 12 derniers mois avec valeurs à 0 ; idem pour les séries Analytics (`_build_series` + fonctions `bucket_key`/`advance_period`). |
| 10 | **Marquage « lu » perdu lors de la navigation** | Le clic sur une notification déclenche une redirection immédiate : le `fetch()` POST pouvait être interrompu avant la fin. | Utilisation de `navigator.sendBeacon()` (avec repli `fetch(..., keepalive: true)`) pour que le marquage survive à la navigation. |
| 11 | **Limite de tokens du modèle sur les gros résultats** | Envoyer toutes les lignes au LLM pour la réponse naturelle dépasse la limite de tokens. | Envoi d'un échantillon limité aux 20 premières lignes ; affichage du tableau complet dans l'interface. |
| 12 | **Affichage du SQL brut dans l'interface** | Le SQL généré n'a pas de sens pour le pharmacien. | Le champ `sql` reste dans la réponse JSON (débogage serveur) mais **n'est plus rendu** dans le chat. |
| 13 | **Injection XSS via les données serveur** | Les données renvoyées par l'API pouvaient contenir du HTML interprété par l'interface. | Échappement HTML systématique (`escapeHtml()`) de toutes les valeurs injectées dans le DOM (tableaux, listes, notifications, messages). |
| 14 | **Tri non autorisé dans les requêtes dynamiques** | Un tri passé par l'URL devait être intégré en SQL ; une valeur inattendue pouvait casser la requête. | Whitelist des tris (`ALERT_SORTS`, `EXPIRING_SORTS`) et des statuts (`ORDER_STATUTS`) côté serveur : toute valeur inconnue retombe sur le tri par défaut. |
| 15 | **Temps réel des notifications faussé** | La réinsertion régulière des notifications aurait rajeuni `created_at` et brouillé l'ordre/les temps relatifs. | La date de création existante est conservée lors des mises à jour ; seuls le titre et la description sont rafraîchis. |
| 16 | **Historique pensé comme archive SQL au lieu d'archive de conversations** | La page `/history` affichait un tableau avec une modal « Requête SQL générée » — inutile pour le pharmacien, et le texte de la réponse n'était pas sauvegardé. | Ajout de la colonne `reponse_nl` (migration `ALTER TABLE` + `setup_historique.sql`) ; la page affiche désormais chaque échange en bulles (question / réponse / tableau) avec le même rendu que le chat ; le SQL reste stocké en base mais n'est plus jamais renvoyé à l'interface. |
| 17 | **Messages invalides ou hors sujet envoyés au LLM** | « cc », « salut », « ok », « ??? », « 123 » ou des questions de culture générale consommaient des appels Groq et pouvaient polluer l'historique (statut `rejetee`). | Validation en amont dans `llm.py` : `_est_message_valide()` rejette localement salutations, bavardage, ponctuation et chiffres (message d'information, zéro appel LLM) ; le prompt demande `HORS_DOMAINE` pour les questions hors pharmacie ; `_analyser_sql()` classe la réponse du modèle et `ask()` renvoie un message d'erreur adapté — dans tous ces cas **aucun SQL exécuté ni historique créé**. |
| 18 | **Thème sombre imposé à toute l'application** | Le thème était codé en dur (sombre) dans `dashboard.css` et les pages étaient figées en mode sombre. | **Theme Manager centralisé** (`theme.js` + `theme.css`) : 2 modes 🌙 / ☀️, choix persisté en `localStorage`, appliqué instantanément via `data-theme` sur `<html>` (aucun rechargement, pas de flash : `theme.js` est chargé dans le `<head>`), sélecteur injecté automatiquement dans la topbar de toutes les pages (y compris les futures), palette de variables CSS surchargée pour le mode clair, graphiques Chart.js recolorés via un plugin global et l'événement `themechange`. |
| 19 | **Bouton « Actualiser » devenu inutile** | Présent sur 6 pages, il forçait un rechargement manuel des données. | Supprimé de toutes les pages (Dashboard, Analytics, Alertes, Péremption, Commandes, Historique), avec le code JS et le CSS associés. |
| 20 | **Application sans aucune authentification** | N'importe qui pouvait accéder aux données (ventes, stock, historique) et appeler l'assistant IA. | Authentification unique (pharmacien) : page `/login` premium, identifiants vérifiés en base (`bcrypt`, `authentifier_utilisateur`), session Flask (`SECRET_KEY` dans `.env`, cookie `HttpOnly` + `SameSite=Lax` + 30 jours), garde `before_request` protégeant toutes les pages et toutes les API, bouton Déconnexion branché sur les 7 pages. |
| 21 | **Deux identités visuelles : connexion d'un côté, application de l'autre** | La page de connexion utilisait un verre riche (flou 22 px, dégradé, liseré lumineux, halos animés, particules) alors que l'application restait en glassmorphism léger ; en plus, la connexion chargeait `theme.css` sans `dashboard.css` alors que `login.css` utilisait des variables de `dashboard.css` (risque de fond non stylé). | **Design tokens unifiés, source unique dans `theme.css`** (sombre + clair) : verre (`--surface-glass`, `--glass-blur`, `--card-highlight`), ombres profondes (`0 40px 90px`), champs (`--input-bg`, `--input-ring`) appliqués à **toutes** les pages (cartes KPI, panneaux, mini-cartes, sidebar, topbar, champs de recherche, zone de chat, cartes d'historique, modales) ; `dashboard.css` ne définit plus de palette ; carte de connexion compactée (460 px, logo 60 px, champs/bouton réduits) sans toucher aux animations. |
| 22 | **Arrière-plan trop chargé : cercles lumineux visibles derrière les cartes** | Les halos colorés (blobs 420-640 px animés) dépassaient derrière le verre des cartes et attiraient l'œil ; les cartes KPI avaient aussi leur propre halo interne. | **Fond sobre et premium** (style Linear / GitHub / Vercel / Notion) : suppression des tokens `--glow-*`, du fond `body` multi-dégradés, du `.login-backdrop` / `.bg-glow` et des animations `glow-drift-*` de la page de connexion, et du halo `.kpi-card::before` ; seule la grille fine masquée est conservée. |
| 23 | **Grand bloc d'erreur rouge permanent sur la page de connexion** | L'ancien `.login-alert` utilisait `display:flex` en CSS, ce qui écrasait l'attribut `hidden` : un bloc vide (bordures + fond) restait affiché en permanence, sans aucune erreur. | **Message d'erreur compact et animé** sous le champ Mot de passe : `display:none` par défaut + garde `[hidden]{display:none !important}` (aucun espace réservé), entrée/sortie animées (`error-in` / `error-out`), champ mot de passe surligné (`.has-error`), disparition automatique après 5 s ou dès la reprise de la saisie — style GitHub / Stripe / Notion / Vercel. |
| 24 | **Particules lumineuses et halos résiduels encore présents** | Les 8 particules flottantes colorées (points lumineux animés bleu/violet/vert/orange montant dans l'écran) restaient sur toutes les pages (injection `theme.js` + page de connexion), ainsi que des ombres colorées derrière les composants (logo, icônes KPI, avatars, bouton d'envoi, puces actives...) et l'anneau pulsant du logo. | **Passage final sans aucun élément lumineux décoratif** : suppression du conteneur `.particles` et de l'injection JS, des animations `particle-rise` et `ring-pulse`, du reflet du bouton (`.login-submit::before`) et de tous les `box-shadow` colorés en ombre portée (bleu/violet/vert/orange) — seuls restent : fond uni `--bg`, grille fine masquée, ombres sombres neutres, liserés `inset`, anneaux de focus/erreur fonctionnels et teintes des badges/icônes. |
| 25 | **Sidebar figée : transition brute, bouton menu inactif hors Dashboard, profil codé en dur** | La sidebar se déplaçait d'un bloc sans fluidité, le contenu principal « sautait », le bouton menu n'existait que sur mobile (et n'était câblé que dans `dashboard.js` : inopérant sur Analytics, Alertes, Péremption, Commandes, Historique, Prédictions), et la carte profil affichait « Pharmacien / Administrateur » en dur. | **Sidebar premium** (style Linear / Discord / Notion) : repli en **rail d'icônes** sur desktop (272 → 76 px) avec `width` + `margin-left` animés (0,3 s, easing `cubic-bezier(0.22,1,0.36,1)`), libellés en **fade + slide** (stagger à l'ouverture, cascade inversée à la fermeture), entrée en cascade du tiroir mobile, contrôleur **centralisé dans `theme.js`** (`initSidebar` — répare le bouton menu sur toutes les pages), fermeture du tiroir à la navigation SPA conservée ; **profil réel** : `context_processor` exposant `user` (nom + email) à tous les gabarits, initiale dans l'avatar, nom + email dans la carte, « Bienvenue, {nom} » sur le dashboard ; `prefers-reduced-motion` respecté. |
| 26 | **Carte « Période analysée » inutile sur Analytics** | La carte dupliquait l'information déjà portée par les filtres de période (Aujourd'hui / Cette semaine / Ce mois / Cette année) et surchargeait la grille des mini-KPI. | Carte `.mini-card.compare-range` supprimée entièrement (HTML, CSS `.range-text`, JS `kRange` + ligne de rendu) ; la grille `repeat(auto-fit, minmax(180px, 1fr))` se réorganise seule (3 cartes : Nb de ventes, Quantité vendue, Chiffre d'affaires), aucun espace vide, responsive conservé ; « Bienvenue » sans texte fixe : fallback « Pharmacien » retiré du `context_processor`, conditionnel `{% if user.nom %}` dans le gabarit. |
| 27 | **Animation de sidebar pas assez fluide (sensation non premium)** | La fermeture « sautait » : les icônes dérivaient (le bloc replié recentrait le contenu des liens via `justify-content: center` + `gap: 0` pendant que la largeur rétrécissait), les textes disparaissaient brusquement avec un simple ease-out, et le contenu principal pouvait accuser des micro-décalages. | **Sidebar v2** : ease-in-out `cubic-bezier(0.65, 0, 0.35, 1)` 0,38 s sur `width` (sidebar) et `margin-left` (contenu) en **synchronisation stricte** ; textes en fade + slide horizontal séquencé (fermeture 0,14 s cascade inversée / ouverture 0,28 s stagger 0,05→0,33 s) avec `white-space: nowrap` ; **icônes ancrées à gauche, jamais recentrées** (rail = rétrécissement + masquage `overflow: hidden`) ; logo déplacé de 6 px et avatar réduit en transform/width animées ; `translateZ(0)` + `contain: layout paint` → couches GPU, 60 FPS ; `prefers-reduced-motion` étendu aux nouveaux éléments. |
| 28 | **Export PDF fonctionnel mais sans finition (haut de page banal, tableau brut)** | L'ancien PDF affichait « Assistant IA Pharmacie - Resultat de la question » en en-tête, des sections sans hiérarchie et un tableau sans en-tête coloré ni pagination fiable ; la pagination multi-pages était même cassée (45 lignes → 109 pages quasi vides). | **Rapport d'analyse premium** (fpdf2) : grand titre « Rapport d'analyse » + barre d'accent, bande de métadonnées (IDENTIFIANT / UTILISATEUR / DATE / HEURE), QUESTION dans un encadré avec liseré d'accent, « Résumé automatique » adapté au résultat (réponse LLM ou synthèse ligne(s)/colonne(s)), **Résultats adaptatifs** (tableau pro — en-tête `#232F4E`, lignes alternées, bordures fines, colonnes dimensionnées au contenu, nombres alignés à droite ; carte KPI pour une valeur unique ; message clair si aucun résultat), « Conclusion / Recommandation » générée automatiquement et uniquement si pertinente (stock ≤ 10, péremption ≤ 90 j, valeur ≤ 0) ; **pied discret** : « Document généré automatiquement — date à heure » + « Page X / Y » (`alias_nb_pages`) ; police Segoe UI (repli DejaVu/Liberation puis latin-1), accents vérifiés par extraction (pypdf). **Bug de pagination corrigé** : le saut de page testait `pdf.get_y()` (curseur figé par `new_y="TOP"`) au lieu de la position `y` locale de la ligne → désormais `y + h > page_break_trigger` avec en-tête redessiné sur chaque page. |
| 29 | **PDF « Rapport d'analyse » trop riche : le pharmacien veut une copie fidèle du chat** | Le rapport ajoutait titre, identifiant, utilisateur, question, résumé et recommandation — des informations redondantes par rapport à l'historique, alors que le besoin est un document épuré reprenant exactement ce que le chatbot a affiché. | **PDF épuré** : plus aucun titre / identifiant / utilisateur / question / résumé / conclusion / recommandation (helpers `_pdf_recommandation`, `_pdf_carte_kpi`, `_pdf_titre_section`, `_pdf_espace`, KPI, meta, constantes associées supprimées du code). Contenu unique : **la réponse de l'assistant** (même texte que la bulle du chat) puis **le tableau de résultats exactement comme dans le chatbot** — valeurs brutes (dates déjà en JJ/MM/AAAA, nombres non reformatés, cellules NULL vides), rendu uniquement si ≥ 2 colonnes et ≥ 1 ligne (même règle que `chat.js`). Date et heure de génération conservées en pied de page discret (« Document généré automatiquement — date à heure » + « Page X / Y »). Tests : sections supprimées absentes du PDF extrait, réponse + tableau vérifiés, pagination 45 lignes → 2 pages, route HTTP 200. |
| 30 | **Sidebar : effet de « flow »/flash à l'ouverture, état non mémorisé, logo et profil perfectibles** | Les textes de la sidebar apparaissaient en fade + slide séquencé (stagger à l'ouverture, cascade inversée à la fermeture) et le tiroir mobile animait chaque élément en cascade — effet perçu comme un « flash » ; l'état replié n'était pas conservé d'une page à l'autre ; le bloc logo (42 px, transition transform) et la carte profil (avatar animé 40→32 px) manquaient de finition. | **Sidebar v3** : (1) **animation unique et discrète** — seul `width` (sidebar) et `margin-left` (contenu) sont animés (0,38 s ease-in-out) ; tous les fades/slides/staggers supprimés (desktop + tiroir mobile + `@keyframes side-item-in`), les libellés sont simplement masqués par `overflow: hidden` (`white-space: nowrap`) — aucun flash, aucun artefact ; (2) **état mémorisé dans `localStorage`** (clé `ia-pharmacie-sidebar`, posée sur `<html>` dans le `<head>` avant le premier rendu → la page s'affiche déjà repliée, aucun flash au chargement ; restaurée à chaque navigation et au retour desktop ⇄ mobile) ; (3) **logo raffiné** : tuile 40 px centrée, ombre neutre + liseré `inset`, typographie resserrée — aucune transition sur le contenu ; (4) **carte profil moderne** : verre discret, alignements précis, avatar cerclé avec ombre, nom/email en `ellipsis`, bouton déconnexion transparent (rouge au survol), **aucune réduction animée** en rail (tout est masqué par le rail : l'avatar garde exactement sa position, icônes stables vérifiées en navigateur réel : x = 30 px replié et déplié). Validation E2E (CDP + Edge réel) : repli 272→76 px, état conservé sur SPA et entre pages, réouverture fonctionnelle. |

---

## 9. État d'avancement

### Légende

- ✅ Terminé
- 🟡 En cours / partiel
- ⬜ Restant (non commencé)

### Checklist fonctionnelle

| Fonctionnalité | Statut | Remarques |
|---|---|---|
| Dashboard — cartes KPI (produits, alertes, CA, péremption) | ✅ Terminé | Données réelles PostgreSQL, chargement parallèle |
| Dashboard — graphiques (CA 12 mois, catégories) | ✅ Terminé | Chart.js, mois manquants complétés à 0 |
| Dashboard — listes (alertes, péremption, commandes) + mini-stats | ✅ Terminé | Badges de gravité colorés |
| Assistant IA — génération SQL (NL → SQL) | ✅ Terminé | Groq / Llama 3.3 70B, température 0 |
| Assistant IA — réponse naturelle en français | ✅ Terminé | Prix DH, dates françaises, liste des résultats |
| Assistant IA — affichage des résultats en tableau | ✅ Terminé | Tableau HTML dynamique |
| Assistant IA — chat conversationnel (bulles, typing, suggestions) | ✅ Terminé | Entrée = envoi, Maj+Entrée = nouvelle ligne |
| Assistant IA — sécurité (SELECT seul, lecture seule) | ✅ Terminé | Triple protection (validation, session, rôle DB) |
| Assistant IA — validation des messages avant SQL | ✅ Terminé | Messages non métier (salutations, bavardage, ponctuation, chiffres) : message d'information sans appel LLM ni historique ; hors domaine / SQL invalide : message d'erreur sans historique |
| Analytics — filtres de période | ✅ Terminé | Aujourd'hui / semaine / mois / année |
| Analytics — comparaison vs période précédente | ✅ Terminé | Nb ventes, quantités, CA + variations % |
| Analytics — graphiques (évolution, catégories, comparaison, rentabilité, stock, commandes) | ✅ Terminé | Regroupement jour/semaine/mois/année |
| Analytics — tableaux (top produits, fournisseurs) | ✅ Terminé | |
| Alertes de stock — liste complète (recherche, tri, pagination) | ✅ Terminé | Débounce 300 ms, whitelist de tri |
| Péremption — liste complète (recherche, tri, horizon 90 j) | ✅ Terminé | Badges de jours restants |
| Commandes — liste complète (recherche, filtre statut, pagination) | ✅ Terminé | Statuts : en attente / livrée / annulée |
| Notifications dynamiques (stock, péremption, ventes, commandes) | ✅ Terminé | Synchronisées avec la base, badge, temps relatif |
| Notifications — marquage lu / tout lu | ✅ Terminé | `sendBeacon` pour survie à la navigation |
| Notifications — redirection ciblée + surlignage | ✅ Terminé | `?t=…&id=…` vers alertes / expiration / commandes / analytics |
| Gestion du thème — sélecteur global (sombre / clair) | ✅ Terminé | Theme Manager centralisé (`theme.js` + `theme.css`), persistance `localStorage`, application instantanée sans rechargement, sélecteur injecté dans la topbar de toutes les pages, graphiques Chart.js recolorés automatiquement |
| Navigation — layout commun (sidebar, topbar, breadcrumb) | ✅ Terminé | |
| Navigation — SPA Dashboard ⇄ Chat | ✅ Terminé | Sans rechargement, titre d'onglet mis à jour |
| Navigation — responsive mobile | ✅ Terminé | Sidebar tiroir + overlay |
| Gestion des erreurs API + client | ✅ Terminé | Toasts, états vides, codes HTTP propres |
| Anti-cache des pages et assets | ✅ Terminé | `no-store` + revalidation |
| Protection XSS (échappement HTML) | ✅ Terminé | Toutes les valeurs injectées |
| Données de test (produits + ventes févr.–juil. 2026) | ✅ Terminé | `insert_test_data.py` |
| Données de démonstration (fournisseurs, produits, ventes, commandes, prédictions, notifications, historique) | ✅ Terminé | `insert_donnees_demo.sql` — uniquement des `INSERT`, clés étrangères par sous-requêtes |
| **Historique des conversations IA** | ✅ Terminé | Sauvegarde automatique (question, **réponse générée**, **résultat affiché**, statut) ; page /history en archive de conversations avec le même rendu que le chat, recherche, pagination, suppression unitaire, exports CSV/PDF — aucun affichage SQL |
| **Prédictions (table `predictions`)** | 🟡 En cours | Table dans le schéma ; **page /predictions vide, aucun calcul** |
| **Authentification / sessions utilisateur** | ✅ Terminé | Page `/login` premium (glassmorphism, animations), email + mot de passe vérifiés en base (`bcrypt`), session Flask sécurisée (`HttpOnly`, `SameSite=Lax`, 30 jours), garde `before_request` sur toutes les pages et API, bouton Déconnexion fonctionnel sur toutes les pages ; utilisateur démo `pharmacien@pharmacie.ma` / `Pharma123!` (`insert_utilisateur_demo.sql`) |
| **Refonte visuelle unifiée (design tokens)** | ✅ Terminé | Identité de la page de connexion appliquée à toute l'application : tokens centralisés dans `theme.css` (source unique), verre riche (`blur 22px` + liseré lumineux) sur toutes les cartes, champs et boutons alignés ; carte de connexion compacte (460 px, logo 60 px) sans perte d'animations |
| **Arrière-plan sobre (retrait des halos lumineux)** | ✅ Terminé | Cercles lumineux colorés supprimés (page + application + cartes KPI) : fond uni `--bg` + grille fine masquée — style Linear / GitHub / Vercel / Notion |
| **Zéro particule / halo / cercle lumineux restant** | ✅ Terminé | Vérification exhaustive (HTML, CSS, JS, pseudo-éléments, box-shadow, radial-gradient, injections DOM) : particules supprimées (login + pages app + theme.js), anneau pulsant et reflet du bouton retirés, toutes les ombres colorées neutralisées — seuls subsistent grille fine, ombres neutres et anneaux de focus fonctionnels |
| **Message d'erreur de connexion compact et animé** | ✅ Terminé | Plus d'espace réservé sans erreur (fix du bug `hidden` écrasé) ; petit message élégant sous le champ Mot de passe avec entrée/sortie animées, surlignage du champ et disparition automatique (5 s ou à la saisie) |
| **Sidebar premium (rail d'icônes + animations fluides)** | ✅ Terminé | Repli en rail 76 px sur desktop avec transitions `width`/`margin-left` (0,3 s, easing premium), libellés en fade+slide avec stagger, entrée en cascade du tiroir mobile, contrôleur centralisé dans `theme.js` (bouton menu réparé sur toutes les pages), `prefers-reduced-motion` respecté |
| **Nom de l'utilisateur affiché partout** | ✅ Terminé | `context_processor` (`user` : nom + email) injecté dans les 8 gabarits ; carte profil de la sidebar (initiale + nom + email) et « Bienvenue, {nom} » sur le dashboard — aucun mot fixe « Pharmacien » ne subsiste (fallback supprimé du backend, conditionnel `{% if user.nom %}` dans le gabarit) |
| **Carte « Période analysée » supprimée (Analytics)** | ✅ Terminé | Carte `.mini-card.compare-range` retirée (HTML + CSS `.range-text` + JS `kRange`) ; la grille KPI s'auto-réorganise (`repeat(auto-fit, minmax(180px, 1fr))`) avec les 3 cartes utiles (Nb de ventes, Quantité vendue, Chiffre d'affaires) — période déjà visible via les filtres (Aujourd'hui / Cette semaine / Ce mois / Cette année) ; responsive conservé |
| **Sidebar v2 : fluidité premium (60 FPS)** | ✅ Terminé | Refonte de l'animation d'ouverture/fermeture : **ease-in-out** `cubic-bezier(0.65, 0, 0.35, 1)` sur 0,38 s (identique sidebar `width` ↔ contenu `margin-left` → synchronisation parfaite, aucun saut) ; textes en **fade + slide horizontal** (fermeture 0,14 s en cascade inversée, ouverture 0,28 s en stagger) + `white-space: nowrap` (aucun retour à la ligne pendant le repli) ; **icônes parfaitement stables** (suppression du recentrage `justify-content: center` / `gap: 0` qui faisait dériver les icônes : le rail se forme par rétrécissement + `overflow: hidden`) ; logo glissé de 6 px en transform GPU ; avatar réduit 40→32 px en douceur ; `transform: translateZ(0)` + `contain: layout paint` sur la sidebar (couches GPU, 60 FPS) ; `prefers-reduced-motion` étendu |
| **Sidebar v3 : sans flash, état mémorisé, logo + profil redessinés** | ✅ Terminé | (1) **Tous les effets « flow » supprimés** : fade+slide des textes, staggers (ouverture/fermeture), `@keyframes side-item-in` (tiroir mobile), déplacement du logo et réduction animée de l'avatar — reste la seule transition `width` 0,38 s ease-in-out (labels masqués par `overflow: hidden`, `white-space: nowrap`) → ouverture/fermeture nette, aucun flash, aucun artefact ; (2) **état mémorisé dans `localStorage`** (clé `ia-pharmacie-sidebar`) : classe `sidebar-collapsed` posée sur `<html>` dans le `<head>` avant le premier rendu (aucun flash au chargement), restaurée à chaque navigation, jamais repliée en mobile, restaurée au retour desktop (matchMedia) ; (3) **bloc logo raffiné** (tuile 40 px centrée, ombre douce + liseré, typographie resserrée) ; (4) **carte profil moderne** (verre, avatar cerclé, ellipsis nom/email, bouton déconnexion discret, **aucune animation du contenu**) ; validé en navigateur réel (CDP Edge) : repli 272→76 px, état conservé SPA + entre pages, icônes stables x = 30 px |
| Export CSV (historique) | ✅ Terminé | Par ligne : exporte le tableau de résultats (jamais le SQL) |
| Export PDF (historique) | ✅ Terminé | Par ligne : **PDF épuré — copie fidèle du chatbot** : plus de titre/métadonnées/question/résumé/recommandation ; uniquement la **réponse de l'assistant** puis le **tableau de résultats exactement comme dans le chat** (valeurs brutes, rendu si ≥ 2 colonnes, même règle que `chat.js`) ; date/heure en pied discret + « Page X / Y » ; **pagination corrigée** (45 lignes → 2 pages au lieu de 109) ; accents validés par extraction pypdf |
| Exports CSV/PDF autres pages (dashboard, analytics…) | ⬜ Restant | Non commencé |
| Initialisation du dépôt Git | ⬜ Restant | Dossier non versionné |
| Nettoyage `requirements.txt` | ✅ Terminé | `flask`, `groq`, `fpdf2` ajoutés ; `anthropic`/`pandas` inutilisés retirés |
| Tests automatisés | 🟡 En cours | Régression : `test_theme_manager.js` (Node, 40 vérifications — dont persistance sidebar), `test_auth.py` (125 — dont exports PDF vérifiés par extraction pypdf), `test_login_page.py` (75) — dans `%TEMP%\opencode\` ; à déplacer dans le dépôt Git |
| Déploiement / configuration de production | ⬜ Restant | Non commencé (CORS FastAPI volontairement ouvert pour les tests) |

---

## 10. Prochaines étapes

1. **Module Prédictions** — exploitation de la table `predictions` :
   - calcul de prévisions de ventes / besoins de réapprovisionnement par produit
     (par ex. moyennes glissantes sur l'historique des ventes) ;
   - développement de la page `/predictions` (actuellement vide) et de l'API associée ;
   - affichage des prévisions par produit, catégorie et période cible.
2. **Exports sur les autres pages** :
   - **Export CSV / PDF** des tableaux (dashboard, analytics, alertes, péremption,
     commandes) sur le même modèle que l'historique.
3. **Sécurisation et hygiène du projet** :
   - initialiser le dépôt **Git** et ajouter un `.gitignore` (`.env`, `venv/`) ;
   - durcir le CORS FastAPI (actuellement `allow_origins=["*"]`) ;
   - retirer les fichiers hérités non référencés (`script.js`, `style.css`).
4. **Tests** :
   - tests unitaires des fonctions d'accès aux données (`database.py`) ;
   - tests d'intégration des endpoints Flask (dont `/api/history` et les exports) ;
   - validation des cas limites du générateur SQL (mots-clés interdits, questions
     ambiguës, résultats vides) ;
   - intégrer les scripts de régression existants (`test_theme_manager.js`,
     `test_auth.py`, `test_login_page.py`) au dépôt Git.
5. **Finitions** :
   - derniers ajustements d'interface (états vides, accessibilité, retours
     utilisateur — notamment le rendu visuel final de la refonte) ;
   - documentation finale et relecture du rapport de stage.

---

*Document généré à partir de l'état réel du code (journal technique d'avancement).*
