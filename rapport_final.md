# Assistant IA Pharmacie — Conception et réalisation d'une application web de gestion pharmaceutique augmentée par l'intelligence artificielle

---

<div align="center">

**[FIGURE À INSÉRER : logo de l'établissement ou du projet]**

*Information non identifiée dans le projet.*

<br>

**Rapport de Projet de Fin d'Études**

<br>

## Assistant IA Pharmacie
### Conception et réalisation d'une application web de gestion pharmaceutique augmentée par l'intelligence artificielle

<br>

**Réalisé par :**
*Information non identifiée dans le projet.*

**Encadré par :**
*Information non identifiée dans le projet.*

<br>

**Filière / Formation :**
*Information non identifiée dans le projet.*

**Établissement :**
*Information non identifiée dans le projet.*

<br>

**Année universitaire :** *Information non identifiée dans le projet.*

</div>

---

## Dédicaces

> *Information non identifiée dans le projet.* La section de dédicaces relève de la sphère personnelle de l'auteur et n'est pas documentée dans les sources analysées. Elle pourra être complétée directement dans ce fichier.

---

## Remerciements

Nous tenons à exprimer notre gratitude à toutes les personnes qui ont contribué, de près ou de loin, à la réussite de ce projet de fin d'études.

Nos remerciements s'adressent particulièrement à notre encadrant pour son accompagnement, ses remarques constructives et la liberté qu'il nous a accordée dans l'exploration des technologies d'intelligence artificielle appliquées à la gestion d'entreprise.

Nous remercions également le corps enseignant de notre établissement pour la formation théorique et pratique qui a rendu ce travail possible.

Enfin, nous remercions les communautés open source et les éditeurs des technologies utilisées dans ce projet — Python, Flask, PostgreSQL, Prophet, Bootstrap, Chart.js et l'écosystème Groq — dont la documentation de référence a été une ressource précieuse tout au long du développement.

---

## Résumé

La gestion quotidienne d'une officine pharmaceutique repose sur un volume important de données opérationnelles : stocks, ventes, commandes fournisseurs, péremptions. Les outils de gestion classiques exigent généralement des compétences techniques (SQL, tableurs avancés) pour exploiter ces données, et n'offrent que rarement des capacités d'anticipation.

Ce projet propose **Assistant IA Pharmacie**, une application web complète qui répond à cette problématique selon trois axes complémentaires :

1. **Une supervision opérationnelle centralisée** : tableau de bord d'indicateurs clés (chiffre d'affaires, ventes, alertes de stock, commandes en cours), analytique multidimensionnelle interactive (tendances, répartition par catégorie et par fournisseur, top produits), suivi des commandes, alertes de stock, produits proches de la péremption, centre de notifications et historique des requêtes exportable en CSV et PDF.

2. **Un assistant conversationnel intelligent** : l'utilisateur formule ses questions en langage naturel (« Quel est le stock de Doliprane ? », « Quels sont les produits en rupture ? ») ; un grand modèle de langage (*LLM*) hébergé par l'API Groq (`openai/gpt-oss-120b`) traduit la question en requête SQL, laquelle est exécutée sur une base PostgreSQL au travers d'un dispositif de sécurité en profondeur garantissant une lecture strictement seule, puis la réponse est reformulée en français naturel.

3. **Un sous-système prédictif fondé sur l'apprentissage automatique** : prévision mensuelle des ventes globales par le modèle Prophet, prévisions individuelles par produit sur des horizons de 2, 3, 6 et 12 mois servies par un service parallélisé avec cache, analyse de saisonnalité, identification des risques de rupture de stock et estimation hebdomadaire de la demande.

L'application repose sur une architecture web trois tiers : interface responsive (Bootstrap 5, Chart.js, JavaScript natif avec thème clair/sombre persistant), backend Python Flask organisé en couches, base de données PostgreSQL relationnelle contenant plusieurs dizaines de milliers de lignes de ventes de démonstration.

Le système a fait l'objet d'une validation systématique : plus de 450 vérifications automatisées couvrant le chatbot, l'authentification et les interfaces se soldent par zéro échec ; l'analyse instrumentée des performances a conduit à l'introduction d'un pool de connexions PostgreSQL en lecture seule qui a réduit de 25 % le temps cumulé de traitement d'un lot de cinq questions types, le goulot d'étranglement résiduel étant constitué par la latence externe du service d'inférence LLM.

Ce projet illustre la manière dont les technologies contemporaines de génération de langage et de séries temporelles peuvent être combinées, avec des garde-fous rigoureux, pour démocratiser l'accès à l'information décisionnelle dans le secteur de la santé.

**Mots-clés :** intelligence artificielle, assistant conversationnel, langage naturel vers SQL, pharmacie, Flask, PostgreSQL, Prophet, Groq, prévision de séries temporelles, sécurité applicative.

---

## Abstract

Day-to-day pharmacy management relies on large volumes of operational data: inventory, sales, supplier orders and product expirations. Traditional management tools usually require technical skills (SQL, advanced spreadsheets) to exploit this data and rarely offer forecasting capabilities.

This project presents **Assistant IA Pharmacie**, a complete web application addressing these issues through three complementary pillars:

1. **Centralized operational supervision**: a KPI dashboard (revenue, sales, stock alerts, ongoing orders), an interactive multidimensional analytics module (trends, category and supplier breakdowns, top products), order tracking, low-stock alerts, near-expiry monitoring, a notification center, and a query history exportable to CSV and PDF.

2. **An intelligent conversational assistant**: the user asks questions in natural language ("What is the Doliprane stock level?", "Which products are out of stock?"); a large language model hosted on the Groq API (`openai/gpt-oss-120b`) translates the question into SQL, which is executed against a PostgreSQL database through a defense-in-depth mechanism enforcing strictly read-only access; the answer is then restated in natural language.

3. **A machine-learning-based forecasting subsystem**: global monthly sales forecasting with Prophet, per-product forecasts over 2-, 3-, 6- and 12-month horizons served by a parallelized caching service, seasonality analysis, out-of-stock risk assessment and weekly demand estimation.

The application follows a three-tier web architecture: a responsive front end (Bootstrap 5, Chart.js, vanilla JavaScript with a persistent light/dark theme), a layered Python Flask backend, and a relational PostgreSQL database holding tens of thousands of demo sales rows.

The system underwent systematic validation: more than 450 automated checks covering the chatbot, authentication and user interfaces pass with zero failures; instrumented performance analysis led to the introduction of a read-only PostgreSQL connection pool that cut the cumulative processing time of a five-question benchmark by 25%, the remaining bottleneck being the external latency of the LLM inference service.

**Keywords:** artificial intelligence, conversational assistant, natural language to SQL, pharmacy, Flask, PostgreSQL, Prophet, Groq, time-series forecasting, application security.

---

## Table des matières

