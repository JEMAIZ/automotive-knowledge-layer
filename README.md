# automotive-knowledge-layer

Dépôt compagnon du livre *Mettre un RAG en production*. Le cas pratique porte sur les rappels de sécurité automobile publiés par la NHTSA : une même base sert à répondre à des questions chiffrées (combien de rappels, combien de véhicules, par composant) et à des questions sur le texte des rappels (défaut, conséquence, réparation).

## Statut

| Couche | État |
|---|---|
| Ingestion du fichier NHTSA dans DuckDB (`akl/ingest.py`) | Fait, testé |
| Transformations dbt : staging, grain campagne, marts, snapshot SCD2 (`dbt/`) | Fait, testé |
| Orchestration Airflow 3 (`orchestration/dags/`) | Fait, testé en CI (import et structure) |
| CI GitHub Actions : pytest, sqlfluff, `dbt build` sur base jetable | Fait |
| Référentiel métier : 41 racines NHTSA rattachées à 14 domaines (`semantic/glossary.yml`, `marts.dim_component_domain`) | Fait, testé |
| Base de connaissances : passages classifiés (`marts.kb_passages`), index TF-IDF, filtre de droits avant classement (`akl/kb.py`) | Fait, testé |
| Seuil de refus, garde-fous, routeur, génération, évaluation | **À construire** |

La partie RAG n'existe pas encore dans ce dépôt. Les détails sont dans `docs/ARCHITECTURE.md`, et chaque étape est consignée, avec ses commandes et ses résultats, dans `docs/PROCESSUS_DONNEES.md`.

## Données

Fichier plat officiel NHTSA, rappels depuis 2010 : https://static.nhtsa.gov/odi/ffdd/rcl/FLAT_RCL_POST_2010.zip  
Description des colonnes : https://static.nhtsa.gov/odi/ffdd/rcl/RCL.txt

Les données ne sont pas versionnées : place le zip et le `.txt` extrait dans `data/` (ignoré par git). L'empreinte SHA-256 du zip utilisé est dans `docs/hash.txt`.

## Installation

```
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # Windows PowerShell ; source .venv/bin/activate sous Linux/macOS
pip install -r requirements.txt -r requirements-dbt.txt
```

Airflow s'installe dans un environnement séparé, avec les contraintes officielles (voir `.github/workflows/ci.yml`) : ses dépendances entrent en conflit avec celles de dbt.

## Construire la base

```
python scripts/run_ingest.py data/FLAT_RCL_POST_2010.txt
cd dbt
dbt build
```

Sous PowerShell, si nécessaire : `$env:DBT_PROFILES_DIR = "."` avant `dbt build`.

`dbt build` exécute les modèles, le snapshot, les tests de données et le test unitaire. Le fait `fct_campaign` est incrémental, avec une fenêtre de rattrapage de 30 jours (`lookback_days`) ; une révision plus ancienne n'est pas absorbée et fait échouer le test `assert_potentially_affected_not_double_counted`. Dans ce cas : `dbt build --full-refresh`.

## Référentiel métier

`semantic/glossary.yml` est la source unique. Après toute modification :

```
python scripts/export_glossary_seed.py      # régénère dbt/seeds/component_domain.csv
python -m pytest -q tests/test_glossary.py  # vérifie le référentiel et la concordance du seed
```

Si la NHTSA ajoute une racine de composant, le test dbt `assert_every_component_root_has_domain` fait échouer le build et la nomme : il faut alors la rattacher à un domaine.

## Rechercher dans la base de connaissances

```
python scripts/kb_search.py "brake fluid leak" --role public -k 5
python scripts/kb_search.py "air bag inflator" --role ingenierie --domain retenue
```

Rôles : `public` (passages publics), `apres_vente` (+ réparations), `ingenierie` (+ notes internes). Ces classifications sont simulées. Les notes sont débarrassées de la phrase standard de la NHTSA (numéro d'assistance), qui en constitue 94 %.

L'index est reconstruit en mémoire à chaque lancement, à partir de `marts.kb_passages` : aucun fichier pickle n'est écrit.

## Jeu d'évaluation

`eval/questions_draft.yml` contient 55 questions validées (réponse publique, réponse après-vente, réponse dans les notes, sans réponse). Pour les geler :

```
python scripts/freeze_eval_set.py           # valide contre data/akl.duckdb, écrit eval/v1/
python scripts/freeze_eval_set.py --check   # vérifie que les jeux gelés n'ont pas changé
```

`eval/v1/dev.yml` sert à calibrer ; `eval/v1/test.yml` ne sert qu'à la mesure finale. Un jeu gelé n'est jamais modifié : une correction crée `eval/v2/`.

## Tests

```
python -m pytest -q tests                    # ingestion ; le test du DAG est ignoré sans Airflow
python scripts/run_ingest.py tests/fixtures/FLAT_RCL_sample.txt --db data/ci.duckdb
cd dbt && dbt build --target ci              # tests dbt sur l'échantillon synthétique
```

Les tests utilisent un échantillon synthétique de 12 lignes (`tests/fixtures/FLAT_RCL_sample.txt`). Ils vérifient le comportement du code, pas la conformité aux données réelles.

## Démo de l'incrémental et du snapshot

```
python scripts/simulate_batch2.py --db data/ci.duckdb          # révision récente + nouvelle campagne
python scripts/simulate_batch2.py --db data/ci.duckdb --late   # + révision hors fenêtre : le test singulier échoue
```

À lancer sur la base de démo uniquement : le script modifie `raw.recalls`.

## Limites connues

- Le fichier NHTSA mélange UTF-8 et cp1252 : chaque ligne est décodée en UTF-8, sinon en cp1252 ; `scripts/run_ingest.py` affiche le nombre de lignes par mode. `scripts/data_quality_report.py` contrôle l'encodage, les années inconnues et les notes.
- La fraîcheur de la source est mesurée sur `_loaded_at`, c'est-à-dire la date du chargement, pas la date de publication par la NHTSA.
- Le test de volume du staging utilise par défaut un minimum de 10 lignes. Sur les données réelles, passer un seuil réaliste : `dbt build --vars "{min_source_rows: 240000}"`.
- Il n'existe ni API, ni interface : les points d'entrée sont les scripts et dbt.
- Les classifications d'accès qui seront utilisées par la base de connaissances seront simulées : toutes les données NHTSA sont publiques.
