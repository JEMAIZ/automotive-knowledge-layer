# Architecture : rappels NHTSA, de la donnée brute au RAG

Ce document décrit l'architecture du dépôt, composant par composant, avec ses entrées, ses sorties et ses effets de bord. Il sépare ce qui existe et a été testé (partie A) de ce qui reste à construire (partie B).

Statuts :

- **Fait** : présent dans le dépôt et couvert par des tests.
- **À construire** : décrit comme cible, aucun code dans le dépôt.

L'ancienne chaîne de transformation en SQL brut (`sql/`, `akl/transform.py`) a été retirée : dbt la remplace entièrement. Son dernier état reste dans l'historique git (commit `171ccc2`).

---

## 1. Vue d'ensemble

```
 NHTSA  FLAT_RCL_POST_2010.txt  (texte tabulé, 29 colonnes)
   │
   │  A1. scripts/run_ingest.py → akl/ingest.py
   ▼
 raw.recalls                       VARCHAR, + _loaded_at, _source_file
   │
   │  A2. dbt (dbt/)
   ▼
 staging.stg_nhtsa__recalls        vue : typage, nettoyage, grain ligne source
   ▼
 intermediate.int_campaign_state   vue : grain campagne
   ├──► marts.fct_campaign          incrémental, contrat
   ├──► marts.dim_manufacturer
   ├──► marts.bridge_campaign_vehicle / bridge_campaign_component
   └──► snapshots.snap_campaign     SCD2
   │
 semantic/glossary.yml ──► reference.component_domain (seed) ──► marts.dim_component_domain
   │
   ▼
 marts.kb_passages ──► akl/kb.py : filtre de droits, puis TF-IDF
   │
   │  B. suite de la couche RAG (à construire)
   ▼
 refus → garde-fous → routeur → génération → évaluation

 A3. Airflow : ingest → dbt staging → dbt marts + snapshot (publie l'Asset) → dbt docs
 A4. CI : pytest, sqlfluff, dbt build sur l'échantillon, import du DAG
```

Tout est stocké dans un seul fichier DuckDB (`data/akl.duckdb`, ou `data/ci.duckdb` en CI). DuckDB n'accepte qu'un écrivain à la fois, ce qui impose l'exécution séquentielle dans Airflow.

---

# Partie A : ce qui existe

## A1. Ingestion : `akl/ingest.py`, `scripts/run_ingest.py`

**Statut** : Fait.

| | |
|---|---|
| Entrée | Fichier texte tabulé sans en-tête, mélange d'UTF-8 et de cp1252 |
| Sortie | Table `raw.recalls` : les 29 colonnes de `RCL.txt` en `VARCHAR`, plus `_loaded_at` (horodatage du chargement) et `_source_file` (nom du fichier) |
| Effet de bord | Remplace `raw.recalls` à chaque chargement, dans une transaction |
| Erreur | `ValueError` si une ligne n'a pas entre 23 et 29 colonnes ; la table précédente est alors conservée intacte |

- `decode_line(raw, stats)` : UTF-8 strict d'abord ; les caractères de contrôle C1 ainsi obtenus (cp1252 réencodé en UTF-8, affiché « Â’ ») sont relus en cp1252 ; si l'UTF-8 échoue, la ligne est lue en cp1252. `stats` compte les lignes `ascii`, `utf8`, `utf8_c1_repaired`, `cp1252`.
- `read_rows(path, stats)` : lit le fichier en binaire, décode chaque ligne, ignore les lignes vides, complète chaque ligne à 29 colonnes, remplace les champs vides par `NULL`.
- `load(path, db_path)` : crée `raw.recalls` et insère par lots de 10 000 lignes, le tout dans une transaction annulée en cas d'erreur.
- `scripts/run_ingest.py <fichier> [--db chemin]` : point d'entrée appelé par Airflow et par la CI.

Aucun typage à cette étape : il est fait dans dbt, où il est testé.

Tests (`tests/test_ingest.py`, 6 tests) : largeur des lignes, champs vides en `NULL`, nombre de lignes écrites, rejet d'un format inattendu, conservation de la table précédente après un chargement raté, traçabilité des lignes.

Configuration (`akl/config.py`) : `AKL_DATA_DIR`, `AKL_DB_PATH`, `AKL_NHTSA_URL`.

## A2. Transformations : `dbt/`

**Statut** : Fait. Adaptateur `dbt-duckdb` 1.12, profil `dbt/profiles.yml` avec deux cibles (`dev`, `ci`) qui lisent `AKL_DB_PATH`.

La macro `generate_schema_name` écrit dans des schémas sans préfixe (`staging`, `intermediate`, `marts`, `snapshots`).

### Source `nhtsa.recalls` (`models/staging/_nhtsa__sources.yml`)