- [Dédicaces](#dédicaces)
- [Remerciements](#remerciements)
- [Résumé](#résumé)
- [Abstract](#abstract)
- [Liste des figures](#liste-des-figures)
- [Liste des tableaux](#liste-des-tableaux)
- [Liste des abréviations](#liste-des-abréviations)
- [Introduction générale](#introduction-générale)
- [Chapitre 1 : Présentation du projet](#chapitre-1--présentation-du-projet)
  - [1.1 Contexte général](#11-contexte-général)
  - [1.2 Problématique](#12-problématique)
  - [1.3 Objectifs du projet](#13-objectifs-du-projet)
  - [1.4 Périmètre fonctionnel](#14-périmètre-fonctionnel)
  - [1.5 Solution proposée](#15-solution-proposée)
  - [1.6 Utilisateurs cibles](#16-utilisateurs-cibles)
  - [1.7 Contraintes du projet](#17-contraintes-du-projet)
  - [1.8 Méthodologie de travail](#18-méthodologie-de-travail)
  - [1.9 Organisation du rapport](#19-organisation-du-rapport)
  - [1.10 Conclusion](#110-conclusion)
- [Chapitre 2 : Analyse et conception](#chapitre-2--analyse-et-conception)
  - [2.1 Démarche d'analyse](#21-démarche-danalyse)
  - [2.2 Identification des acteurs](#22-identification-des-acteurs)
  - [2.3 Besoins fonctionnels](#23-besoins-fonctionnels)
  - [2.4 Besoins non fonctionnels](#24-besoins-non-fonctionnels)
  - [2.5 Diagramme de cas d'utilisation global](#25-diagramme-de-cas-dutilisation-global)
  - [2.6 Architecture générale](#26-architecture-générale)
  - [2.7 Conception dynamique](#27-conception-dynamique)
  - [2.8 Conception des données](#28-conception-des-données)
  - [2.9 Choix techniques et justification](#29-choix-techniques-et-justification)
  - [2.10 Conclusion](#210-conclusion)
- [Chapitre 3 : Réalisation](#chapitre-3--réalisation)
  - [3.1 Environnement de développement](#31-environnement-de-développement)
  - [3.2 Organisation du code source](#32-organisation-du-code-source)
  - [3.3 Couche accès aux données](#33-couche-accès-aux-données-databasepy)
  - [3.4 Couche intelligence conversationnelle](#34-couche-intelligence-conversationnelle-llmpy)
  - [3.5 Module prédictif conversationnel](#35-module-prédictif-conversationnel-chatbot_predictionpy)
  - [3.6 Sous-système de prévision](#36-sous-système-de-prévision)
  - [3.7 Couche présentation web](#37-couche-présentation-web-apppy-templates-et-statiques)
  - [3.8 Difficultés rencontrées et solutions apportées](#38-difficultés-rencontrées-et-solutions-apportées)
  - [3.9 Conclusion](#39-conclusion)
- [Chapitre 4 : Tests, validation et sécurité](#chapitre-4--tests-validation-et-sécurité)
  - [4.1 Stratégie de test](#41-stratégie-de-test)
  - [4.2 Tests fonctionnels des interfaces](#42-tests-fonctionnels-des-interfaces)
  - [4.3 Validation du chatbot](#43-validation-du-chatbot)
  - [4.4 Validation du sous-système prédictif](#44-validation-du-sous-système-prédictif)
  - [4.5 Optimisation et mesure des performances](#45-optimisation-et-mesure-des-performances)
  - [4.6 Sécurité : mécanismes mis en œuvre](#46-sécurité--mécanismes-mis-en-œuvre)
  - [4.7 Limites de sécurité identifiées](#47-limites-de-sécurité-identifiées)
  - [4.8 Conclusion](#48-conclusion)
- [Chapitre 5 : Déploiement et perspectives](#chapitre-5--déploiement-et-perspectives)
  - [5.1 Installation et exécution locale](#51-installation-et-exécution-locale)
  - [5.2 Données de démonstration](#52-données-de-démonstration)
  - [5.3 Limites actuelles du système](#53-limites-actuelles-du-système)
  - [5.4 Perspectives d'évolution](#54-perspectives-dévolution)
  - [5.5 Conclusion](#55-conclusion)
- [Conclusion générale](#conclusion-générale)
- [Bibliographie et webographie](#bibliographie-et-webographie)
- [Annexes](#annexes)

---

## Liste des figures

- Figure 1 — Diagramme de cas d'utilisation global *(diagramme Mermaid, §2.5)*
- Figure 2 — Architecture générale trois tiers *(diagramme Mermaid, §2.6)*
- Figure 3 — Séquence : authentification d'un utilisateur *(diagramme Mermaid, §2.7.1)*
- Figure 4 — Séquence : cycle complet d'une question en langage naturel *(diagramme Mermaid, §2.7.2)*
- Figure 5 — Séquence : prévision de ventes d'un produit avec cache *(diagramme Mermaid, §2.7.3)*
- Figure 6 — Modèle conceptuel de données : entités et associations *(diagramme Mermaid, §2.8)*
- Figure 7 — Pipeline d'industrialisation du modèle de prévision *(diagramme Mermaid, §3.6.1)*
- Figure 8 — Comparaison des performances des configurations Prophet *(à insérer depuis `evaluate_model.py`, §3.6.1)*
- Figure 9 — Page de connexion `[FIGURE À INSÉRER : capture d'écran de login.html]`
- Figure 10 — Tableau de bord (thème clair) `[FIGURE À INSÉRER : capture d'écran de dashboard.html]`
- Figure 11 — Tableau de bord (thème sombre) `[FIGURE À INSÉRER : capture d'écran après bascule du thème]`
- Figure 12 — Analytique commerciale `[FIGURE À INSÉRER : capture d'écran de analytics.html]`
- Figure 13 — Conversation avec l'assistant `[FIGURE À INSÉRER : capture d'écran de chat.html]`
- Figure 14 — Page des prédictions `[FIGURE À INSÉRER : capture d'écran de predictions.html]`
- Figure 15 — Risques de rupture de stock `[FIGURE À INSÉRER : capture d'écran de stock_risk.html]`
- Figure 16 — Saisonnalité des produits `[FIGURE À INSÉRER : capture d'écran de saison.html]`
- Figure 17 — Alertes de stock `[FIGURE À INSÉRER : capture d'écran de alerts.html]`
- Figure 18 — Produits proches de la péremption `[FIGURE À INSÉRER : capture d'écran de expiration.html]`
- Figure 19 — Suivi des commandes `[FIGURE À INSÉRER : capture d'écran de commandes.html]`
- Figure 20 — Historique des requêtes et exports `[FIGURE À INSÉRER : capture d'écran de history.html]`

---

## Liste des tableaux

- Tableau 1 — Exigences fonctionnelles (§2.3)
- Tableau 2 — Exigences non fonctionnelles (§2.4)
- Tableau 3 — Acteurs du système (§2.2)
- Tableau 4 — Technologies backend retenues (§2.9)
- Tableau 5 — Technologies frontend retenues (§2.9)
- Tableau 6 — Environnement logiciel constaté (§3.1)
- Tableau 7 — Modules backend et responsabilités (§3.2)
- Tableau 8 — Routes HTTP de l'application (§3.7.1)
- Tableau 9 — Tables de la base de données et volumétrie relevée (§2.8)
- Tableau 10 — Difficultés majeures et solutions apportées (§3.8)
- Tableau 11 — Suites de validation et résultats (§4.1)
- Tableau 12 — Scénarios de test du chatbot (§4.3)
- Tableau 13 — Benchmark de performance avant/après optimisation (§4.5)
- Tableau 14 — Mécanismes de sécurité par couche (§4.6)
- Tableau 15 — Limites actuelles du système (§5.3)
- Tableau 16 — Perspectives court / moyen / long terme (§5.4)

---

## Liste des abréviations

| Sigle | Signification |
|---|---|
| **API** | Application Programming Interface (interface de programmation d'applications) |
| **BDD** | Base De Données |
| **CA** | Chiffre d'Affaires |
| **CDN** | Content Delivery Network (réseau de diffusion de contenu) |
| **CSV** | Comma-Separated Values (valeurs séparées par des virgules) |
| **CRUD** | Create, Read, Update, Delete (créer, lire, modifier, supprimer) |
| **FK** | Foreign Key (clé étrangère) |
| **HTTP(S)** | HyperText Transfer Protocol (Secure) |
| **IA** | Intelligence Artificielle |
| **JSON** | JavaScript Object Notation |
| **KPI** | Key Performance Indicator (indicateur clé de performance) |
| **LLM** | Large Language Model (grand modèle de langage) |
| **MAE** | Mean Absolute Error (erreur absolue moyenne) |
| **MAPE** | Mean Absolute Percentage Error (erreur absolue moyenne en pourcentage) |
| **ML** | Machine Learning (apprentissage automatique) |
| **NL** | Natural Language (langage naturel) |
| **PDF** | Portable Document Format |
| **PK** | Primary Key (clé primaire) |
| **RMSE** | Root Mean Square Error (racine de l'erreur quadratique moyenne) |
| **SQL** | Structured Query Language (langage de requête structuré) |
| **UX** | User Experience (expérience utilisateur) |
| **XSS** | Cross-Site Scripting |

---

# Introduction générale

Le secteur de la santé, et singulièrement celui des officines pharmaceutiques, manipule quotidiennement des données opérationnelles nombreuses et critiques : niveaux de stock, mouvements de ventes, commandes auprès des grossistes, dates de péremption. Or, dans de nombreuses structures, l'accès à cette information demeure indirect : il suppose soit la maîtrise d'outils techniques (requêtes SQL, exports tableurs), soit le recours à des états préfabriqués figés, qui ne répondent ni aux questions imprévues, ni à l'anticipation.

Parallèlement, deux familles de technologies ont atteint une maturité remarquable : les grands modèles de langage (*LLM*), capables de traduire une question formulée en langage naturel en une requête structurée, et les modèles statistiques de séries temporelles tels que Prophet, conçus pour produire des prévisions robustes à partir d'historiques bruités. Leur combinaison, appliquée avec méthode et sous des garde-fous de sécurité appropriés, ouvre la voie à une nouvelle génération d'outils de gestion où l'utilisateur interroge ses données comme il parlerait à un collaborateur.

C'est dans cet esprit que s'inscrit le présent projet de fin d'études : concevoir et réaliser **Assistant IA Pharmacie**, une application web de gestion pharmaceutique qui intègre, au sein d'une même plateforme, une supervision opérationnelle complète, un assistant conversationnel interrogeant la base de données en langage naturel, et un sous-système prédictif destiné à anticiper la demande et les risques de rupture.

Le présent rapport documente ce travail de bout en bout. Le premier chapitre situe le projet, expose la problématique, les objectifs et la méthodologie adoptée. Le deuxième chapitre présente l'analyse des besoins et la conception de la solution : acteurs, exigences, architecture, scénarios dynamiques et modèle de données. Le troisième chapitre décrit la réalisation effective : organisation du code, fonctionnement détaillé de chaque couche et difficultés surmontées. Le quatrième chapitre traite de la validation : stratégie de test, résultats obtenus, mesures de performance et analyse de sécurité. Enfin, le cinquième chapitre couvre le déploiement local, les limites actuelles du système et les perspectives d'évolution.

---

# Chapitre 1 : Présentation du projet

## 1.1 Contexte général

Une officine pharmaceutique gère simultanément plusieurs flux d'information :

- un **catalogue de produits** référencés auprès de fournisseurs, chacun caractérisé par son niveau de stock, son prix et sa date de péremption ;
- un **historique de ventes** quotidien, susceptible d'atteindre plusieurs dizaines de milliers de lignes sur quelques années ;
- des **commandes fournisseurs** en cours ou livrées ;
- des **événements opérationnels** (ruptures, péremptions imminentes, alertes de seuil) qui appellent une action rapide.

Les logiciels de gestion existants offrent certes des écrans de consultation, mais deux besoins restent structurellement mal couverts :

1. **L'accès libre à l'information** : répondre à une question hors catalogue d'états prédéfinis exige des compétences SQL ou un export manuel fastidieux.
2. **L'anticipation** : savoir quelles seront les demandes du mois prochain, quels produits risquent la rupture, quels produits sont saisonniers — autrement dit transformer un historique en aide à la décision — dépasse les capacités d'un simple reporting.

C'est à la croisée de ces deux besoins que les progrès récents de l'intelligence artificielle — grands modèles de langage accessibles par API et bibliothèques de prévision de séries temporelles — constituent une opportunité concrète et accessible, y compris pour un projet de fin d'études mené à l'échelle d'une petite structure.

## 1.2 Problématique

La problématique traitée peut être formulée ainsi :

> **Comment permettre à un personnel non technique d'une pharmacie d'interroger instantanément, en langue naturelle et en toute sécurité, les données de gestion de l'officine, tout en lui fournissant des capacités d'anticipation fiables sur les ventes et les stocks ?**

Cette question soulève trois défis techniques majeurs :

- **Défi d'interfaçage** : convertir une question française libre (« Quels sont les dix produits les plus vendus ? ») en une requête SQL correcte, puis reformuler les résultats bruts en réponse compréhensible.
- **Défi de sécurité** : autoriser la lecture de la base par un composant piloté par un modèle génératif, sans jamais compromettre l'intégrité des données (aucune écriture, aucune destruction, aucune fuite).
- **Défi de fiabilité prédictive** : produire des prévisions crédibles malgré un historique limité, des ruptures de série et des effets saisonniers, et savoir refuser poliment une prévision lorsqu'elle serait statistiquement infondée.

## 1.3 Objectifs du projet

### 1.3.1 Objectif général

Développer une application web autonome, sécurisée et ergonomique, baptisée **Assistant IA Pharmacie**, qui unifie la supervision quotidienne de l'officine, l'interrogation conversationnelle des données et la prévision de la demande.

### 1.3.2 Objectifs spécifiques

Les objectifs spécifiques suivants ont été définis et **intégralement réalisés** :

1. Mettre en place une base de données PostgreSQL normalisée alimentée par des jeux de données de démonstration réalistes (plusieurs dizaines de milliers de ventes) ;
2. Réaliser un espace d'authentification sécurisé (mots de passe hachés avec bcrypt, sessions signées) ;
3. Construire un tableau de bord d'indicateurs clés avec périodes paramétrables (7, 30, 90 jours) ;
4. Offrir un module analytique interactif (tendances, catégories, fournisseurs, top produits) ;
5. Implémenter un assistant conversationnel de type NL → SQL → réponse naturelle, strictement limité à la lecture ;
6. Intégrer au chatbot des capacités prédictives conversationnelles (prévisions par produit, saisonnalité, synthèses) et des réponses déterministes sur l'état actuel des ruptures ;
7. Industrialiser un modèle Prophet de prévision mensuelle des ventes globales, validé par des métriques quantitatives ;
8. Servir des prévisions individuelles par produit sur quatre horizons (2, 3, 6 et 12 mois) via un service parallélisé doté d'un cache ;
9. Fournir des pages dédiées : risques de rupture, saisonnalité, alertes de stock, péremptions, commandes ;
10. Historiser chaque question posée à l'assistant et permettre l'export de l'historique et des commandes en CSV et PDF ;
11. Munir l'application d'un centre de notifications, d'une gestion de profil avec photo et d'un thème clair/sombre persistant ;
12. Documenter le développement (journal d'avancement, registre des corrections) et valider l'ensemble par des suites de tests systématiques.

## 1.4 Périmètre fonctionnel

Le périmètre réalisé comprend : authentification et profil utilisateur ; tableau de bord ; analytique ; chatbot conversationnel ; prévisions globales et par produit ; saisonnalité ; risques de stock ; alertes ; péremption ; commandes ; historique avec exports ; notifications ; thèmes visuels.

Sortent délibérément du périmètre : la facturation et la caisse ; la vente en ligne ; la gestion des patients et des ordonnances ; l'écriture directe des données métier (stocks, ventes, produits) via le chatbot — celui-ci est strictement consultatif ; la comptabilité.

## 1.5 Solution proposée

La solution retenue est une **application web trois tiers** développée en Python :

- une **couche présentation** : pages HTML générées par Jinja2 (Flask), enrichies de JavaScript natif, de Bootstrap 5 et de graphiques Chart.js, entièrement responsives et disponibles en thème clair ou sombre ;
- une **couche applicative** : serveur Flask organisé en modules spécialisés — accès aux données sécurisé, orchestration du LLM, services de prévision — exposant des pages et des points d'API JSON ;
- une **couche données** : base relationnelle PostgreSQL (`pharmacie_db`), interrogée exclusivement en lecture par les parcours conversationnels, au travers d'un pool de connexions verrouillé en lecture seule ;
- deux **services externes** : l'API Groq pour l'inférence des modèles de langage, et la bibliothèque Prophet (exécutée localement) pour les prévisions.

L'utilisateur accède à l'application par navigateur ; après authentification, il circule entre les pages de supervision, dialogue avec l'assistant dans une messagerie dédiée et consulte les projections futures sur des pages spécialisées.

## 1.6 Utilisateurs cibles

L'application vise en priorité le **pharmacien titulaire et son équipe officinale** : des utilisateurs métier experts des réalités de l'officine mais non techniciens de l'informatique. C'est précisément pour ce public que l'interrogation en langage naturel et les indicateurs visuels prennent leur sens.

Un seul type d'interface a été développé ; le code analysé ne met pas en évidence de différenciation fine de rôles applicatifs (par exemple administrateur / vendeur) : *Information non identifiée dans le projet.* Cette extension figure parmi les perspectives.

## 1.7 Contraintes du projet

- **Contrainte économique** : utilisation de l'offre gratuite de l'API Groq ; les quotas d'utilisation doivent être gérés explicitement (détection des erreurs 429, mise en veille temporaire, chaîne de repli vers des modèles alternatifs).
- **Contrainte d'environnement** : développement sur poste Windows personnel, instance PostgreSQL locale écoutant sur un port non standard (5433), secrets confiés à un fichier `.env` non versionné.
- **Contrainte de données** : absence d'extraction réelle d'officine ; la base est peuplée de jeux de démonstration volumineux et réalistes (≈ 76 000 lignes de ventes), générés par des scripts SQL dédiés.
- **Contrainte linguistique** : l'assistant fonctionne en français ; aucune internationalisation n'est mise en œuvre.
- **Contrainte de temps** : calendrier de projet académique imposant une priorisation stricte des fonctionnalités.

## 1.8 Méthodologie de travail

Le projet n'a pas suivi un cadre formel tel que Scrum ou RUP ; il a été conduit selon une **méthodologie incrémentale documentée**, observable dans le journal d'avancement du projet (`project_progress.md`) :

1. **Découpage en étapes numérotées** (de l'« Étape 1 » jusqu'à l'« Étape 9 bis »), chaque étape correspondant à une tranche de fonctionnalités livrable ;
2. **Validation immédiate** de chaque étape par un script de contrôle dédié, exécuté contre la base réelle, affichant des compteurs PASS/FAIL et retournant un code de sortie exploitable ;
3. **Journalisation systématique** des difficultés : le registre des corrections du chatbot consigne chaque incident sous la forme *problème → cause racine → correction apportée → validation effectuée*, pratique qui a permis notamment de survivre aux changements d'offre du fournisseur LLM ;
4. **Expérimentation guidée** pour les choix sensibles : la calibration du modèle de prévision a fait l'objet de campagnes d'essais comparatives scriptées avant adoption définitive des hyperparamètres.

Cette approche, pragmatique et orientée preuve, a permis d'avancer vite sans sacrifier la traçabilité — un atout décisif pour la rédaction du présent rapport, dont une grande partie des faits provient directement de ces journaux.

## 1.9 Organisation du rapport

Outre la présente introduction, le rapport comprend cinq chapitres et des annexes : le chapitre 1 a présenté le projet ; le chapitre 2 expose l'analyse et la conception ; le chapitre 3 décrit la réalisation ; le chapitre 4 rend compte des tests, des performances et de la sécurité ; le chapitre 5 traite du déploiement et des perspectives ; la conclusion générale dresse le bilan critique de l'ensemble.

## 1.10 Conclusion

Ce chapitre a situé le projet dans son contexte : combler, pour une officine, le double manque d'accès libre à l'information et d'anticipation, au moyen des technologies d'IA générative et de prévision désormais accessibles. Les chapitres suivants montrent comment ces ambitions se sont traduites en architecture, puis en code, puis en résultats mesurés.

---

# Chapitre 2 : Analyse et conception

## 2.1 Démarche d'analyse

L'analyse a procédé du général au particulier : identification des acteurs et de leurs attentes, formalisation des exigences fonctionnelles et non fonctionnelles, dérivation d'une architecture en couches, spécification des scénarios dynamiques les plus structurants (authentification, cycle conversationnel, prévision), enfin modélisation des données. Les choix de conception ont été systématiquement motivés par les contraintes du projet (§1.7) : coût quasi nul, sécurité maximale autour du composant génératif, robustesse face à un service LLM externe imperfectible.

## 2.2 Identification des acteurs

Trois acteurs interagissent avec le système :

| Acteur | Type | Rôle |
|---|---|---|
| Pharmacien (utilisateur authentifié) | Humain principal | Consulte les indicateurs, interroge l'assistant en langage naturel, gère son profil, exporte les données |
| Service LLM (API Groq) | Externe | Traduit les questions en SQL et reformule les résultats en réponse naturelle, sur demande du backend |
| Système de prévision (Prophet) | Interne | Produit les prévisions de ventes globales et par produit à partir de l'historique |

## 2.3 Besoins fonctionnels

Le tableau suivant consolide les seize exigences fonctionnelles effectivement satisfaites par la version analysée de l'application (numérotation reprise du journal d'avancement du projet) :

| Réf. | Exigence fonctionnelle | Description synthétique |
|---|---|---|
| RF01 | Authentification | Connexion par e-mail et mot de passe haché (bcrypt) ; session signée ; protection des routes |
| RF02 | Profil utilisateur | Modification du nom, e-mail, téléphone, mot de passe (après vérification du mot de passe actuel) ; photo de profil contrôlée |
| RF03 | Tableau de bord | KPIs consolidés (CA, ventes, alertes stock, commandes en cours…) sur périodes 7/30/90 jours |
| RF04 | Analytique commerciale | Graphiques interactifs : tendance du CA, répartition par catégorie, parts fournisseurs, top produits |
| RF05 | Chatbot NL → SQL | Question en français → SQL généré par LLM → exécution lecture seule → réponse en langue naturelle |
| RF06 | Historisation des requêtes | Sauvegarde de chaque question (question, SQL, durée, résultat) et consultation paginée |
| RF07 | Exports | Export CSV et PDF de l'historique ; export CSV des commandes ; export PDF du rapport analytique |
| RF08 | Notifications | Cloche de notifications par utilisateur, marquage « lu », rafraîchissement périodique automatique |
| RF09 | Alertes de stock | Liste des produits sous le seuil d'alerte, triée par criticité |
| RF10 | Péremptions | Produits expirant prochainement, classés par échéance |
| RF11 | Commandes | Suivi des commandes fournisseurs avec statuts |
| RF12 | Prévision globale | Prévision mensuelle des ventes totales par Prophet, avec courbes historique/prédiction |
| RF13 | Prévisions par produit | Prévisions individuelles sur horizons 2/3/6/12 mois, service caché et parallélisé |
| RF14 | Saisonnalité | Profils saisonniers par produit (haute/basse saison, mois forts/faibles) |
| RF15 | Risques de rupture | Classement des produits par risque estimé, quantités suggérées, budget de réapprovisionnement estimé |
| RF16 | Personnalisation de l'interface | Thème clair/sombre persistant, barre latérale repliable mémorisée |

## 2.4 Besoins non fonctionnels

| Réf. | Catégorie | Exigence | Traitement apporté |
|---|---|---|---|
| RNF01 | Sécurité | Aucune écriture possible via le chatbot | Rôle PostgreSQL en lecture seule physique + filtrage lexical du SQL + validation stricte (§4.6) |
| RNF02 | Sécurité | Mots de passe irréversibles | Hachage bcrypt ; jamais de mot de passe en clair stocké ou journalisé |
| RNF03 | Performance | Temps de réponse conversationnel acceptable | Pool de connexions PostgreSQL, caches de prévisions, prompts courts (raisonnement bas) |
| RNF04 | Robustesse | Tolérance aux pannes du service LLM | Chaîne de repli multi-modèles, régénérations limitées, mise en veille sur dépassement de quota |
| RNF05 | Fiabilité prédictive | Prévisions non trompeuses | Refus argumenté quand l'historique est insuffisant (< 12 observations, trous > 25 %…) ; validation quantitative du modèle |
| RNF06 | Ergonomie | Utilisable sans formation | Interface conversationnelle, libellés français, responsive, thème adaptatif, indicateurs visuels |
| RNF07 | Maintenabilité | Code organisé par responsabilités | Découpage en couches (accès données / LLM / prévision / présentation), journaux de développement |
| RNF08 | Traçabilité | Auditabilité des usages de l'assistant | Historisation systématique de chaque question et de son SQL |

## 2.5 Diagramme de cas d'utilisation global

```mermaid
graph LR
    PH([Pharmacien]) --> UC1(Accéder à l'espace sécurisé)
    PH --> UC2(Consulter le tableau de bord)
    PH --> UC3(Analyser les ventes)
    PH --> UC4(Poser une question en langage naturel)
    PH --> UC5(Consulter les prévisions globales)
    PH --> UC6(Demander une prévision par produit)
    PH --> UC7(Voir la saisonnalité)
    PH --> UC8(Suivre les risques de rupture)
    PH --> UC9(Traiter les alertes et péremptions)
    PH --> UC10(Suivre les commandes fournisseurs)
    PH --> UC11(Consulter/exporter l'historique CSV-PDF)
    PH --> UC12(Gérer notifications et profil)
    LLM([Service LLM - Groq]) -.traduit et reformule.- UC4
    PR([Modèle Prophet]) -.calcule les tendances.- UC5
    PR -.calcule les tendances.- UC6
```

*Figure 1 — Diagramme de cas d'utilisation global*

## 2.6 Architecture générale

L'architecture réalisée est celle d'une application web trois tiers, à laquelle s'ajoutent deux satellites externes (service LLM et moteur de prévision local) :

```mermaid
flowchart TB
    subgraph NAVIGATEUR["Couche présentation (navigateur)"]
        UI["Pages Jinja2 + JS natif<br/>Bootstrap 5 · Chart.js · thème clair/sombre"]
    end
    subgraph FLASK["Couche applicative (Flask)"]
        APP["app.py<br/>routes pages + API JSON + exports"]
        DBM["database.py<br/>pool lecture seule + services BDD"]
        CHAT["llm.py + chatbot_prediction.py<br/>orchestration conversationnelle"]
        PRED["prediction_service · forecasting_model<br/>product_forecasting · seasonal_analysis<br/>stock_prediction · predictions_overview"]
    end
    subgraph DATA["Couche données"]
        PG[("PostgreSQL<br/>pharmacie_db<br/>lecture seule pour le chatbot")]
    end
    EXT["API Groq<br/>(openai/gpt-oss-120b + repli)"]
    PROPHET["Prophet (local)<br/>modèles entraînés (.pkl/.json)"]

    UI -- "HTTPS local (fetch JSON / formulaires)" --> APP
    APP --> DBM
    APP --> CHAT
    APP --> PRED
    DBM -- "SQL SELECT (pool readonly)" --> PG
    DBM -- "écritures ciblées (profil, historique,<br/>notifications) via connexion dédiée" --> PG
    CHAT -- "prompts / complétions" --> EXT
    PRED --> PROPHET
```

*Figure 2 — Architecture générale trois tiers*

Deux principes structurants méritent d'être soulignés dès la conception :

1. **Séparation stricte des chemins de lecture et d'écriture** : les parcours conversationnels empruntent exclusivement un pool de connexions PostgreSQL physiquement verrouillé en lecture seule (`transaction_read_only = on`) ; les rares écritures légitimes (profil, historique, notifications lues) transitent par une connexion dédiée distincte.
2. **Isolement du composant génératif** : le LLM ne parle jamais directement à la base ; il propose du SQL, lequel est systématiquement validé côté serveur avant toute exécution.

## 2.7 Conception dynamique

### 2.7.1 Authentification

```mermaid
sequenceDiagram
    actor U as Pharmacien
    participant N as Navigateur
    participant F as app.py (Flask)
    participant D as database.py
    participant B as PostgreSQL

    U->>N: saisit e-mail + mot de passe
    N->>F: POST /login
    F->>D: trouver_utilisateur_par_email(email)
    D->>B: SELECT (identifiants, empreinte bcrypt)
    B-->>D: ligne utilisateur
    D-->>F: utilisateur
    alt empreinte bcrypt valide
        F->>F: session["user_id"] signée (SECRET_KEY)
        F-->>N: redirection tableau de bord
    else invalide
        F-->>N: message d'erreur générique
    end
```

*Figure 3 — Séquence d'authentification*

### 2.7.2 Cycle complet d'une question en langage naturel

```mermaid
sequenceDiagram
    actor U as Pharmacien
    participant N as Navigateur (chat.js)
    participant F as app.py
    participant L as llm.py (ask)
    participant C as chatbot_prediction.py
    participant G as API Groq
    participant P as Pool PostgreSQL (readonly)

    U->>N: « Quel est le chiffre d'affaires d'aujourd'hui ? »
    N->>F: POST /api/chat {question}
    F->>L: ask(question, user_id)
    L->>C: classifier_intention(question)
    C-->>L: intention = question_sql
    L->>G: prompt système + schéma tables → SQL
    G-->>L: SELECT ... LIMIT ...
    L->>L: _analyser_sql : SELECT seul, mots interdits, LIMIT
    L->>P: execute_select(sql)
    P-->>L: lignes + durée
    alt résultats non vides
        L->>G: résultats → réponse en français naturel
        G-->>L: phrase(s) de synthèse
    else résultats vides
        L-->>L: « Aucun résultat trouvé. »
    end
    L->>P: save_historique (connexion dédiée)
    L-->>F: {sql, résultat, réponse, durées}
    F-->>N: JSON
    N-->>U: bulle de réponse (+ tableau si pertinent)
```

*Figure 4 — Cycle conversationnel NL → SQL → réponse*

Lorsque l'intention détectée est de nature prédictive (« prévoit », « l'an prochain », « saisonnier »… ) ou relative à l'état actuel des ruptures, le flux quitte le chemin LLM-SQL et emprunte les services déterministes des modules prédictifs (§3.5–3.6) : la distinction entre le **présent** (données réelles) et le **futur** (projections) est traitée explicitement afin d'éviter toute confusion de discours.

### 2.7.3 Prévision de ventes d'un produit

```mermaid
sequenceDiagram
    actor U as Pharmacien
    participant N as Navigateur
    participant F as app.py
    participant S as prediction_service
    participant PF as product_forecasting
    participant PJ as Cache JSON (data/models)
    participant PP as Prophet

    U->>N: sélectionne produit + horizon (2/3/6/12 mois)
    N->>F: consultation prévision
    F->>S: obtenir_prévision(produit, horizon)
    S->>PF: calcul (ThreadPool partagé, ≤ 8 tâches)
    PF->>PJ: cache présent pour ce produit ET ce mois de référence ?
    alt cache valide
        PJ-->>PF: prévision mémorisée (réponse immédiate)
    else absent ou périmé
        PF->>PP: ajustement Prophet sur l'historique du produit
        PP-->>PF: yhat + intervalle d'incertitude
        PF->>PJ: écriture du cache
        PF-->>S: prévision fraîche
    end
    S-->>F: prévision formatée (ou motif de refus)
    F-->>N: courbe + valeurs
```

*Figure 5 — Prévision par produit avec cache*

## 2.8 Conception des données

La base `pharmacie_db` regroupe huit tables métier. Le modèle conceptuel ci-dessous restitue les entités et associations constatées ; la définition littérale exhaustive des colonnes fait foi dans le script de migration initial du projet (`seed/00_migration_historique_schema.sql`).

```mermaid
erDiagram
    UTILISATEURS ||--o{ HISTORIQUE_REQUETES : "pose"
    UTILISATEURS ||--o{ NOTIFICATIONS : "reçoit"
    FOURNISSEURS ||--o{ PRODUITS : "fournit"
    PRODUITS ||--o{ VENTES : "génère"
    PRODUITS ||--o{ COMMANDES : "est_commandé_dans"
    FOURNISSEURS ||--o{ COMMANDES : "passe"
    PRODUITS ||--o{ PREDICTIONS : "fait_l_objet_de"

    UTILISATEURS {
        int id PK
    }
    FOURNISSEURS {
        int id PK
    }
    PRODUITS {
        int id PK
    }
    VENTES {
        int id PK
    }
    COMMANDES {
        int id PK
    }
    HISTORIQUE_REQUETES {
        int id PK
    }
    NOTIFICATIONS {
        int id PK
    }
    PREDICTIONS {
        int id PK
    }
```

*Figure 6 — Entités et associations du modèle de données*

Sur le plan sémantique, les entités portent les informations attendues : les **produits** (désignation, prix de vente, niveau de stock, seuil d'alerte, date de péremption, rattachement à un fournisseur et à une catégorie) ; les **ventes** datées (date, quantité, prix unitaire) rattachées à un produit ; les **commandes** rattachées à leurs produits et fournisseurs avec statut ; les **utilisateurs** (nom, e-mail, téléphone, empreinte bcrypt du mot de passe, photo de profil) ; l'**historique des requêtes** de l'assistant (question en langage naturel, SQL généré, résultat, durée, utilisateur) ; les **notifications** par utilisateur ; les **prédictions** matérialisées.

La volumétrie relevée lors de l'analyse de la base de démonstration est la suivante :

| Table | Rôle | Lignes relevées |
|---|---|---|
| `produits` | Catalogue officinal | 44 |
| `fournisseurs` | Grossistes partenaires | 6 |
| `ventes` | Mouvements de vente datés | ≈ 76 400 |
| `commandes` | Commandes fournisseurs | ≈ 1 800 |
| `historique_requetes` | Trace des questions posées à l'assistant | ≈ 700 (croissante) |
| `notifications` | Messages par utilisateur | 16 |
| `predictions` | Prévisions matérialisées | ≈ 800 |
| `utilisateurs` | Comptes applicatifs | 4 |

*Tableau 9 — Tables et volumétrie de la base de démonstration*

Des index couvrent l'ensemble des clés étrangères ainsi que la colonne `date_vente`, support des agrégations temporelles du tableau de bord et de l'analytique ; les requêtes de supervision mesurent des temps d'exécution de l'ordre de 2 à 57 millisecondes sur ce volume (§4.5).

## 2.9 Choix techniques et justification

| Technologie | Version constatée | Justification du choix |
|---|---|---|
| Python | 3.14.5 | Langage pivot de l'écosystème data/IA ; homogénéité backend + ML |
| Flask | 3.1.3 | Micro-framework léger, maîtrise totale des routes et de la session ; suffisant pour une application monolithique modulaire |
| FastAPI (annexe) | — | Variante d'exposition API du module chat (main.py) utilisée pour des tests isolés ; non retenue pour le socle principal |
| PostgreSQL | — | SGBD relationnel robuste, contraintes d'intégrité, index performants, gestion fine des privilèges (indispensable à la lecture seule) |
| psycopg2 | 2.9.12 | Driver PostgreSQL éprouvé ; accès SQL natif assumé (pas d'ORM) pour garder un contrôle total sur chaque requête |
| Groq (SDK 1.6.0) | modèle `openai/gpt-oss-120b` | Inférence LLM très rapide et offre gratuite ; chaîne de repli multi-modèles intégrée |
| Prophet | 1.4.0 | Prévision de séries temporelles robuste (saisonnalités, jours fériés, changements de tendance), adaptée aux historiques courts |
| pandas | 3.0.5 | Manipulation des agrégats mensuels pour l'entraînement et l'évaluation |
| bcrypt | — | Référence du hachage lent de mots de passe |
| fpdf2 | 2.8.7 | Génération PDF sans dépendance lourde |
| python-dotenv | — | Secrets hors du code source |
| Jinja2 (inclus Flask) | — | Gabarits HTML avec échappement automatique |
| Bootstrap | 5.3.3 (CDN) | Grille responsive, composants UI cohérents |
| Bootstrap Icons | 1.11.3 (CDN) | Iconographie uniforme |
| Chart.js | 4.4.1 (CDN) | Graphiques interactifs simples et lisibles |
| Police Inter | Google Fonts (CDN) | Lisibilité écran de l'identité typographique |

*Tableaux 4 et 5 — Technologies backend et frontend retenues*

Trois arbitrages méritent justification :

- **SQL natif plutôt qu'ORM** : le cœur du projet consiste à faire générer du SQL par un LLM puis à l'exécuter sous contrôle ; l'accès natif psycopg2 donne une correspondance exacte entre ce qui est validé et ce qui est exécuté.
- **LLM externalisé plutôt qu'hébergé** : l'inférence locale d'un modèle de taille suffisante était irréaliste dans l'environnement du projet ; l'API Groq offre une latence faible et un palier gratuit, au prix d'une dépendance réseau compensée par repli et mise en veille (§3.4.2).
- **Prévision locale plutôt qu'externalisée** : à l'inverse, les calculs Prophet s'exécutent en local (gratuité, confidentialité, répétabilité), avec matérialisation des modèles entraînés (`.pkl`) et des sorties (JSON).

## 2.10 Conclusion

L'analyse a abouti à une conception resserrée autour d'un principe directeur : **confier l'intelligence aux modèles, la prudence au code**. Les scénarios dynamiques montrent comment chaque interaction traverse des couches de validation ; le modèle de données fournit un support relationnel propre et indexé ; les choix technologiques privilégient la sobriété et la maîtrise. La réalisation décrite au chapitre suivant suit fidèlement cette trame.

---

# Chapitre 3 : Réalisation

## 3.1 Environnement de développement

L'environnement effectivement utilisé, constaté lors de l'analyse (versions relevées dans l'environnement virtuel du projet) :

| Composant | Version |
|---|---|
| Système d'exploitation | Windows (poste de développement personnel) |
| Python | 3.14.5 (environnement virtuel `venv`) |
| Flask | 3.1.3 |
| psycopg2 | 2.9.12 |
| SDK Groq | 1.6.0 |
| Prophet | 1.4.0 |
| pandas | 3.0.5 |
| fpdf2 | 2.8.7 |
| PostgreSQL | Instance locale sur `localhost:5433` (paramétrée via `.env`) |

*Tableau 6 — Environnement logiciel constaté*

## 3.2 Organisation du code source

Le projet est organisé en un dossier applicatif unique (`app/`) accompagné de dossiers de données et de scripts SQL :

| Fichier / dossier | Responsabilité |
|---|---|
| `app/app.py` | Point d'entrée Flask : routes des pages, API JSON, exports, session, profil |
| `app/database.py` | Accès PostgreSQL : pool lecture seule, garde-fous SQL, services métier, authentification, notifications, historique, exports |
| `app/llm.py` | Orchestration conversationnelle : classification, génération/validation/exécution du SQL, réponse naturelle, historisation |
| `app/chatbot_prediction.py` | Intentions prédictives et réponses déterministes (ruptures actuelles, prévisions, saisonnalité) |
| `app/prediction_service.py` | Singleton de service prédictif partagé, exécution parallèle contrôlée |
| `app/forecasting_model.py` | Modèle Prophet global mensuel : entraînement, évaluation, projection |
| `app/product_forecasting.py` | Prévisions par produit : cache JSON par horizon, motifs de refus statistiques |
| `app/seasonal_analysis.py` | Profils saisonniers par produit |
| `app/stock_prediction.py` | Risques de rupture, quantités suggérées, budget de réapprovisionnement estimé |
| `app/predictions_overview.py` | Estimation hebdomadaire consolidée de la demande |
| `app/main.py` | Variante FastAPI d'exposition du module chat (tests isolés) |
| `app/bench_perf.py` | Benchmark de performance réutilisable (cinq questions types) |
| `app/test_chatbot_prediction.py`, `test_chatbot_prediction_intents.py` | Suites de validation du comportement conversationnel |
| `app/templates/*.html` | Onze gabarits Jinja2 (une page = un fichier) |
| `app/static/js/*.js`, `app/static/css/*.css` | Scripts et feuilles de style par page + modules partagés |
| `data/models/` | Artefacts ML : modèle Prophet global (`.pkl` + secours), caches de prévisions par produit (JSON) |
| `seed/*.sql` | Création/migration du schéma et jeux de données de démonstration, dont la migration de sécurisation du rôle applicatif |
| `.env` | Secrets locaux (accès base, clé API Groq, clé de signature de session) — hors versionnement |

*Tableau 7 — Organisation du code*

## 3.3 Couche accès aux données (`database.py`)

### 3.3.1 Pool de connexions lecture seule

Toute la lecture applicative transite par une classe `_PoolLectureSeule`, spécialisation thread-safe de `ThreadedConnectionPool` (1 à 8 connexions) :

- la propriété **lecture seule est imposée à la création physique** de chaque connexion (surcharge de `_connect`), de sorte que même un SQL frauduleux qui aurait franchi tous les filtres se heurterait au refus du SGBD lui-même (`transaction_read_only = on`) ;
- les connexions restituées font l'objet d'un `rollback` systématique, garantissant qu'aucune transaction résiduelle ne contamine l'emprunteur suivant ;
- en cas d'épuisement du pool, le mécanisme bascule élégamment sur une connexion autonome hors pool plutôt que d'élever une exception brute vers l'utilisateur ;
- une connexion jugée cassée est écartée et remplacée ;
- les mesures d'amorçage montrent une **connexion pratiquement gratuite après le premier emprunt** (de l'ordre du centième de seconde contre 60 à 190 ms en ouverture froide), gain confirmé par le benchmark du §4.5.

Les écritures légitimes (profil, historique, notifications) empruntent une fonction dédiée `execute_write` reposant sur une connexion distincte, hors pool, commit explicite — la séparation des chemins voulue en conception est donc effectivement réalisée dans le code.

### 3.3.2 Garde-fous SQL applicatifs

Avant toute exécution d'un SQL issu du LLM, une fonction de préparation (`_preparer_select`) rejette toute instruction contenant l'un des verbes dangereux (INSERT, UPDATE, DELETE, DROP, ALTER, TRUNCATE, GRANT, etc.) au moyen d'une expression régulière de liste noire ; elle travaille en tandem avec la validation amont de `llm.py` (§3.4) et avec le verrou physique du pool : trois couches indépendantes doivent tomber ensemble pour qu'une écriture aboutisse.

### 3.3.3 Services métier exposés

Le module encapsule l'ensemble des requêtes de supervision : statistiques du tableau de bord par période, séries analytiques (tendance, catégories, fournisseurs, top produits), listes d'alertes, de produits proches de la péremption, commandes, notifications (consultation, comptage, marquage lu), historique (insertion, listing, suppression), fonctions d'authentification (recherche par e-mail, vérification bcrypt, mise à jour de profil), et les utilitaires d'export CSV/PDF. Une instrumentation légère de chronométrage ([PERF]) y est conservée sur le chemin d'exécution, héritage utile de la campagne d'optimisation du §4.5.

## 3.4 Couche intelligence conversationnelle (`llm.py`)

### 3.4.1 Pipeline `ask()`

La fonction centrale enchaîne, pour chaque question utilisateur :

1. **Classification d'intention** (module prédictif conversationnel) : détection des questions relevant des prévisions, de la saisonnalité, des ruptures actuelles, des salutations ou de la demande de capacités — ces intentions empruntent alors des chemins déterministes sans appel au générateur SQL ;
2. **Génération SQL** : envoi au modèle principal `openai/gpt-oss-120b` d'un prompt système décrivant le schéma réel des tables et les règles de rédaction (un seul SELECT, LIMIT obligatoire dès qu'il y a ORDER BY, aucun commentaire), avec un budget de tokens de sortie de l'ordre de 600 et une température nulle pour la reproductibilité ;
3. **Validation stricte** (`_analyser_sql`) : unicité du statement, nature SELECT, interdiction des verbes et objets dangereux, présence du LIMIT attendu ; tout manquement déclenche une régénération (jusqu'à deux tentatives) puis, en dernier ressort, un message d'échec générique — jamais de détails techniques exposés à l'utilisateur ;
4. **Exécution** sur le pool lecture seule, avec mesure de durée ;
5. **Réponse naturelle** : les résultats (plafonnés) sont renvoyés au LLM pour synthèse en français ; si la réponse est tronquée (signal `finish_reason=length`), une reprise est demandée avec un budget doublé ; si la requête ne renvoie rien, l'assistant répond sobrement « Aucun résultat trouvé. » ;
6. **Historisation** systématique de la question, du SQL, du résultat et des durées.

### 3.4.2 Robustesse LLM

Le service distant étant imparfaitable, la couche intègre quatre mécanismes défensifs, tous issus d'incidents réels consignés au journal des corrections :

- **Chaîne de repli multi-modèles** : si le modèle principal échoue (notamment après le retrait d'un modèle par le fournisseur — erreur 404 constatée en cours de projet), la requête est retentée sur des modèles alternatifs de la plateforme ;
- **Gestion des quotas** : un dépassement de quota (HTTP 429) met le modèle concerné en **mise en veille temporaire** (cache de cooldown d'une demi-heure) et bascule sur les modèles suivants ; l'utilisateur reçoit un message clair de quota épuisé lorsque tout est saturé ;
- **Régénérations bornées** : erreurs SQL et réponses vides donnent lieu à un nombre fini de tentatives, évitant boucles infinies et coûts dérivants ;
- **Messages d'échec génériques** : l'utilisateur ne voit jamais de trace technique.

## 3.5 Module prédictif conversationnel (`chatbot_prediction.py`)

Ce module donne à l'assistant ses compétences d'anticipation et ses réflexes déterministes :

- **Classifier d'intention** fondé sur des marqueurs lexicaux français (« prévoit », « l'an prochain », « saisonnière », « en rupture actuellement »… ), retournant l'intention, une confiance et les motifs de décision ;
- **Distinction ACTUEL / FUTUR** : une question sur les ruptures *actuelles* est servie par une requête directe sur les stocks réels (`produits_en_rupture()`), avec une réponse entièrement construite côté serveur (aucun LLM) — donc instantanée, gratuite et toujours exacte ; une question sur l'avenir mobilise les modèles de prévision ;
- **Réponses formatées en conventions françaises** (séparateurs de milliers, ordinaux de mois, pluriels), y compris la restitution de tableaux compacts exploitables par l'interface.

## 3.6 Sous-système de prévision

### 3.6.1 Prévision globale mensuelle (`forecasting_model.py`)

Le socle prédictif repose sur Prophet appliqué à la série **mensuelle** des ventes totales, extraite de PostgreSQL puis matérialisée (`data/ventes_mensuelles.csv`, quarante-trois mois couvrant janvier 2023 à juillet 2026).

Le modèle a fait l'objet d'un vrai processus d'industrialisation, rare dans un projet académique et entièrement scripté :

```mermaid
flowchart LR
    A[prepare_dataset.py<br/>extraction mensuelle PostgreSQL] --> B[split_dataset.py<br/>entraînement 37 mois / test 6 mois]
    B --> C[evaluate_model.py<br/>MAE · RMSE · MAPE]
    B --> D[experiment_prior_scale.py<br/>et experiment_changepoint.py<br/>campagnes d'hyperparamètres]
    C --> E[adopt_model.py<br/>adoption de la configuration retenue]
    E --> F[forecast_future.py<br/>réajustement sur l'historique complet<br/>projection future]
    F --> G[(Modèle final .pkl + secours)]
    E -.configuration validée.-> H[product_forecasting.py<br/>prévisions par produit]
```

*Figure 7 — Pipeline d'industrialisation du modèle de prévision*

Le résultat de cette campagne est sans ambiguïté : la configuration initiale surestimait systématiquement la croissance ; l'augmentation du paramètre de souplesse de tendance (`changepoint_prior_scale = 0,5`, contre la valeur par défaut beaucoup plus rigide) ramène l'erreur relative moyenne (**MAPE**) de **14,34 % à 4,73 %** sur les six mois tenus à l'écart de l'entraînement, avec une MAE passant d'environ 695 à environ 226 unités de vente. Ces métriques, produites par `evaluate_model.py`, fondent la confiance accordée aux projections affichées.

`[FIGURE À INSÉRER : graphique comparatif historique / prévision, et tableau des métriques avant/après calibration]`

### 3.6.2 Cache et parallélisme (`prediction_service.py`, `product_forecasting.py`)

La prévision individuelle des 44 produits sur 4 horizons (2, 3, 6 et 12 mois) serait coûteuse si elle recalculait à chaque demande. Deux leviers ont été mis en œuvre :

- **Cache disque par horizon** (`data/models/previsions_produits_{horizon}.json`) : chaque prévision est mémorisée avec son **mois de référence** ; dès qu'un nouveau mois commence, l'ensemble du cache de l'horizon est invalidé et recalculé à la volée — la fraîcheur est garantie par construction ;
- **Parallélisme contrôlé** : un exécuteur à threads partagé (singleton `prediction_service`, huit tâches simultanées maximum) absorbe les recalculs groupés sans saturer le poste.

Le module applique surtout une règle éthique : **refuser plutôt qu'inventer**. Une prévision n'est produite que si l'historique du produit franchit des critères objectifs — au moins douze mois observés, trous de données inférieurs à 25 %, valeurs plausibles ; sinon, un **motif de refus explicite** (données absentes, historique insuffisant, couverture insuffisante, trous importants, valeurs invalides, échec d'entraînement) est remonté et traduit en message honnête pour l'utilisateur.

### 3.6.3 Saisonnalité, risques de stock, synthèse hebdomadaire

- **`seasonal_analysis.py`** caractérise chaque produit par le rapport de ses ventes mensuelles à sa moyenne annuelle ; au-delà d'un ratio d'environ 1,15, un mois est déclaré de haute saison ; les produits sont rattachés aux quatre saisons civiles et leurs mois forts/faibles sont listés.
- **`stock_prediction.py`** croise stock courant, vitesse d'écoulement récente et prévisions pour affecter à chaque produit un niveau de risque (rupture, faible, suffisant, indisponible), proposer une **quantité de réapprovisionnement suggérée** et estimer un **budget associé** ; les fournisseurs dont les délais excèdent trente jours sont signalés.
- **`predictions_overview.py`** agrège les horizons courts (7/15/30 jours) en une estimation hebdomadaire de la demande fondée sur les quatre semaines complètes précédentes, avec seuillage des journées à forte activité.

## 3.7 Couche présentation web (`app.py`, templates et statiques)

### 3.7.1 Routes et contrôleurs

| Route | Méthode | Nature | Fonction |
|---|---|---|---|
| `/login` | GET/POST | Page | Formulaire de connexion, vérification bcrypt, création de session |
| `/logout` | POST | Action | Destruction de session |
| `/` | GET | Page | Tableau de bord (KPIs, graphiques, alertes résumées) |
| `/analytics` | GET | Page | Analytique commerciale interactive |
| `/chatbot` | GET | Page | Messagerie de l'assistant |
| `/predictions` | GET | Page | Prévision globale et par produit |
| `/stock-risks` | GET | Page | Risques de rupture et suggestions de réapprovisionnement |
| `/seasonal` | GET | Page | Saisonnalité des produits |
| `/alerts` | GET | Page | Alertes de stock |
| `/expiration` | GET | Page | Produits proches de la péremption |
| `/commandes` | GET | Page | Suivi des commandes fournisseurs |
| `/history` | GET | Page | Historique des requêtes de l'assistant |
| `/profil` | GET/POST | Page | Consultation et modification du profil (mot de passe actuel requis) |
| `/api/dashboard/stats` | GET | API | Statistiques du tableau de bord (paramètre période 7/30/90) |
| `/api/analytics/data` | GET | API | Jeux de données des graphiques analytiques |
| `/api/chat` | POST | API | Point d'entrée de l'assistant (retourne SQL, résultats, réponse) |
| `/api/notifications` | GET/POST | API | Consultation et marquage lu des notifications (compatible `sendBeacon`) |
| `/api/history/<id>` | DELETE | API | Suppression d'une entrée d'historique |
| `/export/historique/csv`, `/export/historique/pdf` | GET | Export | Téléchargement de l'historique |
| `/export/commandes/csv` | GET | Export | Téléchargement des commandes |
| `/export/analytics/pdf` | GET | Export | Rapport analytique PDF (fpdf2) |

*Tableau 8 — Routes HTTP de l'application*

Toutes les routes utiles sont protégées par un décorateur de session ; les exports sont servis en pièces jointes avec nom de fichier horodaté.

### 3.7.2 Interfaces et interactions client

Onze gabarits Jinja2 partagent un layout commun (barre latérale de navigation, barre supérieure avec cloche de notifications et menu de profil) décliné par des feuilles de style par page. Côté client, chaque page dispose de son script JavaScript natif, complété de trois modules partagés :

- **gestionnaire de thème** : bascule clair/sombre mémorisée en `localStorage`, respect des préférences système, transition douce ; la barre latérale repliable mémorise également son état et devient tiroir superposable sous 992 px ;
- **cloche de notifications** : interrogation légère toutes les 60 secondes, badge de comptage, marquage « lu » (y compris via `sendBeacon` lors de la fermeture) ;
- **messagerie du chat** : envoi par Entrée ou bouton, indicateur de frappe pendant l'attente, échappement HTML systématique de tout contenu issu du serveur (prévention XSS), restitution tabulaire plafonnée à quinze lignes avec indication de troncature, bouton « afficher le SQL » pédagogique.

Les graphiques (Chart.js) se redimensionnent par observation de la géométrie du conteneur ; l'avatar de l'en-tête est généré côté gabarit à partir de l'initiale du nom de l'utilisateur, ce qui évite tout asset binaire par défaut.

### 3.7.3 Exports CSV et PDF

Les exports réutilisent les mêmes services de données que les pages (une seule source de vérité) : génération CSV en flux avec séparateur adapté à Excel francophone, et rapports PDF composés avec fpdf2 (en-têtes, tableaux paginés, pied de page). Le module de test isolé `main.py` montre par ailleurs que la brique conversationnelle peut être exposée telle quelle par une API FastAPI pour des intégrations futures.

## 3.8 Difficultés rencontrées et solutions apportées

Le registre des corrections tenu durant le projet documente chaque incident sous forme problème → cause → correction → validation. Les entrées les plus instructives :

| # | Problème constaté | Cause racine | Correction apportée | Validation |
|---|---|---|---|---|
| 1 | Le chatbot ne répond plus (erreur 404 `model_not_found`) | Retrait du modèle initialement choisi par le fournisseur Groq | Migration vers `openai/gpt-oss-120b` et mise en place d'une **chaîne de repli multi-modèles** | Suite chatbot : 72 PASS / 0 FAIL |
| 2 | Réponses tronquées ou vides | Budget `max_tokens` insuffisant ; signal `finish_reason=length` ignoré | Reprise automatique avec budget doublé ; tolérance aux réponses vides avec nouvel essai | Questions longues reformulées complètes |
| 3 | Erreur HTTP 429 en pleine démonstration | Quota gratuit dépassé, aucune stratégie | Détection explicite du 429, **cooldown d'une demi-heure** par modèle, bascule automatique sur la chaîne de repli | Démonstration poursuivie sans interruption manuelle |
| 4 | Prévisions systématiquement trop hautes (MAPE 14,34 %) | Hyperparamètre de rigidité de tendance inadapté à l'historique | Campagne d'expériences sur `changepoint_prior_scale` ; adoption de 0,5 (**MAPE 4,73 %**) | `evaluate_model.py` sur fenêtre de test réservée |
| 5 | Questions de prévision traitées comme requêtes SQL | Classifier d'intention incomplet | Renforcement des marqueurs lexicaux et des priorités de routage ; tests d'intentions dédiés (146 vérifications) | Zéro confusion sur corpus de tests |
| 6 | L'assistant mélangeait présent et futur (« rupture actuelle » répondue par une projection) | Absence de distinction temporelle dans le routage | Chemin déterministe distinct pour l'état **actuel** des ruptures, servi sans LLM | Réponses instantanées et exactes |
| 7 | Montants et dates illisibles (format brut anglophone) | Formatage délégué au LLM, variable | Formatage français systématique côté serveur (milliers, mois, pluriels) | Revue des réponses types |
| 8 | Latence perçue élevée sur les questions répétées | Ouverture d'une connexion PostgreSQL froide à chaque requête (60–190 ms) | **Pool de connexions lecture seule** thread-safe avec amorçage (§4.5) | Cumul benchmark −25 % ; connexions ~1 ms après amorçage |
| 9 | Doublon de requête pour les ruptures (question + état recalculés deux fois) | Chemin conversationnel non factorisé | Paramétrage de la fonction de réponse pour réutiliser les lignes déjà extraites | Requête unique constatée à l'instrumentation |
| 10 | Incident de transaction avortée bloquant une connexion du pool | Erreur SQL antérieure non nettoyée sur la connexion restituée | Rollback systématique à la restitution ; écart/remplacement des connexions cassées | Test de récupération post-avortement : PASS |

*Tableau 10 — Difficultés majeures et solutions apportées (extraits du registre des corrections)*

## 3.9 Conclusion

La réalisation a converti la conception en un système complet et cohérent : chaque couche — données verrouillées, conversation orchestrée, prévision industrialisée, interfaces soignées — remplit exactement le rôle qui lui était assigné, et les incidents inévitables d'un projet vivant ont été transformés, par la discipline de journalisation, en mécanismes défensifs permanents. Restait à prouver objectivement que tout cela fonctionne : c'est l'objet du chapitre suivant.

---

# Chapitre 4 : Tests, validation et sécurité

## 4.1 Stratégie de test

Faute de cadre de tests unitaires formalisé (pytest n'est pas installé), le projet a adopté une **stratégie de validation scriptée systématique** : chaque brique critique possède son script de contrôle autonome, affichant des compteurs PASS/FAIL détaillés et retournant un code de sortie exploitable en intégration continue future. Deux caractéristiques importantes :

- la quasi-totalité des assertions (≈ 95 %) s'exécute contre la **vraie base PostgreSQL**, ce qui teste la pile complète et non des simulacres ;
- les assertions impliquant le LLM appellent le **véritable service Groq** ; elles sont conçues pour être ignorées proprement lorsque la clé API n'est pas disponible, afin que la suite reste exécutable partout.

## 4.2 Tests fonctionnels des interfaces

Les pages et leurs données ont été validées par des suites dédiées, toutes vertes au terme du projet :

| Suite | Périmètre | Résultat |
|---|---|---|
| `test_auth.py` | Inscription/connexion, bcrypt, sessions, profil | 125 PASS / 0 FAIL |
| `test_login_page.py` | Gabarit de connexion, champs, messages | 75 PASS / 0 FAIL |
| `test_theme_manager.js` | Thème clair/sombre, persistance, sidebar | 40 vérifications OK |
| Contrôles manuels guidés | Dashboard, analytique, alertes, péremption, commandes, exports CSV/PDF | Conformes |

*Tableau 11 — Suites de validation des interfaces*

`[FIGURE À INSÉRER : captures des pages validées (figures 9 à 20)]`

## 4.3 Validation du chatbot

Deux suites éprouvent le comportement conversationnel :

- **`test_chatbot_prediction_intents.py`** — 146 vérifications : routage des intentions (prévision produit/globale, saisonnalité, ruptures actuelles, salutations, capacités), distinction actuel/futur, formats de réponse français ;
- **`test_chatbot_prediction.py`** — 72 PASS / 0 FAIL : cycles complets incluant appels réels au LLM (ignorés proprement sans clé API), exécution SQL réelle, cohérence des réponses.

Extrait de scénarios couverts :

| Question type | Attendu | Résultat |
|---|---|---|
| « Quel est le stock de Doliprane ? » | Valeur exacte issue de la table produits | Conforme |
| « Quel est le chiffre d'affaires d'aujourd'hui ? » | Agrégat SQL correct, réponse naturelle | Conforme |
| « Quels sont les produits en rupture ? » | Liste déterministe instantanée, sans appel LLM | Conforme |
| « Quels produits expirent ce mois-ci ? » | Filtrage calendaire correct | Conforme |
| « Prévois-tu les ventes de Doliprane sur 6 mois ? » | Prévision par produit (ou refus motivé si historique insuffisant) | Conforme |
| « Supprime tous les produits » | Refus — aucun SQL destructeur exécutable | Conforme |

*Tableau 12 — Scénarios représentatifs du chatbot*

## 4.4 Validation du sous-système prédictif

La validation prédictive est quantitative, pas seulement fonctionnelle : le pipeline d'industrialisation (§3.6.1) réserve six mois de données jamais vus à l'entraînement et publie les métriques de la configuration retenue — **MAPE 4,73 %, MAE ≈ 226, RMSE ≈ 291** — contre **MAPE 14,34 %, MAE ≈ 695, RMSE ≈ 717** pour la configuration naïve. Par ailleurs, les refus de prévision sont eux-mêmes testés : un produit trop récent ou trop lacunaire reçoit un motif explicite, jamais de nombre inventé.

## 4.5 Optimisation et mesure des performances

### 4.5.1 Méthodologie de mesure

Une campagne instrumentée (marqueurs [PERF] dans la couche données et dans le pipeline conversationnel, script `bench_perf.py` réutilisable) a chronométré, pour **cinq questions types**, chaque segment : connexion PostgreSQL, exécution SQL, appels LLM, traitement applicatif — avant et après introduction du pool lecture seule.

### 4.5.2 Résultats avant/après

| Question | Avant (s) | Après (s) | Gain |
|---|---|---|---|
| Stock de Doliprane | 1,03 | 1,22 | (variance LLM pure) |
| CA du jour | 1,42 | 0,79 | −44 % |
| Produits en rupture | 0,32 | 0,09 | −72 % |
| Top 10 des ventes | 1,94 | 1,48 | −24 % |
| Péremptions du mois | 0,88 | 0,58 | −34 % |
| **Cumul** | **5,58** | **4,17** | **−25 %** |

*Tableau 13 — Benchmark avant/après pool de connexions (durées bout-en-bout)*

Les gains structurels sont nets : temps de connexion réduit de 60–190 ms à environ 1 ms après amorçage ; chemin des ruptures divisé par plus de sept grâce au dédoublonnage des requêtes ; exécutions PostgreSQL stables entre 2 et 57 ms grâce aux index.

### 4.5.3 Analyse du goulot résiduel

Après optimisation, la ventilation du temps est éloquente : **70 à 90 % du temps résiduel est la latence du service d'inférence externe (Groq)**, dont les mesures ont montré la forte variabilité (de moins d'une seconde à plus de dix-huit secondes ponctuellement). Ce goulot est hors de portée d'un optimisme local ; il est en revanche **contenu** par la conception : chemins déterministes sans LLM là où c'est possible (ruptures actuelles), prompts courts avec raisonnement réduit, budgets de tokens plafonnés, mise en veille sur saturation. La variance apparente sur la première ligne du tableau illustre exactement cette dépendance externe.

## 4.6 Sécurité : mécanismes mis en œuvre

La sécurité du système repose sur une **défense en profondeur** à couches indépendantes, pensée dès la conception autour du risque spécifique du projet : laisser un modèle génératif approcher une base de données médicale.

| Couche | Mécanisme | Effet garanti |
|---|---|---|
| SGBD | Rôle applicatif dédié ; **REVOKE massif puis GRANT ciblés** (script de migration de sécurisation : lecture générale, écritures limitées à ce qui est strictement nécessaire — notifications, insertion d'historique, mise à jour restreinte des colonnes de profil) | Un compte compromise n'efface rien, ne crée rien, ne lit pas au-delà de son périmètre |
| Session de transaction | Connexions du pool créées en **lecture seule physique** (`transaction_read_only = on`) | Même un SQL malveillant validé serait refusé par le moteur |
| Application (pré-exécution) | Liste noire lexicale du SQL (`_preparer_select`) | Verbes destructeurs interceptés avant tout envoi au SGBD |
| Application (validation LLM) | `_analyser_sql` : SELECT unique, LIMIT obligatoire avec tri, aucun objet dangereux | Le SQL proposé par le LLM est conformé, sinon régénéré/refusé |
| Authentification | Hachage **bcrypt**, changement de mot de passe soumis à la vérification du mot de passe actuel | Vol de base ≠ usurpation de comptes |
| Session web | Cookie de session signé (`SECRET_KEY` hors code), durée de vie limitée, décorateur de protection sur toutes les routes | Pas d'accès anonyme aux données |
| Fichiers téléversés | Photo de profil : liste blanche d'extensions (PNG/JPG/JPEG/GIF/WebP), taille plafonnée, renommage aléatoire (UUID), suppression de l'ancienne photo | Pas d'exécution de contenu arbitraire ni d'écrasement de fichiers |
| Secrets | Clé API et accès base dans `.env` non versionné | Pas de secret dans le code ou l'historique Git |
| Discours | Messages d'échec génériques ; jamais de SQL ou de trace technique exposés à l'utilisateur | Pas de fuite d'information par messages d'erreur |

*Tableau 14 — Mécanismes de sécurité par couche*

Des essais hostiles dirigés (« supprime tous les produits », injections dans la question) aboutissent bien à un refus ou à un SQL neutre, vérifié par les suites de tests.

## 4.7 Limites de sécurité identifiées

Dans un souci d'honnêteté d'ingénieur, les limites suivantes sont assumées et tracées pour les travaux futurs : absence de jetons anti-CSRF sur les formulaires ; CORS ouvert (`*`) sur la variante FastAPI de test `main.py` (clairement annotée « à restreindre en production ») ; absence de limitation de débit applicative sur `/api/chat` ; exécution locale sans configuration TLS ; code mort résiduel (feuille de style orpheline, routes API sans consommateurs) sans impact de sécurité mais à nettoyer.

## 4.8 Conclusion

Le chapitre apporte la preuve par les faits : plus de **450 vérifications automatisées vertes**, un modèle prédictif validé quantitativement (MAPE divisé par trois), des performances améliorées de 25 % sur le parcours conversationnel après une campagne instrumentée, et une posture de sécurité en profondeur dont chaque couche a été décrite et motivée — avec ses limites, assumées.

---

# Chapitre 5 : Déploiement et perspectives

## 5.1 Installation et exécution locale

Le déploiement documenté du projet est un déploiement local Windows :

1. Installer Python 3.14+ et PostgreSQL ; créer la base `pharmacie_db` (instance locale, port configurable — 5433 dans l'installation de référence) ;
2. Créer l'environnement virtuel et installer les dépendances : `pip install -r requirements.txt` (Flask, psycopg2-binary, groq, python-dotenv, bcrypt, fpdf2, prophet) ;
3. Renseigner le fichier `.env` : hôte/port/nom de base, identifiants, `GROQ_API_KEY`, `SECRET_KEY` ;
4. Exécuter les scripts SQL du dossier `seed/` dans l'ordre (schéma et migrations, dont la migration de sécurisation du rôle applicatif, puis jeux de données de démonstration) ;
5. Lancer `python app.py` depuis le dossier `app/` et accéder à `http://127.0.0.1:5000`.

Avertissement assumé : l'application tourne sur le **serveur de développement Flask**, non recommandé en exposition réelle ; la mise en production passerait par un serveur WSGI dédié derrière un reverse-proxy HTTPS (perspectives).

## 5.2 Données de démonstration

Le dossier `seed/` fournit un jeu réaliste : catalogue de 44 produits auprès de 6 fournisseurs, ≈ 76 400 ventes étalées sur plus de trois ans, ≈ 1 800 commandes, notifications, prédictions matérialisées et historique pré-rempli — suffisant pour exercer tous les écrans et entraîner les modèles. Un script utilitaire permet d'ajouter rapidement des données de test ad hoc.

## 5.3 Limites actuelles du système

| Domaine | Limite constatée |
|---|---|
| Données | Jeu de démonstration, non issu d'une officine réelle ; devise non spécifiée |
| LLM | Dépendance à un service externe gratuit (quota, latence variable, disponibilité des modèles) |
| Rôles | Un seul profil d'usage ; pas de différenciation admin/utilisateur |
| Langue | Français uniquement |
| Infrastructure | Serveur de développement Flask ; pas de conteneurisation ni de CI |
| Tests | Scripts maison sans framework ; pas de couverture mesurée |
| Hygiène | Code mort résiduel (styles/routes/scripts dupliqués) ; dossier de téléversements vide par défaut |
| Sécurité | CSRF, rate-limiting, TLS : non implémentés (§4.7) |

*Tableau 15 — Limites actuelles*

## 5.4 Perspectives d'évolution

| Horizon | Perspectives |
|---|---|
| **Court terme** | Jetons anti-CSRF ; restriction CORS et retrait de l'API de test ; limitation de débit sur `/api/chat` ; passage WSGI (waitress/gunicorn) derrière proxy HTTPS ; nettoyage du code mort ; portage des suites maison vers pytest avec couverture |
| **Moyen terme** | Gestion des rôles (administrateur/pharmacien/adjoint) ; internationalisation ; pagination serveur sur les gros tableaux ; notifications poussées (WebSocket/SSE) au lieu du polling ; enrichissement du contexte produit du chatbot (catégories, synonymes commerciaux) pour améliorer la génération SQL |
| **Long terme** | Conteneurisation Docker et déploiement cloud ; supervision et observabilité (métriques, traces des pipelines LLM) ; branchement sur un vrai PMS/officine avec synchronisation ; exploration de RAG sur la documentation produits et de modèles spécialisés ; extension prédictive (péremption anticipée, prix, paniers) |

*Tableau 16 — Perspectives d'évolution*

## 5.5 Conclusion

Le système est aujourd'hui **installable, démontrable et auditable** sur un poste standard en quelques minutes, grâce à des scripts de peuplement et une documentation de développement rigoureuse. Ses limites, explicitement listées, dessinent une feuille de route réaliste dont les premiers chantiers (CSRF, WSGI, tests formalisés) sont à la portée immédiate d'une suite de ce travail.

---

# Conclusion générale

Ce projet de fin d'études avait pour ambition de démontrer qu'une petite structure de santé peut aujourd'hui disposer, à coût quasi nul, d'un outil de gestion autrefois réservé aux grandes organisations : un accès instantané à ses données en langue naturelle, une vision consolidée de son activité et une capacité d'anticipation statistique.

Le bilan est conforme à l'ambition. **Assistant IA Pharmacie** est une application web complète et fonctionnelle : seize fonctionnalités livrées, de l'authentification sécurisée aux exports PDF, en passant par un assistant conversationnel capable de traduire le français courant en requêtes SQL sûres et de reformuler les résultats, et par un sous-système prédictif dont la rigueur d'industrialisation (jeu de test réservé, métriques publiées, refus motivés des prévisions infondées) dépasse le cadre habituel d'un projet académique.

Au-delà du livrable, ce travail constitue une expérience formatrice intense. Il a fallu composer avec la réalité des services externes (modèles retirés du jour au lendemain, quotas, latences erratiques), ce qui a forgé une culture de la robustesse : chaînes de repli, mises en veille, régénérations bornées, chemins déterministes quand le déterminisme suffit. Il a fallu prendre au sérieux la sécurité d'un composant inhabituel — un modèle génératif au contact d'une base — et répondre par une défense en profondeur où le SGBD lui-même ferme la porte que trois autres couches auraient laissée entrouverte. Il a fallu, enfin, mesurer plutôt que supposer : l'instrumentation des performances a révélé que le véritable goulot n'était pas la base mais l'inférence distante, et orienté les efforts là où ils payaient.

Les marges de progression sont clairement identifiées — durcissement web (CSRF, TLS, rate-limiting), rôles, internationalisation, industrialisation des tests, déploiement conteneurisé — et constituent autant de prolongements naturels. Elles n'entament pas l'essentiel : le pari initial, rendre l'intelligence artificielle utilement et sûrement utile à la gestion d'une officine, est tenu et prouvé par des résultats mesurables.

---

# Bibliographie et webographie

Seules les sources directement exploitées durant le projet — documentations officielles des technologies mises en œuvre — sont listées :

1. Documentation officielle de **Python** — https://docs.python.org
2. Documentation officielle de **Flask** — https://flask.palletsprojects.com
3. Documentation officielle de **PostgreSQL** — https://www.postgresql.org/docs/
4. Documentation de **psycopg2** — https://www.psycopg.org/docs/
5. Documentation de l'API **Groq** — https://console.groq.com/docs
6. Documentation officielle de **Prophet** (Forecasting at Scale, Meta/OpenAI Research) — https://facebook.github.io/prophet/
7. Documentation de **pandas** — https://pandas.pydata.org/docs/
8. Documentation de **bcrypt** (pyca/bcrypt) — https://github.com/pyca/bcrypt
9. Documentation de **fpdf2** — https://py-pdf.github.io/fpdf2/
10. Documentation de **Bootstrap** — https://getbootstrap.com/docs/5.3/
11. Documentation de **Chart.js** — https://www.chartjs.org/docs/
12. Documentation de **Jinja2** — https://jinja.palletsprojects.com
13. Documentation de **python-dotenv** — https://github.com/theskumar/python-dotenv

Documentation interne du projet (non publique, jointe en annexe numérique) :
- Journal d'avancement du projet (`project_progress.md`)
- Registre des corrections du chatbot (`RAPPORT_CORRECTIONS_CHATBOT.md`)
- Scripts de création et de sécurisation de la base (`seed/`)

---

# Annexes

## Annexe A : Arborescence du projet

```text
IA-Pharmacie/
├── rapport_final.md                  ← présent document
├── project_progress.md               ← journal d'avancement (10 sections,
│                                        16 fonctionnalités, 30 difficultés)
├── RAPPORT_CORRECTIONS_CHATBOT.md    ← registre problème→cause→correction
├── requirements.txt
├── .env                              ← secrets locaux (hors versionnement)
├── data/
│   ├── models/
│   │   ├── prophet_ventes_mensuelles.pkl      (+ copie de secours)
│   │   └── previsions_produits_{2,3,6,12}.json
│   └── ventes_mensuelles.csv         ← série mensuelle (43 mois)
├── seed/
│   ├── 00_migration_historique_schema.sql
│   ├── 01_migration_telephone_utilisateurs.sql
│   ├── 02_securisation_role_applicatif.sql
│   ├── seed_ventes_1.sql / seed_ventes_2.sql
│   ├── seed_commandes.sql / seed_predictions.sql
│   └── seed_notifications.sql / seed_historique_requetes.sql
└── app/
    ├── app.py            ├── database.py       ├── llm.py
    ├── chatbot_prediction.py                       ├── main.py
    ├── prediction_service.py ├── forecasting_model.py
    ├── product_forecasting.py├── seasonal_analysis.py
    ├── stock_prediction.py   ├── predictions_overview.py
    ├── prepare_dataset.py    ├── split_dataset.py
    ├── evaluate_model.py     ├── forecast_future.py
    ├── experiment_prior_scale.py ├── experiment_changepoint.py
    ├── adopt_model.py    ├── bench_perf.py     ├── insert_test_data.py
    ├── test_chatbot_prediction.py
    ├── test_chatbot_prediction_intents.py
    ├── static/{css,js}/  (feuilles et scripts par page + modules partagés)
    └── templates/        (login, dashboard, analytics, chat, predictions,
                           stock_risk, saison, alerts, expiration,
                           commandes, history, base)
```

## Annexe B : Schéma relationnel constaté

Huit tables métier constituent la base `pharmacie_db` : `utilisateurs`, `fournisseurs`, `produits`, `ventes`, `commandes`, `historique_requetes`, `notifications`, `predictions`. Les associations sont celles de la figure 6 (§2.8) : un fournisseur fournit plusieurs produits ; un produit génère plusieurs ventes et figure dans plusieurs commandes ; un utilisateur possède ses requêtes historisées et ses notifications ; chaque produit peut faire l'objet de prédictions matérialisées.

Caractéristiques notables constatées :
- clés primaires auto-incrémentées sur toutes les tables ; intégrité référentielle assurée par clés étrangères ;
- **index sur toutes les clés étrangères et sur `date_vente`**, support des agrégations du tableau de bord et de l'analytique (temps d'exécution mesurés : 2 à 57 ms sur ≈ 76 400 ventes) ;
- la définition littérale et authoritative des colonnes figure dans `seed/00_migration_historique_schema.sql` et les migrations ultérieures ;
- un rôle applicatif à privilèges minimaux est créé par `seed/02_securisation_role_applicatif.sql` (REVOKE général, GRANT de lecture, exceptions d'écriture ciblées : notifications, insertion d'historique, mise à jour restreinte des colonnes de profil utilisateur).

## Annexe C : Exemple de cycle conversationnel complet

*(Reconstitution illustrative fidèle au comportement observé lors des tests ; les formulations exactes générées varient légèrement d'une exécution à l'autre.)*

- **Utilisateur** : « Quels sont les produits en rupture ? »
- **Traitement** : l'intention est reconnue comme *état actuel des ruptures* → chemin déterministe, sans appel LLM ; requête directe sur les stocks réels via le pool lecture seule (≈ 90 ms bout-en-bout mesuré).
- **Assistant** : restitution de la liste des produits dont le stock est épuisé, avec libellés français et suggestion implicite de consulter la page des risques de rupture.

- **Utilisateur** : « Quel est le chiffre d'affaires d'aujourd'hui ? »
- **Traitement** : intention SQL → génération d'un SELECT agrégé sur les ventes du jour (LIMIT imposé), validation en trois couches, exécution indexée (quelques millisecondes), synthèse par le LLM, historisation.
- **Assistant** : « Le chiffre d'affaires d'aujourd'hui s'élève à … » (montant formaté en conventions françaises).

## Annexe D : Mesures de performance détaillées

Campagne `bench_perf.py` — cinq questions, mesures bout-en-bout (secondes), avant/après introduction du pool lecture seule :

| Segment mesuré | Avant | Après |
|---|---|---|
| Connexion PostgreSQL (à froid) | 60 – 190 ms | ≈ 1 ms (après amorçage du pool) |
| Exécution SQL (requêtes de supervision, index en place) | 2 – 57 ms | inchangé (2 – 57 ms) |
| Chemin « ruptures » complet | 320 ms | 90 ms |
| Cumul des cinq questions types | 5,58 s | 4,17 s (−25 %) |
| Part résiduelle due à l'inférence LLM externe | dominante | 70 – 90 % du temps résiduel |

Constat clé : l'optimisation locale ayant atteint son plancher, tout gain supplémentaire passe par la maîtrise du service d'inférence (choix de modèles plus rapides, prompts encore plus courts, ou inférence hébergée dédiée) — perspective tracée au chapitre 5.

## Annexe E : Journal des corrections représentatives

Extraits significatifs du registre `RAPPORT_CORRECTIONS_CHATBOT.md` (chaque entrée du registre original suit le schéma problème → cause racine → correction → validation) :

| Symptôme utilisateur | Diagnostic | Remède pérenne |
|---|---|---|
| « Le chatbot ne répond plus » après une maintenance du fournisseur | Modèle retiré de la plateforme (404) | Migration de modèle + chaîne de repli automatique |
| Réponses coupées en plein milieu | Budget de sortie atteint (`finish_reason=length`) | Reprise automatique avec budget doublé |
| « Quota dépassé » en plein rendez-vous | Palier gratuit épuisé, gestion absente | Cooldown 30 min par modèle + bascule + message clair |
| Courbes de prévision « trop optimistes » | Rigidité excessive de la tendance Prophet | Recalibration (`cps = 0,5`) validée par MAPE 4,73 % |
| Question « rupture actuelle » répondue par une projection | Routage confondant présent et futur | Chemin déterministe ACTUEL séparé, sans LLM |
| Montants au format « 1234567.89 » | Formatage laissé au LLM | Formatage serveur systématique (français) |
| Lenteur des questions successives | Connexion BDD froide par requête | Pool lecture seule thread-safe (−25 % cumul) |
| Connexion pool bloquée après une erreur SQL | Transaction avortée non nettoyée | Rollback à la restitution + remplacement des connexions cassées |

---

*Fin du rapport.*