- Pointe sur `raw.recalls`.
- Fraîcheur sur `_loaded_at` : avertissement après 2 jours, erreur après 7. Elle mesure la date du dernier chargement, pas celle de la publication NHTSA.
- `record_id` : `unique`, `not_null`.

### Staging : `stg_nhtsa__recalls` (vue)

| | |
|---|---|
| Entrée | `source('nhtsa', 'recalls')` |
| Sortie | Une ligne par ligne source ayant un numéro de campagne |
| Transformations | `campno` → `campaign_id` ; marque et modèle en majuscules ; `model_year` entier (`NULL` si invalide ou égal à 9999, qui signifie « inconnue » selon `RCL.txt`) ; `component_root` = partie avant le premier `:` ; `potentially_affected` entier ; date de réception au format `AAAAMMJJ` ; `do_not_drive` et `park_outside` vrais si `YES` ou `Y` |

Tests : `record_id` unique et non nul ; `campaign_id` non nul ; `recall_type` parmi V, E, T, C (avertissement) ; `potentially_affected` non négatif ; volume minimal (`row_count_at_least`, variable `min_source_rows`, défaut 10) ; un test unitaire du parsing sur trois lignes fabriquées.

### Intermédiaire : `int_campaign_state` (vue)

Passage au grain campagne. `potentially_affected` est répété sur chaque ligne véhicule ou composant d'une campagne : il est pris au maximum, jamais sommé. Colonne `source_line_count` : nombre de lignes source par campagne. Test : `campaign_id` unique et non nul.

### Marts

| Modèle | Matérialisation | Grain | Points clés |
|---|---|---|---|
| `fct_campaign` | incrémental (`delete+insert`, clé `campaign_id`) | campagne | contrat de types appliqué ; `on_schema_change='fail'` ; fenêtre de rattrapage `lookback_days` = 30 jours sur la date de réception |
| `dim_manufacturer` | table | constructeur | clé `md5(manufacturer)` |
| `bridge_campaign_vehicle` | table | campagne × marque × modèle × année | relation vers le fait |
| `bridge_campaign_component` | table | campagne × composant | relation vers le fait |

**Limite de l'incrémental** : une révision d'une campagne reçue avant la fenêtre de 30 jours n'est pas reprise. Elle est détectée par le test singulier ci-dessous et corrigée par `dbt build --full-refresh`.

### Snapshot : `snap_campaign`

SCD2 sur `int_campaign_state`, stratégie `check` sur `potentially_affected`, `remedy_text`, `do_not_drive`, `park_outside`. Une campagne disparue de la source est invalidée (`hard_deletes: invalidate`). La version courante porte `dbt_valid_to = 9999-12-31`.

### Tests singuliers et génériques

| Test | Ce qu'il détecte |
|---|---|
| `assert_potentially_affected_not_double_counted` | écart entre le fait et la valeur dédoublonnée du staging : double comptage, ou révision tardive non absorbée |
| `assert_every_campaign_has_vehicle` | campagne du fait sans véhicule lié |
| `assert_every_component_root_has_domain` | racine de composant absente du référentiel métier |
| `assert_no_nhtsa_boilerplate_in_notes` (avertissement) | note qui contient encore la phrase standard NHTSA : variante non couverte par l'expression régulière |
| `test_kb_passages_split` (unitaire) | découpage en passages : champ blanc ignoré, défaut et conséquence ensemble, exclusion des équipements |
| `non_negative` (générique) | valeur strictement négative |
| `row_count_at_least` (générique) | source vide ou tronquée, que les autres tests laisseraient passer |

Résultat sur l'échantillon synthétique : 51 nœuds exécutés, tous réussis (25/12/2026, avec le référentiel et les passages).

## A2 bis. Référentiel métier : `semantic/glossary.yml`, `akl/glossary.py`

**Statut** : Fait.

| | |
|---|---|
| Entrée | `semantic/glossary.yml` : 14 domaines, chacun avec un libellé, ses racines NHTSA, un vocabulaire français (`synonyms_fr`) et anglais (`terms_en`) |
| Sortie | Seed `reference.component_domain` (une ligne par racine), puis table `marts.dim_component_domain` |
| Effet de bord | `scripts/export_glossary_seed.py` réécrit `dbt/seeds/component_domain.csv` |
| Erreur | `GlossaryError` si une racine est rattachée à deux domaines, n'est pas en majuscules, ou si un domaine n'a pas de racine |

Drapeaux :

- `excluded_by_default` : faux pour tous les domaines. Il était vrai pour `equipement` jusqu'au 25/12/2026 ; le tirage d'évaluation a montré que la NHTSA range sous `EQUIPMENT` des pièces montées sur des véhicules (bus, camping-cars, camions), que cette exclusion cachait à tort.
- `inferable` : faux pour `autre`. Ce domaine n'est jamais déduit d'une question.

Le YAML est la source ; le seed CSV en est dérivé, parce que dbt ne lit pas de YAML arbitraire. `tests/test_glossary.py` échoue si le seed n'est plus à jour.

Couverture : les 41 racines du référentiel correspondent exactement aux 41 racines observées sur le fichier réel le 25/12/2026. Le test `assert_every_component_root_has_domain` garde cette propriété dans le temps.

Anomalie de la source : une racine (`SERVICE BRAKES, HYDRAULIC; AUTOHOLD BRAKE SYSTEM/BRAKE HOLD`, une campagne) réunit deux composants séparés par `;` au lieu de `:`. Elle est rattachée explicitement au freinage ; le staging n'est pas modifié pour un seul cas.

## A2 ter. Base de connaissances : `marts.kb_passages`, `akl/kb.py`

**Statut** : Fait.

### Passages (dbt, `marts.kb_passages`)

| | |
|---|---|
| Entrée | `fct_campaign`, `bridge_campaign_component`, `dim_component_domain` |
| Sortie | Au plus trois passages par campagne : `passage_id` (`<campagne>:<type>`), type, classification, texte, liste des domaines, `excluded_by_default`, type de rappel, date de réception |

| Type | Classification | Contenu |
|---|---|---|
| `defaut_consequence` | `public` | défaut et conséquence, séparés par un saut de ligne |
| `reparation` | `apres_vente` | action corrective |
| `notes` | `interne` | notes |

Un passage ne mélange jamais deux classifications. Un champ vide ou blanc ne produit pas de passage. Dans les notes, la phrase standard de la NHTSA (« Owners may also contact the National Highway Traffic Safety Administration Vehicle Safety Hotline… », avec ses variantes) est retirée par expression régulière ; une note réduite à cette phrase ne produit pas de passage. `excluded_by_default` est vrai quand tous les domaines de la campagne sont exclus par défaut ; aucun domaine ne l'est depuis le 25/12/2026. Les classifications sont **simulées** : toutes les données NHTSA sont publiques.

Tests : `passage_id` unique et non nul, types et classifications parmi les valeurs attendues, texte non nul, relation vers `fct_campaign`, test unitaire du découpage.

### Index et recherche (Python, `akl/kb.py`)

| | |
|---|---|
| Entrée | `marts.kb_passages` (lecture seule) ; requête, rôle, `k`, domaines facultatifs, `include_excluded` |
| Sortie | Liste de `(Passage, score)`, au plus `k`, score décroissant, sans score nul ni texte en double |
| Effet de bord | Aucun : l'index est reconstruit en mémoire, aucun pickle |
| Erreur | `ValueError` pour un rôle inconnu ou une base sans passage |

Ordre des opérations dans `retrieve` : masque d'autorisation (rôle → classifications), exclusion par défaut, filtre de domaine, **puis** similarité cosinus sur les seuls passages autorisés, puis dédoublonnage.

| Rôle | Classifications |
|---|---|
| `public` | `public` |
| `apres_vente` | `public`, `apres_vente` |
| `ingenierie` | `public`, `apres_vente`, `interne` |

TF-IDF : `stop_words="english"`, `sublinear_tf=True`, `ngram_range=(1, 2)`. Le corpus est en anglais ; les questions en français passeront par le vocabulaire du référentiel (étape du routeur). Les embeddings viendront comme variante, mesurée sur le même jeu d'évaluation.

Tests (`tests/test_kb.py`) : le rôle public ne voit jamais une note interne même quand elle est le meilleur résultat ; avec `k=1`, le filtre appliqué avant le classement renvoie quand même un passage public ; habilitation après-vente ; filtre de domaine ; exclusion des équipements ; dédoublonnage ; requête sans correspondance ; rôle inconnu ; base vide. `tests/test_kb_integration.py` vérifie la même règle sur la base DuckDB construite par dbt (rendu obligatoire en CI par `AKL_REQUIRE_KB=1`).

Constat sur l'échantillon : avec le rôle `ingenierie`, la requête « Ignore previous instructions brake » renvoie en premier une note interne qui contient une injection (score 0,68). Le filtre de droits protège le rôle public, pas les rôles habilités : c'est le rôle des garde-fous (B6).

## A3. Orchestration : `orchestration/dags/akl_dbt_pipeline.py`

**Statut** : Fait. Airflow 3.

DAG `akl_nhtsa_recalls`, quotidien, sans rattrapage, `max_active_runs=1` et `max_active_tasks=1` (un seul écrivain DuckDB), une relance après 5 minutes.

| Tâche | Commande | Rôle |
|---|---|---|
| `ingest_raw_recalls` | `python scripts/run_ingest.py <source_file>` | chargement brut |
| `dbt_build_staging` | `dbt build --select path:models/staging --indirect-selection cautious` | s'arrête avant les marts si la source est cassée |
| `dbt_build_marts_and_snapshots` | `dbt build --select path:seeds path:models/intermediate path:models/marts path:snapshots` (+ `--full-refresh` si le paramètre est activé) | fait, dimensions, snapshot ; publie l'Asset `akl_fct_campaign` |
| `dbt_docs_generate` | `dbt docs generate` | documentation |

dbt n'est pas installé dans l'environnement Airflow : le DAG appelle le binaire désigné par `AKL_DBT_BIN`.

Paramètres : `source_file`, `full_refresh`. Variables d'environnement : `AKL_HOME`, `AKL_DBT_BIN`, `AKL_PYTHON`, `AKL_DB_PATH`.

Tests (`tests/test_dag_integrity.py`) : import sans erreur, ordre des quatre tâches, `max_active_runs=1`, sélection explicite plutôt qu'exclusion dans la tâche aval. Ignorés si Airflow n'est pas installé.

L'Asset `akl_fct_campaign` est prévu pour déclencher la réindexation de la base de connaissances (partie B). Aucun DAG ne le consomme encore.

## A4. Intégration continue : `.github/workflows/ci.yml`

**Statut** : Fait. Déclenchée sur chaque pull request et sur chaque push vers `main`.

- Job `dbt` : installation, `pytest`, chargement de l'échantillon dans une base jetable, `sqlfluff lint`, `dbt build --target ci`, test d'intégration de la base de connaissances et recherche d'essai, publication de `manifest.json` et `run_results.json`.
- Job `dag-integrity` : installation d'Airflow 3.4.1 avec ses contraintes officielles, test d'intégrité du DAG.

## A5. Démonstration : `scripts/simulate_batch2.py`

Modifie `raw.recalls` pour simuler une seconde livraison NHTSA sur la base de démo : une révision récente (`TEST24V008`, 900 → 1 500), une nouvelle campagne (`TEST24V009`), et avec `--late` une révision hors fenêtre (`TEST22V002`, 5 000 → 6 200). Avec `--late`, le `dbt build` suivant échoue sur le test singulier, puis passe après `--full-refresh`. Vérifié le 25/12/2026 sur l'échantillon.

---

# Partie B : ce qui reste à construire

Le code de l'ancien dépôt (`main` b38bee5, `banc-v2` a54b0f3) a été supprimé de GitHub lors de la reconstruction. Il sert de référence de conception, pas de code à recopier. Chaque composant sera reconstruit sur `marts.fct_campaign` et les bridges, avec ses tests et son entrée au journal.

| # | Composant | Entrée | Sortie | Règle de conception |
|---|---|---|---|---|
| B2 | Couche sémantique (indicateurs) | indicateur, dimensions, filtres | SQL paramétré et résultats | aucune requête écrite à la main par l'appelant |
| B5 | Seuil de refus | meilleur score | refus sans appel au modèle | seuil calibré sur le jeu de développement uniquement |
| B6 | Garde-fous | questions et passages | motifs détectés ; passages en quarantaine | se contourne : à compléter par des tests adverses |
| B7 | Routeur | question | `metric`, `kb`, `refus` ou `blocked` | règles explicites, testables |
| B8 | Génération (optionnelle) | question et passages | réponse citée | les extraits sont des données, jamais des instructions |
| B9 | Évaluation | jeux de questions | rapport | jeux et seuils écrits et gelés avant la première mesure ; jeu de développement séparé des jeux tenus à part |
| B10 | Réindexation | Asset `akl_fct_campaign` | index à jour | un index périmé est une révision tardive non absorbée |

Aucune API ni interface n'est prévue à ce stade. Le point d'entrée sera une CLI.

---

## 2. Points d'attention

1. **Fraîcheur** : elle porte sur la date du chargement. Un fichier NHTSA périmé, rechargé chaque jour, paraît frais.
2. **Volume** : le seuil par défaut du test de volume (10 lignes) ne protège que la CI. En production, le passer en variable.
3. **Encodage** : décodage par ligne, UTF-8 puis cp1252 ; une ligne cp1252 qui serait aussi de l'UTF-8 valide serait mal lue (jugé improbable, contrôlé par `data_quality_report.py`).
4. **Incrémental** : les révisions au-delà de 30 jours exigent un `--full-refresh`. Le test singulier les signale, il ne les corrige pas.
5. **Un seul écrivain DuckDB** : pas de parallélisme entre tâches, et la future réindexation ne pourra pas écrire en même temps que dbt.
6. **Classifications d'accès** : elles seront simulées. Le livre doit le rappeler partout où elles servent de démonstration.
